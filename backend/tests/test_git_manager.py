"""Tests for the Git manager."""

from app.services.git_manager import GitManager


class TestGitManager:
    def test_generate_branch_name_simple(self) -> None:
        gm = GitManager("/tmp/fake-repo")
        result = gm.generate_branch_name("add bulk delete to clients")
        assert result == "feature/add-bulk-delete-to-clients"

    def test_generate_branch_name_special_chars(self) -> None:
        gm = GitManager("/tmp/fake-repo")
        result = gm.generate_branch_name("Fix bug #123 in Controller!")
        assert result.startswith("feature/")
        assert "#" not in result
        assert "!" not in result

    def test_generate_branch_name_long_description(self) -> None:
        gm = GitManager("/tmp/fake-repo")
        long_desc = "a" * 100
        result = gm.generate_branch_name(long_desc)
        # Branch name should be truncated to 50 chars + "feature/" prefix
        assert len(result) <= 58

    def test_generate_branch_name_consecutive_hyphens(self) -> None:
        gm = GitManager("/tmp/fake-repo")
        result = gm.generate_branch_name("fix   multiple   spaces")
        assert "--" not in result
