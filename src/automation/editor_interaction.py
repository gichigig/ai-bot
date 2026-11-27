"""VS Code editor and IntelliSense integration abstractions."""
from dataclasses import dataclass, field
from enum import Enum
import time
from typing import List, Optional
from src.automation.typing_controller import KeyboardBackend


class SuggestionKind(str, Enum):
    KEYWORD = "keyword"
    FUNCTION = "function"
    VARIABLE = "variable"
    CLASS = "class"
    MODULE = "module"
    SNIPPET = "snippet"
    PROPERTY = "property"
    UNKNOWN = "unknown"


@dataclass
class SuggestionItem:
    label: str
    kind: SuggestionKind = SuggestionKind.UNKNOWN
    detail: Optional[str] = None
    documentation: Optional[str] = None


@dataclass
class EditorState:
    is_intellisense_visible: bool = False
    suggestions: List[SuggestionItem] = field(default_factory=list)
    selected_index: int = 0
    active_line_content: str = ""
    cursor_column: int = 0
    has_diagnostics_errors: bool = False


class VSCodeIntelliSenseHelper:
    """
    Manages safe interaction with VS Code IntelliSense and code completions.
    Ensures the agent never blindly presses Tab without understanding editor context.
    """

    def __init__(self, keyboard: KeyboardBackend):
        self.keyboard = keyboard

    def select_suggestion_by_name(
        self,
        editor_state: EditorState,
        desired_label: str,
    ) -> Optional[int]:
        """
        Look up target suggestion in the visible suggestions list.
        Returns the index of the matching suggestion, or None if not found.
        """
        if not editor_state.is_intellisense_visible or not editor_state.suggestions:
            return None

        for idx, item in enumerate(editor_state.suggestions):
            if item.label.lower() == desired_label.lower():
                return idx
        return None

    def navigate_and_accept_suggestion(
        self,
        editor_state: EditorState,
        target_index: int,
        accept_key: str = "tab",
    ) -> bool:
        """
        Safely navigate the suggestion widget to the target item and accept it.
        Checks that IntelliSense is active before sending navigation or acceptance keys.
        """
        if not editor_state.is_intellisense_visible:
            return False

        if target_index < 0 or target_index >= len(editor_state.suggestions):
            return False

        current_index = editor_state.selected_index
        diff = target_index - current_index

        # Navigate down or up to target item
        if diff > 0:
            for _ in range(diff):
                self.keyboard.press_key("down")
        elif diff < 0:
            for _ in range(abs(diff)):
                self.keyboard.press_key("up")

        # Accept selected completion
        self.keyboard.press_key(accept_key)
        return True

    def dismiss_intellisense(self, editor_state: EditorState) -> None:
        """Dismiss completion popup if visible using Escape key."""
        if editor_state.is_intellisense_visible:
            self.keyboard.press_key("escape")
            editor_state.is_intellisense_visible = False
