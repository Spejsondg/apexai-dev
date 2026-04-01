"""Tests for LangGraph agent state."""

from app.models.graph_state import AgentState, merge_diffs, merge_messages
from app.models.schemas import AgentRole, FileDiff, TaskStatus, TaskStep


class TestMergeFunctions:
    def test_merge_diffs_adds_new(self) -> None:
        existing = [
            FileDiff(
                diff_id="1",
                file_path="a.cs",
                original_content="",
                modified_content="new",
                diff_text="",
            )
        ]
        new = [
            FileDiff(
                diff_id="2",
                file_path="b.cs",
                original_content="",
                modified_content="new2",
                diff_text="",
            )
        ]
        result = merge_diffs(existing, new)
        assert len(result) == 2

    def test_merge_diffs_replaces_same_file(self) -> None:
        existing = [
            FileDiff(
                diff_id="1",
                file_path="a.cs",
                original_content="",
                modified_content="v1",
                diff_text="",
            )
        ]
        new = [
            FileDiff(
                diff_id="2",
                file_path="a.cs",
                original_content="",
                modified_content="v2",
                diff_text="",
            )
        ]
        result = merge_diffs(existing, new)
        assert len(result) == 1
        assert result[0].modified_content == "v2"

    def test_merge_messages(self) -> None:
        result = merge_messages(["hello"], ["world"])
        assert result == ["hello", "world"]


class TestAgentState:
    def test_default_state(self) -> None:
        state = AgentState()
        assert state.status == TaskStatus.PENDING
        assert state.current_agent == AgentRole.ARCHITECT
        assert state.build_attempts == 0
        assert state.current_step is None

    def test_current_step(self) -> None:
        state = AgentState(
            plan_steps=[
                TaskStep(step_id=1, description="Step 1", agent=AgentRole.CODER),
                TaskStep(step_id=2, description="Step 2", agent=AgentRole.QA),
            ],
            current_step_index=0,
        )
        step = state.current_step
        assert step is not None
        assert step.step_id == 1

    def test_has_more_steps(self) -> None:
        state = AgentState(
            plan_steps=[
                TaskStep(step_id=1, description="Step 1", agent=AgentRole.CODER),
                TaskStep(step_id=2, description="Step 2", agent=AgentRole.QA),
            ],
            current_step_index=0,
        )
        assert state.has_more_steps is True
        state.current_step_index = 1
        assert state.has_more_steps is False

    def test_can_retry_build(self) -> None:
        state = AgentState(build_attempts=0, max_build_attempts=3)
        assert state.can_retry_build is True
        state.build_attempts = 3
        assert state.can_retry_build is False
