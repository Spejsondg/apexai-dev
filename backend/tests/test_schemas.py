"""Tests for data models and schemas."""

from app.models.schemas import (
    AgentRole,
    BuildResult,
    ChatMessage,
    DiffAction,
    DiffResponse,
    FileDiff,
    TaskStatus,
    TaskStep,
)


class TestAgentRole:
    def test_roles_exist(self) -> None:
        assert AgentRole.ARCHITECT == "architect"
        assert AgentRole.CODER == "coder"
        assert AgentRole.QA == "qa"
        assert AgentRole.UI_INSPECTOR == "ui_inspector"


class TestTaskStatus:
    def test_statuses_exist(self) -> None:
        assert TaskStatus.PENDING == "pending"
        assert TaskStatus.IN_PROGRESS == "in_progress"
        assert TaskStatus.COMPLETED == "completed"
        assert TaskStatus.FAILED == "failed"


class TestChatMessage:
    def test_basic_message(self) -> None:
        msg = ChatMessage(content="Hello AI")
        assert msg.content == "Hello AI"
        assert msg.context == {}
        assert msg.session_id == ""

    def test_message_with_context(self) -> None:
        msg = ChatMessage(
            content="Fix this",
            context={"activeFile": "test.cs", "line": 42},
            session_id="session-123",
        )
        assert msg.context["activeFile"] == "test.cs"
        assert msg.session_id == "session-123"


class TestBuildResult:
    def test_successful_build(self) -> None:
        result = BuildResult(
            success=True,
            output="Build succeeded.",
        )
        assert result.success is True
        assert result.errors == []
        assert result.warnings == []

    def test_failed_build(self) -> None:
        result = BuildResult(
            success=False,
            output="Build failed.",
            errors=["CS1002: ; expected"],
            warnings=["CS0168: unused variable"],
            attempt=2,
        )
        assert result.success is False
        assert len(result.errors) == 1
        assert result.attempt == 2


class TestFileDiff:
    def test_create_diff(self) -> None:
        diff = FileDiff(
            diff_id="abc123",
            file_path="Controllers/TestController.cs",
            original_content="// old",
            modified_content="// new",
            diff_text="Changed content",
        )
        assert diff.file_path == "Controllers/TestController.cs"
        assert diff.agent == AgentRole.CODER


class TestTaskStep:
    def test_create_step(self) -> None:
        step = TaskStep(
            step_id=1,
            description="Write controller method",
            agent=AgentRole.CODER,
        )
        assert step.status == TaskStatus.PENDING
        assert step.agent == AgentRole.CODER


class TestDiffResponse:
    def test_accept(self) -> None:
        resp = DiffResponse(diff_id="abc", action=DiffAction.ACCEPT)
        assert resp.action == DiffAction.ACCEPT
        assert resp.comment == ""

    def test_comment(self) -> None:
        resp = DiffResponse(
            diff_id="abc",
            action=DiffAction.COMMENT,
            comment="Use async here",
        )
        assert resp.comment == "Use async here"
