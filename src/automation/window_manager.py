"""macOS Window and application focus manager."""
import subprocess
from typing import Optional


class WindowFocusError(Exception):
    """Raised when target application or window does not match active focus."""
    pass


class WindowManager:
    """Manages detection and verification of active application focus on macOS."""

    def __init__(self, override_app_name: Optional[str] = None):
        """
        Args:
            override_app_name: If provided, bypasses OS calls and returns this mock name (useful for testing).
        """
        self._override_app_name = override_app_name

    def set_mock_active_app(self, app_name: Optional[str]) -> None:
        """Set or clear a mock active application name for testing."""
        self._override_app_name = app_name

    def get_active_application(self) -> str:
        """Return the name of the currently active frontmost application."""
        if self._override_app_name is not None:
            return self._override_app_name

        script = 'tell application "System Events" to get name of first application process whose frontmost is true'
        try:
            result = subprocess.run(
                ["osascript", "-e", script],
                capture_output=True,
                text=True,
                timeout=2.0,
                check=True,
            )
            return result.stdout.strip()
        except Exception as e:
            # Fallback or empty if osascript fails or is denied permissions
            return f"Unknown ({e})"

    def verify_active_application(self, expected_app: str) -> bool:
        """Check if the currently active application matches expected name."""
        if not expected_app or expected_app.lower() in ("auto", "*", "any"):
            return True

        active = self.get_active_application().lower()
        expected = expected_app.lower()

        # Handle common code editor aliases on macOS (VS Code, Electron, Antigravity, Cursor, VSCodium)
        editor_aliases = {"code", "visual studio code", "electron", "antigravity", "cursor", "vscodium"}
        if any(alias in expected for alias in editor_aliases):
            if any(alias in active for alias in editor_aliases):
                return True

        # Handle common browser aliases on macOS (Chrome, Safari, Arc, Brave, Edge, Firefox)
        browser_aliases = {"google chrome", "chrome", "safari", "arc", "brave", "firefox", "edge"}
        if any(alias in expected for alias in browser_aliases):
            if any(alias in active for alias in browser_aliases):
                return True

        # Handle spreadsheet / Excel keywords when running in browser
        spreadsheet_keywords = {"excel", "sheets", "spreadsheet"}
        if any(kw in expected for kw in spreadsheet_keywords):
            if any(alias in active for alias in browser_aliases) or "excel" in active:
                return True

        return expected in active

    def assert_active_application(self, expected_app: str) -> None:
        """Verify focus and raise WindowFocusError if mismatch is detected."""
        active = self.get_active_application()
        if not self.verify_active_application(expected_app):
            raise WindowFocusError(
                f"Active window focus mismatch: expected '{expected_app}', but currently focused on '{active}'"
            )

    def focus_app(self, app_name: str) -> bool:
        """Attempt to activate and focus a target application on macOS."""
        if self._override_app_name is not None:
            return True

        script = f'tell application "{app_name}" to activate'
        try:
            res = subprocess.run(["osascript", "-e", script], capture_output=True, timeout=1.5)
            return res.returncode == 0
        except Exception:
            return False

    def focus_editor(self) -> bool:
        """Attempt to activate and focus the code editor application on macOS."""
        if self._override_app_name is not None:
            return True

        editor_apps = ["Visual Studio Code", "Code", "Antigravity", "Cursor"]
        for app in editor_apps:
            script = f'tell application "{app}" to activate'
            try:
                res = subprocess.run(["osascript", "-e", script], capture_output=True, timeout=1.5)
                if res.returncode == 0:
                    return True
            except Exception:
                pass
        return False
