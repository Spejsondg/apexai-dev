"""Tests for the QA agent."""

import pytest

from app.agents.qa import QAAgent
from app.models.graph_state import AgentState
from app.models.schemas import FileDiff
from app.services.sandbox import SandboxManager


class TestQAAgentDestructiveCheck:
    def setup_method(self) -> None:
        sandbox = SandboxManager()
        self.qa = QAAgent(sandbox)

    def test_detect_drop_table(self) -> None:
        state = AgentState(
            generated_diffs=[
                FileDiff(
                    diff_id="1",
                    file_path="Migrations/Drop.cs",
                    original_content="",
                    modified_content='migrationBuilder.Sql("DROP TABLE Clients");',
                    diff_text="",
                )
            ]
        )
        issues = self.qa._check_destructive_operations(state)
        assert len(issues) > 0
        assert any("DROP TABLE" in i for i in issues)

    def test_detect_truncate(self) -> None:
        state = AgentState(
            generated_diffs=[
                FileDiff(
                    diff_id="1",
                    file_path="cleanup.cs",
                    original_content="",
                    modified_content='context.Database.ExecuteSqlRaw("TRUNCATE TABLE logs");',
                    diff_text="",
                )
            ]
        )
        issues = self.qa._check_destructive_operations(state)
        assert len(issues) > 0

    def test_safe_code_passes(self) -> None:
        state = AgentState(
            generated_diffs=[
                FileDiff(
                    diff_id="1",
                    file_path="Controller.cs",
                    original_content="",
                    modified_content="public IActionResult Index() { return View(); }",
                    diff_text="",
                )
            ]
        )
        issues = self.qa._check_destructive_operations(state)
        assert len(issues) == 0

    @pytest.mark.asyncio
    async def test_static_check_missing_using(self) -> None:
        state = AgentState(
            build_attempts=0,
            generated_diffs=[
                FileDiff(
                    diff_id="1",
                    file_path="Test.cs",
                    original_content="",
                    modified_content=(
                        "namespace Test { public class Foo "
                        "{ System.Console.WriteLine(); } }"
                    ),
                    diff_text="",
                )
            ],
        )
        result = await self.qa._static_check(state)
        assert not result.success
        assert any("using System" in e for e in result.errors)

    @pytest.mark.asyncio
    async def test_static_check_unbalanced_braces(self) -> None:
        state = AgentState(
            build_attempts=0,
            generated_diffs=[
                FileDiff(
                    diff_id="1",
                    file_path="Bad.cs",
                    original_content="",
                    modified_content="namespace Test { public class Foo {",
                    diff_text="",
                )
            ],
        )
        result = await self.qa._static_check(state)
        assert not result.success
        assert any("Unbalanced braces" in e for e in result.errors)
