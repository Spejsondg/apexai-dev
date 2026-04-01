"""Pydantic schemas for API requests and responses."""

from enum import Enum
from typing import Any

from pydantic import BaseModel, Field


class AgentRole(str, Enum):
    """Roles of agents in the multi-agent system."""

    ARCHITECT = "architect"
    CODER = "coder"
    QA = "qa"
    UI_INSPECTOR = "ui_inspector"


class TaskStatus(str, Enum):
    """Status of a task in the pipeline."""

    PENDING = "pending"
    IN_PROGRESS = "in_progress"
    REVIEW = "review"
    COMPLETED = "completed"
    FAILED = "failed"


class DiffAction(str, Enum):
    """User action on a diff."""

    ACCEPT = "accept"
    REJECT = "reject"
    COMMENT = "comment"


# --- Request Models ---


class ChatMessage(BaseModel):
    """A message from the user via VS Code chat."""

    content: str = Field(..., description="User's message or command")
    context: dict[str, Any] = Field(
        default_factory=dict,
        description="Additional context: active file, cursor position, diagnostics, etc.",
    )
    session_id: str = Field(default="", description="Session ID for conversation continuity")


class DiffResponse(BaseModel):
    """User's response to a proposed diff."""

    diff_id: str
    action: DiffAction
    comment: str = ""


class DiagnosticReport(BaseModel):
    """Diagnostic information from VS Code LSP."""

    file_path: str
    diagnostics: list[dict[str, Any]]
    language: str = "csharp"


class DebugEvent(BaseModel):
    """Debug event from VS Code DAP integration."""

    event_type: str = Field(..., description="Type: exception, breakpoint, step")
    file_path: str = ""
    line: int = 0
    stack_trace: str = ""
    local_variables: dict[str, Any] = Field(default_factory=dict)
    exception_message: str = ""
    exception_type: str = ""


# --- Response Models ---


class TaskStep(BaseModel):
    """A single step in a task plan."""

    step_id: int
    description: str
    agent: AgentRole
    status: TaskStatus = TaskStatus.PENDING
    details: str = ""


class TaskPlan(BaseModel):
    """A plan created by the Architect agent."""

    task_id: str
    description: str
    steps: list[TaskStep]
    branch_name: str = ""
    estimated_complexity: str = "medium"


class FileDiff(BaseModel):
    """A diff for a single file."""

    diff_id: str
    file_path: str
    original_content: str
    modified_content: str
    diff_text: str
    agent: AgentRole = AgentRole.CODER


class BuildResult(BaseModel):
    """Result of a build attempt in Docker sandbox."""

    success: bool
    output: str
    errors: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    attempt: int = 1


class AgentMessage(BaseModel):
    """A message from an agent to the frontend."""

    agent: AgentRole
    message_type: str = Field(
        ..., description="Type: status, diff, build_result, error, completion"
    )
    content: str = ""
    data: dict[str, Any] = Field(default_factory=dict)


class ProjectInfo(BaseModel):
    """Information about the analyzed project."""

    name: str
    root_path: str
    total_files: int = 0
    total_classes: int = 0
    total_methods: int = 0
    frameworks: list[str] = Field(default_factory=list)
    indexed: bool = False
