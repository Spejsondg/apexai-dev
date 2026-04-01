"""LangGraph multi-agent workflow orchestration.

Defines the workflow graph that connects all agents:
Architect -> Coder -> QA -> (retry loop if errors) -> Complete

Uses LangGraph for cycle support (Coder <-> QA self-healing loop).
"""

import logging

from langgraph.graph import END, StateGraph

from app.agents.architect import ArchitectAgent
from app.agents.coder import CoderAgent
from app.agents.qa import QAAgent
from app.agents.ui_inspector import UIInspectorAgent
from app.memory.graph_store import GraphStore
from app.memory.vector_store import VectorStore
from app.models.graph_state import AgentState
from app.models.schemas import TaskStatus
from app.services.sandbox import SandboxManager

logger = logging.getLogger(__name__)


def should_retry_build(state: AgentState) -> str:
    """Decide whether to retry build or proceed.

    Returns the next node name based on build result.
    """
    if state.status == TaskStatus.REVIEW:
        # Destructive operation detected - need human approval
        return "human_review"

    if state.build_result and state.build_result.success:
        # Build succeeded - check if UI inspection needed
        view_files = [
            f for f in state.files_modified
            if f.endswith((".cshtml", ".razor", ".html"))
        ]
        if view_files:
            return "ui_inspector"
        return "complete"

    if state.can_retry_build:
        # Build failed but we can retry
        return "coder"

    # Max retries exceeded
    return "escalate"


def check_more_steps(state: AgentState) -> str:
    """Check if there are more steps to execute after completion."""
    if state.has_more_steps:
        state.current_step_index += 1
        return "coder"
    return "finalize"


class WorkflowManager:
    """Manages the LangGraph multi-agent workflow.

    The workflow follows this pattern:
    1. Architect creates a plan
    2. Coder implements each step
    3. QA verifies the code (build in Docker)
    4. If build fails -> back to Coder (max 3 retries)
    5. If view files changed -> UI Inspector
    6. If more steps -> back to Coder
    7. Complete -> send diffs to user
    """

    def __init__(
        self,
        graph_store: GraphStore,
        vector_store: VectorStore,
        sandbox: SandboxManager,
    ) -> None:
        self._architect = ArchitectAgent(graph_store, vector_store)
        self._coder = CoderAgent()
        self._qa = QAAgent(sandbox)
        self._ui_inspector = UIInspectorAgent()
        self._graph = self._build_graph()

    def _build_graph(self) -> StateGraph:
        """Build the LangGraph workflow graph."""
        workflow = StateGraph(AgentState)

        # Add nodes
        workflow.add_node("architect", self._architect.plan)
        workflow.add_node("coder", self._coder.generate_code)
        workflow.add_node("qa", self._qa.verify)
        workflow.add_node("ui_inspector", self._ui_inspector.inspect)
        workflow.add_node("complete", self._on_step_complete)
        workflow.add_node("human_review", self._on_human_review)
        workflow.add_node("escalate", self._on_escalate)
        workflow.add_node("finalize", self._on_finalize)

        # Set entry point
        workflow.set_entry_point("architect")

        # Add edges
        workflow.add_edge("architect", "coder")
        workflow.add_edge("coder", "qa")

        # Conditional edges from QA
        workflow.add_conditional_edges(
            "qa",
            should_retry_build,
            {
                "coder": "coder",        # Retry: send errors back to coder
                "ui_inspector": "ui_inspector",  # Success + views: inspect UI
                "complete": "complete",    # Success: step done
                "human_review": "human_review",  # Destructive: need human
                "escalate": "escalate",    # Max retries: give up
            },
        )

        workflow.add_edge("ui_inspector", "complete")

        # After completing a step, check for more
        workflow.add_conditional_edges(
            "complete",
            check_more_steps,
            {
                "coder": "coder",
                "finalize": "finalize",
            },
        )

        # Terminal nodes
        workflow.add_edge("human_review", END)
        workflow.add_edge("escalate", END)
        workflow.add_edge("finalize", END)

        return workflow

    async def execute(self, user_request: str, session_id: str = "") -> AgentState:
        """Execute the full workflow for a user request.

        Args:
            user_request: The user's command/request from VS Code.
            session_id: Session ID for conversation continuity.

        Returns:
            Final AgentState with all results.
        """
        initial_state = AgentState(
            user_request=user_request,
            session_id=session_id,
        )

        compiled = self._graph.compile()

        logger.info("Starting workflow for: %s", user_request[:100])

        final_state = await compiled.ainvoke(initial_state)

        if isinstance(final_state, dict):
            final_state = AgentState(**final_state)

        logger.info(
            "Workflow complete. Status: %s, Messages: %d",
            final_state.status,
            len(final_state.messages),
        )

        return final_state

    async def _on_step_complete(self, state: AgentState) -> AgentState:
        """Handle step completion."""
        step = state.current_step
        if step:
            step.status = TaskStatus.COMPLETED
            state.messages.append(
                f"[System] Krok {step.step_id} zakończony: {step.description}"
            )
        return state

    async def _on_human_review(self, state: AgentState) -> AgentState:
        """Handle request for human review (destructive operations)."""
        state.status = TaskStatus.REVIEW
        state.messages.append(
            "[System] ⚠️ Wykryto destrukcyjne operacje. "
            "Oczekiwanie na potwierdzenie człowieka..."
        )
        return state

    async def _on_escalate(self, state: AgentState) -> AgentState:
        """Handle escalation when max retries exceeded."""
        state.status = TaskStatus.FAILED
        state.messages.append(
            f"[System] ❌ Nie udało się naprawić błędów kompilacji po "
            f"{state.build_attempts} próbach. Wymagana pomoc człowieka."
        )
        return state

    async def _on_finalize(self, state: AgentState) -> AgentState:
        """Finalize the workflow - all steps completed."""
        state.status = TaskStatus.COMPLETED
        state.messages.append(
            f"[System] ✅ Zadanie zakończone! "
            f"Zmodyfikowano {len(state.files_modified)} plik(ów). "
            f"Otwieranie podglądu zmian (Diff)..."
        )
        return state
