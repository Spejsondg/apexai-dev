"""Architect Agent - Plans and orchestrates tasks.

The Architect is the first agent in the pipeline. It:
1. Analyzes the user's request
2. Queries memory systems for context
3. Creates a detailed implementation plan
4. Delegates steps to other agents
"""

import json
import logging
import uuid
from typing import Any

from langchain_core.messages import HumanMessage, SystemMessage
from langchain_google_genai import ChatGoogleGenerativeAI

from app.agents.prompts import ARCHITECT_SYSTEM_PROMPT
from app.config import settings
from app.memory.graph_store import GraphStore
from app.memory.vector_store import VectorStore
from app.models.graph_state import AgentState
from app.models.schemas import AgentRole, TaskStatus, TaskStep

logger = logging.getLogger(__name__)


class ArchitectAgent:
    """Main Architect agent - plans and decomposes tasks."""

    def __init__(
        self,
        graph_store: GraphStore,
        vector_store: VectorStore,
    ) -> None:
        self._graph_store = graph_store
        self._vector_store = vector_store
        self._llm: ChatGoogleGenerativeAI | None = None

    def _get_llm(self) -> ChatGoogleGenerativeAI:
        """Lazy-initialize the LLM."""
        if self._llm is None:
            self._llm = ChatGoogleGenerativeAI(
                model=settings.gemini_model,
                google_api_key=settings.gemini_api_key,
                temperature=0.2,
                max_output_tokens=4096,
            )
        return self._llm

    async def _gather_context(self, request: str) -> dict[str, Any]:
        """Gather relevant context from memory systems."""
        context: dict[str, Any] = {
            "relevant_code": [],
            "graph_context": [],
        }

        # Search vector store for semantically relevant code
        if self._vector_store.is_connected:
            results = await self._vector_store.search(request, n_results=10)
            context["relevant_code"] = results

        # Search graph store for structural information
        if self._graph_store.is_connected:
            # Extract potential class names from the request
            words = request.split()
            for word in words:
                if word[0:1].isupper() and len(word) > 2:
                    class_info = await self._graph_store.get_class_info(word)
                    if class_info:
                        context["graph_context"].append(class_info)
                        # Also get dependents
                        dependents = await self._graph_store.find_dependents(word)
                        if dependents:
                            context["graph_context"].append(
                                {"class": word, "dependents": dependents}
                            )

        return context

    async def plan(self, state: AgentState) -> AgentState:
        """Create an implementation plan from the user's request.

        This is the main entry point called by the LangGraph workflow.
        """
        logger.info("Architect: Planning task for request: %s", state.user_request[:100])

        state.current_agent = AgentRole.ARCHITECT
        state.status = TaskStatus.IN_PROGRESS
        state.task_id = str(uuid.uuid4())[:8]

        # Gather context from memory
        context = await self._gather_context(state.user_request)
        state.relevant_code = context["relevant_code"]
        state.graph_context = context["graph_context"]

        # Build the prompt
        context_str = ""
        if context["relevant_code"]:
            context_str += "\n## Powiązany kod z projektu:\n"
            for fragment in context["relevant_code"][:5]:
                metadata = fragment.get("metadata", {})
                context_str += f"\n### {metadata.get('file_path', 'unknown')}:\n"
                context_str += f"```csharp\n{fragment.get('content', '')[:500]}\n```\n"

        if context["graph_context"]:
            context_str += "\n## Struktura kodu (z bazy grafowej):\n"
            context_str += json.dumps(context["graph_context"], indent=2, default=str)

        user_prompt = f"""
Żądanie użytkownika: {state.user_request}

{context_str}

Przeanalizuj żądanie i stwórz plan implementacji.
Odpowiedz w formacie JSON zgodnym ze specyfikacją.
"""

        try:
            llm = self._get_llm()
            messages = [
                SystemMessage(content=ARCHITECT_SYSTEM_PROMPT),
                HumanMessage(content=user_prompt),
            ]

            response = await llm.ainvoke(messages)
            plan_data = self._parse_plan(response.content)

            # Convert plan to TaskSteps
            steps = []
            for step_data in plan_data.get("steps", []):
                agent_str = step_data.get("agent", "coder")
                try:
                    agent_role = AgentRole(agent_str)
                except ValueError:
                    agent_role = AgentRole.CODER

                steps.append(
                    TaskStep(
                        step_id=step_data.get("step_id", len(steps) + 1),
                        description=step_data.get("description", ""),
                        agent=agent_role,
                    )
                )

            state.plan_steps = steps
            state.branch_name = plan_data.get("branch_name", f"feature/task-{state.task_id}")
            state.complexity = plan_data.get("complexity", "medium")
            state.messages.append(
                f"[Architekt] Plan gotowy: {len(steps)} kroków, "
                f"złożoność: {state.complexity}"
            )

            logger.info("Architect: Plan created with %d steps", len(steps))

        except Exception as e:
            logger.error("Architect: Failed to create plan: %s", e)
            state.status = TaskStatus.FAILED
            state.error_message = f"Architect failed: {e}"
            state.messages.append(f"[Architekt] BŁĄD: {e}")

        return state

    def _parse_plan(self, response_content: str) -> dict[str, Any]:
        """Parse the LLM response into a plan dictionary."""
        content = response_content if isinstance(response_content, str) else str(response_content)

        # Try to extract JSON from the response
        try:
            # Look for JSON block in markdown code fence
            if "```json" in content:
                json_start = content.index("```json") + 7
                json_end = content.index("```", json_start)
                content = content[json_start:json_end].strip()
            elif "```" in content:
                json_start = content.index("```") + 3
                json_end = content.index("```", json_start)
                content = content[json_start:json_end].strip()

            return json.loads(content)
        except (json.JSONDecodeError, ValueError):
            # Fallback: create a simple single-step plan
            return {
                "task_id": "fallback",
                "description": response_content[:200] if isinstance(response_content, str) else "",
                "complexity": "medium",
                "branch_name": "feature/ai-task",
                "steps": [
                    {
                        "step_id": 1,
                        "description": "Implement the requested changes",
                        "agent": "coder",
                    }
                ],
            }
