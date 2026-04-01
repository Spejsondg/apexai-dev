"""Coder Agent - Generates C# code based on Architect's plan.

The Coder receives clear instructions from the Architect and writes
actual C# code. It uses a local LLM (Ollama/DeepSeek) for fast,
free code generation.
"""

import json
import logging
import uuid

from langchain_community.llms import Ollama
from langchain_core.messages import HumanMessage, SystemMessage
from langchain_google_genai import ChatGoogleGenerativeAI

from app.agents.prompts import CODER_SYSTEM_PROMPT
from app.config import settings
from app.models.graph_state import AgentState
from app.models.schemas import AgentRole, FileDiff, TaskStatus

logger = logging.getLogger(__name__)


class CoderAgent:
    """Senior Developer agent - writes C# code."""

    def __init__(self) -> None:
        self._local_llm: Ollama | None = None
        self._cloud_llm: ChatGoogleGenerativeAI | None = None

    def _get_local_llm(self) -> Ollama | None:
        """Try to initialize local Ollama LLM."""
        if self._local_llm is None:
            try:
                self._local_llm = Ollama(
                    base_url=settings.ollama_base_url,
                    model=settings.ollama_model,
                    temperature=0.1,
                )
            except Exception as e:
                logger.warning("Ollama not available: %s", e)
        return self._local_llm

    def _get_cloud_llm(self) -> ChatGoogleGenerativeAI:
        """Get cloud LLM as fallback."""
        if self._cloud_llm is None:
            self._cloud_llm = ChatGoogleGenerativeAI(
                model=settings.gemini_model,
                google_api_key=settings.gemini_api_key,
                temperature=0.1,
                max_output_tokens=8192,
            )
        return self._cloud_llm

    async def generate_code(self, state: AgentState) -> AgentState:
        """Generate code for the current step in the plan.

        This is the main entry point called by the LangGraph workflow.
        """
        current_step = state.current_step
        if not current_step:
            state.messages.append("[Koder] Brak kroków do wykonania")
            return state

        logger.info(
            "Coder: Generating code for step %d: %s",
            current_step.step_id,
            current_step.description,
        )

        state.current_agent = AgentRole.CODER
        current_step.status = TaskStatus.IN_PROGRESS

        # Build context from Architect's findings
        context_parts = []
        if state.relevant_code:
            context_parts.append("## Powiązany istniejący kod:")
            for fragment in state.relevant_code[:3]:
                metadata = fragment.get("metadata", {})
                context_parts.append(f"### {metadata.get('file_path', '')}:")
                context_parts.append(f"```csharp\n{fragment.get('content', '')[:1000]}\n```")

        if state.build_result and not state.build_result.success:
            context_parts.append("## BŁĘDY KOMPILACJI DO NAPRAWY:")
            for error in state.build_result.errors:
                context_parts.append(f"- {error}")
            context_parts.append("\nNapraw te błędy w kodzie!")

        # Build the previous diffs context if re-generating
        if state.generated_diffs:
            context_parts.append("## Wcześniej wygenerowany kod (do poprawy):")
            for diff in state.generated_diffs:
                context_parts.append(f"### {diff.file_path}:")
                context_parts.append(f"```csharp\n{diff.modified_content[:1000]}\n```")

        context_str = "\n".join(context_parts)

        prompt = f"""
## Zadanie:
{current_step.description}

## Pełne żądanie użytkownika:
{state.user_request}

{context_str}

Napisz kompletny, kompilujący się kod C#.
Odpowiedz w formacie JSON ze wszystkimi modyfikowanymi plikami.
"""

        try:
            response_text = await self._invoke_llm(prompt)
            diffs = self._parse_code_response(response_text)

            state.generated_diffs = diffs
            state.files_modified = [d.file_path for d in diffs]
            current_step.status = TaskStatus.COMPLETED
            state.messages.append(
                f"[Koder] Wygenerowano kod: {len(diffs)} plik(ów) zmodyfikowanych"
            )

            logger.info("Coder: Generated %d file diffs", len(diffs))

        except Exception as e:
            logger.error("Coder: Failed to generate code: %s", e)
            current_step.status = TaskStatus.FAILED
            state.error_message = f"Coder failed: {e}"
            state.messages.append(f"[Koder] BŁĄD: {e}")

        return state

    async def _invoke_llm(self, prompt: str) -> str:
        """Invoke the best available LLM."""
        # Try local LLM first (faster, free)
        local = self._get_local_llm()
        if local:
            try:
                response = await local.ainvoke(prompt)
                return response if isinstance(response, str) else str(response)
            except Exception as e:
                logger.warning("Local LLM failed, falling back to cloud: %s", e)

        # Fallback to cloud LLM
        cloud = self._get_cloud_llm()
        messages = [
            SystemMessage(content=CODER_SYSTEM_PROMPT),
            HumanMessage(content=prompt),
        ]
        response = await cloud.ainvoke(messages)
        return response.content if isinstance(response.content, str) else str(response.content)

    def _parse_code_response(self, response: str) -> list[FileDiff]:
        """Parse the LLM response into FileDiff objects."""
        diffs: list[FileDiff] = []

        try:
            # Extract JSON
            content = response
            if "```json" in content:
                start = content.index("```json") + 7
                end = content.index("```", start)
                content = content[start:end].strip()
            elif "```" in content:
                start = content.index("```") + 3
                end = content.index("```", start)
                content = content[start:end].strip()

            data = json.loads(content)
            files = data.get("files", [])

            for file_data in files:
                diff_id = str(uuid.uuid4())[:8]
                diffs.append(
                    FileDiff(
                        diff_id=diff_id,
                        file_path=file_data.get("file_path", "unknown.cs"),
                        original_content="",  # Will be filled from actual file
                        modified_content=file_data.get("content", ""),
                        diff_text=file_data.get("explanation", ""),
                        agent=AgentRole.CODER,
                    )
                )
        except (json.JSONDecodeError, ValueError) as e:
            logger.warning("Failed to parse code response as JSON: %s", e)
            # Try to extract code blocks directly
            diffs = self._extract_code_blocks(response)

        return diffs

    def _extract_code_blocks(self, response: str) -> list[FileDiff]:
        """Extract C# code blocks from freeform response."""
        diffs: list[FileDiff] = []
        blocks = response.split("```csharp")

        for i, block in enumerate(blocks[1:], 1):
            if "```" in block:
                code = block[: block.index("```")].strip()
                diff_id = str(uuid.uuid4())[:8]
                diffs.append(
                    FileDiff(
                        diff_id=diff_id,
                        file_path=f"generated_{i}.cs",
                        original_content="",
                        modified_content=code,
                        diff_text=f"Generated code block {i}",
                        agent=AgentRole.CODER,
                    )
                )

        return diffs
