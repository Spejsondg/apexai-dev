"""UI Inspector Agent - Analyzes visual appearance of generated UI.

Optional agent that uses Playwright to take screenshots of web pages
and a vision model to evaluate UI quality.
"""

import logging

from app.models.graph_state import AgentState
from app.models.schemas import AgentRole

logger = logging.getLogger(__name__)


class UIInspectorAgent:
    """UI/UX Inspector agent - evaluates visual quality of generated views.

    Uses:
    - Playwright for browser automation and screenshots
    - Vision model (Gemini Pro Vision / LLaVA) for visual analysis
    """

    def __init__(self) -> None:
        self._playwright_available = False

    async def inspect(self, state: AgentState) -> AgentState:
        """Inspect the UI of generated views.

        This is called when .cshtml or .razor files are modified.
        """
        state.current_agent = AgentRole.UI_INSPECTOR

        # Check if any view files were modified
        view_files = [
            f for f in state.files_modified
            if f.endswith((".cshtml", ".razor", ".html"))
        ]

        if not view_files:
            state.messages.append("[UI Inspector] Brak plików widoku do sprawdzenia")
            return state

        state.messages.append(
            f"[UI Inspector] Sprawdzanie {len(view_files)} plików widoku: "
            f"{', '.join(view_files)}"
        )

        # In production, this would:
        # 1. Start the app in Docker with Playwright
        # 2. Navigate to the modified pages
        # 3. Take screenshots
        # 4. Send screenshots to vision model for analysis

        # For now, do basic HTML/Razor analysis
        for diff in state.generated_diffs:
            if diff.file_path in view_files:
                issues = self._analyze_view_content(diff.modified_content)
                if issues:
                    state.ui_feedback.extend(issues)

        if state.ui_feedback:
            state.messages.append(
                f"[UI Inspector] Znaleziono {len(state.ui_feedback)} problemów UI"
            )
        else:
            state.messages.append("[UI Inspector] UI wygląda poprawnie")

        return state

    def _analyze_view_content(self, content: str) -> list[str]:
        """Basic static analysis of view files."""
        issues: list[str] = []

        # Check for common Bootstrap issues
        if "<form" in content and 'asp-action' not in content and 'action=' not in content:
            issues.append("Formularz nie ma zdefiniowanego action/asp-action")

        if "<button" in content and "btn" not in content:
            issues.append("Przycisk nie używa klasy Bootstrap 'btn'")

        if "<table" in content and "table-responsive" not in content:
            issues.append("Tabela nie jest responsywna - dodaj 'table-responsive'")

        if "<img" in content and 'alt=' not in content:
            issues.append("Obrazek nie ma atrybutu 'alt' (dostępność)")

        # Check for inline styles (should use CSS classes)
        if 'style="' in content:
            issues.append("Znaleziono inline style - preferuj klasy CSS/Bootstrap")

        return issues
