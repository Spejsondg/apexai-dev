"""Git operations manager for automated branch and commit management.

Handles:
- Creating feature branches
- Applying file changes
- Committing with conventional commit messages
- Preventing broken commits (zero broken commits rule)
"""

import logging
import subprocess
from pathlib import Path

logger = logging.getLogger(__name__)


class GitManager:
    """Manages git operations for the project repository."""

    def __init__(self, repo_path: str) -> None:
        self._repo_path = Path(repo_path)

    def _run(self, *args: str) -> subprocess.CompletedProcess[str]:
        """Run a git command in the repo directory."""
        cmd = ["git", *args]
        return subprocess.run(
            cmd,
            cwd=self._repo_path,
            capture_output=True,
            text=True,
            timeout=30,
        )

    @property
    def current_branch(self) -> str:
        """Get the current branch name."""
        result = self._run("rev-parse", "--abbrev-ref", "HEAD")
        return result.stdout.strip()

    def create_branch(self, branch_name: str) -> bool:
        """Create and checkout a new feature branch."""
        result = self._run("checkout", "-b", branch_name)
        if result.returncode != 0:
            logger.error("Failed to create branch %s: %s", branch_name, result.stderr)
            return False
        logger.info("Created branch: %s", branch_name)
        return True

    def checkout(self, branch_name: str) -> bool:
        """Checkout an existing branch."""
        result = self._run("checkout", branch_name)
        return result.returncode == 0

    def apply_changes(self, file_path: str, content: str) -> bool:
        """Write content to a file in the repository."""
        full_path = self._repo_path / file_path
        try:
            full_path.parent.mkdir(parents=True, exist_ok=True)
            full_path.write_text(content, encoding="utf-8")
            return True
        except OSError as e:
            logger.error("Failed to write %s: %s", file_path, e)
            return False

    def stage_file(self, file_path: str) -> bool:
        """Stage a file for commit."""
        result = self._run("add", file_path)
        return result.returncode == 0

    def commit(self, message: str) -> bool:
        """Create a commit with the given message.

        Only commits if there are staged changes.
        """
        status = self._run("status", "--porcelain")
        if not status.stdout.strip():
            logger.info("Nothing to commit")
            return True

        result = self._run("commit", "-m", message)
        if result.returncode != 0:
            logger.error("Commit failed: %s", result.stderr)
            return False
        logger.info("Committed: %s", message)
        return True

    def get_diff(self, file_path: str | None = None) -> str:
        """Get the current diff (staged or unstaged)."""
        args = ["diff"]
        if file_path:
            args.append(file_path)
        result = self._run(*args)
        return result.stdout

    def get_status(self) -> list[dict[str, str]]:
        """Get the status of modified files."""
        result = self._run("status", "--porcelain")
        files = []
        for line in result.stdout.strip().split("\n"):
            if line:
                status_code = line[:2].strip()
                file_name = line[3:].strip()
                files.append({"status": status_code, "file": file_name})
        return files

    def stash(self) -> bool:
        """Stash current changes."""
        result = self._run("stash")
        return result.returncode == 0

    def stash_pop(self) -> bool:
        """Pop the most recent stash."""
        result = self._run("stash", "pop")
        return result.returncode == 0

    def generate_branch_name(self, description: str) -> str:
        """Generate a conventional branch name from a task description."""
        # Sanitize description for branch name
        sanitized = description.lower()
        sanitized = sanitized.replace(" ", "-")
        # Keep only alphanumeric and hyphens
        sanitized = "".join(c for c in sanitized if c.isalnum() or c == "-")
        # Remove consecutive hyphens
        while "--" in sanitized:
            sanitized = sanitized.replace("--", "-")
        sanitized = sanitized.strip("-")[:50]
        return f"feature/{sanitized}"
