"""Strict action validator for enforcing safety boundaries and rejecting invalid proposals."""
import re
from typing import List, Optional
from pydantic import BaseModel

from src.core.actions import (
    ActionProposal,
    ActionType,
    ClickAction,
    DoubleClickAction,
    RightClickAction,
    TypeTextAction,
    PressKeyAction,
    ScrollAction,
    WaitAction,
    RequestUserApprovalAction,
    CreateFileAction,
)
from src.core.config import AppConfig


class ValidationResult(BaseModel):
    """Result of an action safety and parameter validation check."""
    is_valid: bool
    error: Optional[str] = None
    requires_human_approval: bool = False
    approval_reason: Optional[str] = None


# Dangerous keystroke combinations that must be blocked or approved
_DANGEROUS_KEY_COMBOS = [
    {"command", "q"},        # Quit application
    {"command", "w"},        # Close window/tab
    {"command", "option", "esc"}, # Force quit
    {"ctrl", "c"},           # Interrupt
]

# Sensitive patterns in typed text that require human approval
_SENSITIVE_TEXT_PATTERNS = [
    r"\brm\s+-[rf]{1,2}\b",       # rm -rf
    r"\bsudo\b",                  # sudo commands
    r"\bformat\b",                # disk format
    r"\bchmod\s+777\b",           # dangerous permissions
    r"\bcurl\s+.*\s*\|\s*sh\b",  # piped web execution
]


class ActionValidator:
    """Validates proposed actions against strict safety constraints and screen bounds."""

    def __init__(self, config: Optional[AppConfig] = None):
        self.config = config or AppConfig()

    def validate(self, action: ActionProposal) -> ValidationResult:
        """Validate an action proposal. Rejects invalid coordinates, unsupported operations,
        and flags sensitive operations requiring human approval."""
        if not action or not hasattr(action, "action_type"):
            return ValidationResult(is_valid=False, error="Null or malformed action object")

        # 1. Coordinate Bounds Validation
        if isinstance(action, (ClickAction, DoubleClickAction, RightClickAction)):
            return self._validate_coordinates(action.x, action.y)

        # 2. Text Content Validation
        if isinstance(action, TypeTextAction):
            return self._validate_text(action.text)

        # 3. Keystroke and Shortcut Validation
        if isinstance(action, PressKeyAction):
            return self._validate_key_press(action.key, action.modifiers)

        # 4. Scroll Bounds Validation
        if isinstance(action, ScrollAction):
            return self._validate_scroll(action)

        # 5. Wait Duration Validation
        if isinstance(action, WaitAction):
            if action.duration_seconds > 30.0:
                return ValidationResult(
                    is_valid=False,
                    error=f"Wait duration ({action.duration_seconds}s) exceeds maximum allowed (30s)",
                )

        # 6. Explicit Request User Approval is always valid but flagged
        if isinstance(action, RequestUserApprovalAction):
            return ValidationResult(
                is_valid=True,
                requires_human_approval=True,
                approval_reason=action.reason,
            )

        # 7. Create File Validation
        if isinstance(action, CreateFileAction):
            return self._validate_create_file(action.filename)

        # Observe and Finish are always structurally valid once parsed
        return ValidationResult(is_valid=True)

    def _validate_create_file(self, filename: str) -> ValidationResult:
        import os
        if not filename or not filename.strip():
            return ValidationResult(is_valid=False, error="Filename cannot be empty")
        clean_name = filename.strip()
        if "\0" in clean_name:
            return ValidationResult(is_valid=False, error="Null bytes not allowed in filename")
        if ".." in clean_name or clean_name.startswith("/") or clean_name.startswith("~"):
            return ValidationResult(is_valid=False, error=f"Path traversal or absolute path not allowed: {filename}")
        dangerous_exts = {".exe", ".dmg", ".pkg", ".app", ".bin"}
        ext = os.path.splitext(clean_name)[1].lower()
        if ext in dangerous_exts:
            return ValidationResult(
                is_valid=True,
                requires_human_approval=True,
                approval_reason=f"Creating binary/executable file '{filename}' requires human approval",
            )
        return ValidationResult(is_valid=True)

    def _validate_coordinates(self, x: int, y: int) -> ValidationResult:
        if x < 0 or x > self.config.screen_width:
            return ValidationResult(
                is_valid=False,
                error=f"X coordinate {x} out of screen bounds [0, {self.config.screen_width}]",
            )
        if y < 0 or y > self.config.screen_height:
            return ValidationResult(
                is_valid=False,
                error=f"Y coordinate {y} out of screen bounds [0, {self.config.screen_height}]",
            )
        return ValidationResult(is_valid=True)

    def _validate_text(self, text: str) -> ValidationResult:
        if len(text) > self.config.max_action_text_length:
            return ValidationResult(
                is_valid=False,
                error=f"Text length ({len(text)}) exceeds maximum allowed ({self.config.max_action_text_length})",
            )

        # Check for dangerous command execution patterns
        for pattern in _SENSITIVE_TEXT_PATTERNS:
            if re.search(pattern, text, re.IGNORECASE):
                return ValidationResult(
                    is_valid=True,
                    requires_human_approval=True,
                    approval_reason=f"Potentially destructive text command detected matching pattern: {pattern}",
                )

        return ValidationResult(is_valid=True)

    def _validate_key_press(self, key: str, modifiers: List[str]) -> ValidationResult:
        normalized_key = key.lower().strip()
        normalized_mods = {m.lower().strip() for m in modifiers}

        # Check for dangerous key combinations
        for combo in _DANGEROUS_KEY_COMBOS:
            combo_keys = set(combo)
            all_pressed = normalized_mods | {normalized_key}
            if combo_keys.issubset(all_pressed):
                return ValidationResult(
                    is_valid=True,
                    requires_human_approval=True,
                    approval_reason=f"Dangerous key combination '{'+'.join(modifiers + [key])}' requires human approval",
                )

        return ValidationResult(is_valid=True)

    def _validate_scroll(self, action: ScrollAction) -> ValidationResult:
        if abs(action.clicks) > self.config.max_scroll_clicks:
            return ValidationResult(
                is_valid=False,
                error=f"Scroll amount ({abs(action.clicks)}) exceeds maximum allowed ({self.config.max_scroll_clicks})",
            )
        if action.x is not None and action.y is not None:
            return self._validate_coordinates(action.x, action.y)
        return ValidationResult(is_valid=True)
