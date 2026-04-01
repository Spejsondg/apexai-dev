"""QA Agent - Verifies code through compilation and testing.

The QA agent ensures code quality by:
1. Building the project in a Docker sandbox
2. Running tests
3. Checking for security issues
4. Sending errors back to the Coder for fixes (self-healing loop)
"""

import logging

from app.models.graph_state import AgentState
from app.models.schemas import AgentRole, BuildResult, TaskStatus
from app.services.sandbox import SandboxManager

logger = logging.getLogger(__name__)


class QAAgent:
    """QA/DevOps agent - verifies code through build and test."""

    # Dangerous SQL patterns that require human confirmation
    DESTRUCTIVE_PATTERNS = [
        "DROP TABLE",
        "DROP DATABASE",
        "DROP COLUMN",
        "TRUNCATE TABLE",
        "DELETE FROM",
        "ALTER TABLE",
    ]

    def __init__(self, sandbox: SandboxManager) -> None:
        self._sandbox = sandbox

    async def verify(self, state: AgentState) -> AgentState:
        """Verify the generated code by building and testing.

        This is the main entry point called by the LangGraph workflow.
        """
        logger.info("QA: Starting verification (attempt %d)", state.build_attempts + 1)

        state.current_agent = AgentRole.QA
        state.build_attempts += 1

        # Check for destructive operations first
        destructive_issues = self._check_destructive_operations(state)
        if destructive_issues:
            state.status = TaskStatus.REVIEW
            state.messages.append(
                f"[QA] ⚠️ UWAGA! Wykryto destrukcyjne operacje: {', '.join(destructive_issues)}. "
                "Wymagane potwierdzenie człowieka!"
            )
            state.error_message = f"Destructive operations detected: {destructive_issues}"
            return state

        # Prepare modified files for sandbox build
        modified_files: dict[str, str] = {}
        for diff in state.generated_diffs:
            modified_files[diff.file_path] = diff.modified_content

        if not self._sandbox.is_available:
            # Without Docker, do basic static analysis
            state.build_result = await self._static_check(state)
        else:
            # Build in Docker sandbox
            project_path = ""
            if state.relevant_code:
                project_path = state.relevant_code[0].get(
                    "metadata", {}
                ).get("project_root", "")
            state.build_result = await self._sandbox.build_project(
                project_path=project_path,
                modified_files=modified_files,
            )

        if state.build_result.success:
            state.messages.append(
                f"[QA] Build SUKCES (próba {state.build_attempts}). "
                f"Ostrzeżenia: {len(state.build_result.warnings)}"
            )
            logger.info("QA: Build successful on attempt %d", state.build_attempts)
        else:
            error_summary = "; ".join(state.build_result.errors[:3])
            state.messages.append(
                f"[QA] Build BŁĄD (próba {state.build_attempts}/{state.max_build_attempts}): "
                f"{error_summary}"
            )
            logger.warning(
                "QA: Build failed on attempt %d: %s",
                state.build_attempts,
                error_summary,
            )

        return state

    def _check_destructive_operations(self, state: AgentState) -> list[str]:
        """Check generated code for destructive database operations."""
        issues: list[str] = []

        for diff in state.generated_diffs:
            content_upper = diff.modified_content.upper()
            for pattern in self.DESTRUCTIVE_PATTERNS:
                if pattern in content_upper:
                    issues.append(
                        f"{pattern} found in {diff.file_path}"
                    )

        return issues

    async def _static_check(self, state: AgentState) -> BuildResult:
        """Perform basic static analysis when Docker is not available."""
        errors: list[str] = []
        warnings: list[str] = []

        for diff in state.generated_diffs:
            content = diff.modified_content

            # Check for common C# issues
            if "namespace" not in content and diff.file_path.endswith(".cs"):
                warnings.append(f"{diff.file_path}: Missing namespace declaration")

            if "using System;" not in content and "System." in content:
                errors.append(
                    f"{diff.file_path}: Missing 'using System;' but System types are used"
                )

            # Check for unbalanced braces
            open_braces = content.count("{")
            close_braces = content.count("}")
            if open_braces != close_braces:
                errors.append(
                    f"{diff.file_path}: Unbalanced braces "
                    f"(open: {open_braces}, close: {close_braces})"
                )

            # Check for empty methods
            if "throw new NotImplementedException();" in content:
                warnings.append(
                    f"{diff.file_path}: Contains NotImplementedException"
                )

        return BuildResult(
            success=len(errors) == 0,
            output="Static analysis complete (Docker not available)",
            errors=errors,
            warnings=warnings,
            attempt=state.build_attempts,
        )
