"""LangGraph state definitions for the multi-agent workflow."""

from typing import Annotated, Any

from pydantic import BaseModel, Field

from app.models.schemas import AgentRole, BuildResult, FileDiff, TaskStatus, TaskStep


def merge_diffs(existing: list[FileDiff], new: list[FileDiff]) -> list[FileDiff]:
    """Merge diff lists, replacing diffs for the same file."""
    diff_map = {d.file_path: d for d in existing}
    for d in new:
        diff_map[d.file_path] = d
    return list(diff_map.values())


def merge_messages(existing: list[str], new: list[str]) -> list[str]:
    """Append new messages to existing list."""
    return existing + new


class AgentState(BaseModel):
    """Shared state passed between agents in the LangGraph workflow.

    This is the central data structure that flows through the multi-agent pipeline:
    Architect -> Coder -> QA -> (loop if errors) -> Complete
    """

    # Task information
    task_id: str = ""
    user_request: str = ""
    session_id: str = ""

    # Architect output
    plan_steps: list[TaskStep] = Field(default_factory=list)
    current_step_index: int = 0
    branch_name: str = ""
    complexity: str = "medium"

    # Context from memory systems
    relevant_code: list[dict[str, Any]] = Field(default_factory=list)
    graph_context: list[dict[str, Any]] = Field(default_factory=list)

    # Coder output
    generated_diffs: Annotated[list[FileDiff], merge_diffs] = Field(default_factory=list)
    files_modified: list[str] = Field(default_factory=list)

    # QA output
    build_result: BuildResult | None = None
    build_attempts: int = 0
    max_build_attempts: int = 3

    # UI Inspector output
    ui_screenshots: list[str] = Field(default_factory=list)
    ui_feedback: list[str] = Field(default_factory=list)

    # Workflow control
    current_agent: AgentRole = AgentRole.ARCHITECT
    status: TaskStatus = TaskStatus.PENDING
    error_message: str = ""

    # Communication log
    messages: Annotated[list[str], merge_messages] = Field(default_factory=list)

    @property
    def current_step(self) -> TaskStep | None:
        """Get the current step being executed."""
        if 0 <= self.current_step_index < len(self.plan_steps):
            return self.plan_steps[self.current_step_index]
        return None

    @property
    def has_more_steps(self) -> bool:
        """Check if there are more steps to execute."""
        return self.current_step_index < len(self.plan_steps) - 1

    @property
    def can_retry_build(self) -> bool:
        """Check if we can retry the build."""
        return self.build_attempts < self.max_build_attempts
