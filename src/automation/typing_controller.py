"""Asynchronous gradual typing controller with pause logic, focus checks, and cancellation."""
import asyncio
from abc import ABC, abstractmethod
import random
import string
import time
from typing import Any, List, Optional

from src.automation.typing_config import TypingConfig
from src.automation.window_manager import WindowManager, WindowFocusError


class TypingCancelledError(Exception):
    """Raised when typing is interrupted or cancelled."""
    pass


class KeyboardBackend(ABC):
    """Abstract interface for low-level keyboard emission."""

    @abstractmethod
    def type_character(self, char: str) -> None:
        """Emit a single character."""
        pass

    @abstractmethod
    def press_key(self, key: str, modifiers: Optional[List[str]] = None) -> None:
        """Emit a key press with optional modifiers."""
        pass


class MockKeyboardBackend(KeyboardBackend):
    """In-memory mock keyboard backend for testing and validation."""

    def __init__(self):
        self.typed_characters: List[str] = []
        self.pressed_keys: List[tuple] = []
        self.call_history: List[tuple] = []

    def type_character(self, char: str) -> None:
        self.typed_characters.append(char)
        self.call_history.append(("char", char, time.time()))

    def press_key(self, key: str, modifiers: Optional[List[str]] = None) -> None:
        mods = modifiers or []
        self.pressed_keys.append((key, mods))
        self.call_history.append(("key", key, mods, time.time()))

    def get_typed_text(self) -> str:
        return "".join(self.typed_characters)

    def clear(self) -> None:
        self.typed_characters.clear()
        self.pressed_keys.clear()
        self.call_history.clear()


class PyAutoGUIKeyboardBackend(KeyboardBackend):
    """Hardware keyboard emission using PyAutoGUI."""

    def __init__(self):
        import pyautogui
        self._pag = pyautogui

    def type_character(self, char: str) -> None:
        if char == "\n":
            self._pag.press("enter")
        elif char == "\t":
            self._pag.press("tab")
        else:
            # macOS Quartz drops or sticks on non-ASCII characters; only emit standard ASCII
            if ord(char) > 127:
                return
            self._pag.write(char)

    def press_key(self, key: str, modifiers: Optional[List[str]] = None) -> None:
        mods = modifiers or []
        normalized_key = key.lower().strip()
        key_map = {"cmd": "command", "return": "enter", "esc": "escape"}
        normalized_key = key_map.get(normalized_key, normalized_key)
        normalized_mods = [key_map.get(m.lower().strip(), m.lower().strip()) for m in mods]

        if normalized_mods:
            self._pag.hotkey(*normalized_mods, normalized_key)
        else:
            if normalized_key in ("backspace", "delete", "enter", "tab", "up", "down", "left", "right", "escape"):
                self._pag.keyDown(normalized_key)
                time.sleep(0.04)
                self._pag.keyUp(normalized_key)
            else:
                self._pag.press(normalized_key)


def get_default_keyboard_backend() -> KeyboardBackend:
    """Return PyAutoGUIKeyboardBackend if available, otherwise MockKeyboardBackend."""
    try:
        import pyautogui
        return PyAutoGUIKeyboardBackend()
    except Exception:
        return MockKeyboardBackend()


class TypingController:
    """Controls character-by-character typing with non-blocking asynchronous pauses."""

    def __init__(
        self,
        config: Optional[TypingConfig] = None,
        backend: Optional[KeyboardBackend] = None,
        window_manager: Optional[WindowManager] = None,
        correction_simulator: Optional[Any] = None,
    ):
        self.config = config or TypingConfig.load()
        self.backend = backend or get_default_keyboard_backend()
        self.window_manager = window_manager or WindowManager()
        if correction_simulator is None:
            from src.automation.correction_simulator import CorrectionSimulator
            self.simulator = CorrectionSimulator(self.backend)
        else:
            self.simulator = correction_simulator
        self._cancel_requested = False
        self._lines_since_review: int = 0

    def request_cancellation(self) -> None:
        """Signal the controller to immediately abort any running typing operations."""
        self._cancel_requested = True

    def reset_cancellation(self) -> None:
        """Reset the cancellation flag."""
        self._cancel_requested = False

    @staticmethod
    def strip_emojis(text: str) -> str:
        """Strip all emojis, pictographs, and normalize non-ASCII characters that break OS keyboard input."""
        import re
        import unicodedata

        # 1. Normalize smart quotes and dashes to plain ASCII
        replacements = {
            "\u2018": "'", "\u2019": "'", "\u201a": "'", "\u201b": "'",
            "\u201c": '"', "\u201d": '"', "\u201e": '"', "\u201f": '"',
            "\u2013": "-", "\u2014": "--", "\u2026": "...", "\u00a0": " ",
        }
        for orig, rep in replacements.items():
            text = text.replace(orig, rep)

        # 2. Comprehensive Unicode emoji regex
        emoji_pattern = re.compile(
            r"[\U00010000-\U0010ffff]"
            r"|[\u2600-\u27bf]"
            r"|[\u2300-\u23ff]"
            r"|[\u2b50-\u2b55]"
            r"|[\ufe00-\ufe0f]"
            r"|[\u200d]"
            r"|[\u203c\u2049\u2122\u2139\u2194-\u2199\u21a9-\u21aa\u25aa-\u25ab\u25b6\u25c0\u25fb-\u25fe]",
            flags=re.UNICODE,
        )
        cleaned = emoji_pattern.sub("", text)

        # 3. Strip any remaining non-printable / symbol categories
        filtered = []
        for ch in cleaned:
            cat = unicodedata.category(ch)
            if cat in ("So", "Sk", "Cs"):
                continue
            filtered.append(ch)
        return "".join(filtered)

    async def _review_code_pause(self, lines_count: int = 15) -> None:
        """Simulate human programmer reviewing code: moves up line-by-line, pauses, and moves back down."""
        # 1. Brief pause at current line before review begins
        await asyncio.sleep(0.8)

        # 2. Visibly navigate UP through the preceding lines
        steps = min(max(lines_count, 3), 20)
        for _ in range(steps):
            self.backend.press_key("up")
            await asyncio.sleep(0.12)

        # 3. Thoughtful reading pause at the top inspecting code for mistakes
        await asyncio.sleep(3.5)

        # 4. Visibly move DOWN line-by-line back to the editing position
        for _ in range(steps):
            self.backend.press_key("down")
            await asyncio.sleep(0.09)

        # 5. Move to the end of the line so typing continues seamlessly
        self.backend.press_key("right", ["command"])
        await asyncio.sleep(0.6)

    def _calculate_pause_duration(self, char: str) -> float:
        """Determine pause time in seconds based on character semantics with natural human jitter."""
        if char == "\n":
            base = self.config.line_pause_ms / 1000.0
        elif char in (" ", "\t"):
            base = self.config.word_pause_ms / 1000.0
        elif char in string.punctuation:
            base = self.config.punctuation_pause_ms / 1000.0
        else:
            base = self.config.typing_interval_ms / 1000.0

        if getattr(self.config, "human_jitter", False):
            # Human micro-variations (±15%)
            jitter = random.uniform(0.85, 1.15)
            return max(0.005, base * jitter)
        return base

    async def type_text(
        self,
        text: str,
        cancel_event: Optional[asyncio.Event] = None,
        expected_app: Optional[str] = None,
    ) -> None:
        """
        Asynchronously type text character-by-character.

        Args:
            text: Text string to type.
            cancel_event: Optional asyncio event that triggers emergency cancellation.
            expected_app: Optional target application to verify before typing.
        """
        self._cancel_requested = False
        target_app = expected_app or self.config.target_app_name

        # Strip emojis upfront to prevent keyboard controller crashes and dropped characters
        clean_text = self.strip_emojis(text)

        # 1. Enforce initial window focus check
        if self.config.require_window_focus and target_app:
            self.window_manager.assert_active_application(target_app)

        if not self.config.gradual_typing:
            # Immediate batch emission
            for char in clean_text:
                if self._is_cancelled(cancel_event):
                    raise TypingCancelledError("Typing was cancelled by user or safety trigger.")
                self.backend.type_character(char)
            return

        # 2. Gradual character-by-character typing loop
        for idx, char in enumerate(clean_text):
            if self._is_cancelled(cancel_event):
                raise TypingCancelledError(f"Typing cancelled at character index {idx} of {len(clean_text)}.")

            # Periodic window focus check every 25 characters to prevent typing if user switched away
            if idx > 0 and idx % 25 == 0 and self.config.require_window_focus and target_app:
                self.window_manager.assert_active_application(target_app)

            # Intentional mistake simulation
            if (
                self.config.correction_simulation
                and char.isalnum()
                and random.random() < self.config.correction_error_probability
            ):
                await self.simulator.simulate_typo_for_char(char, detection_delay_seconds=0.35)
            else:
                # Emit single character
                self.backend.type_character(char)

            # Handle line completion and periodic code review
            if char == "\n":
                self._lines_since_review += 1
                if (
                    getattr(self.config, "review_enabled", True)
                    and self._lines_since_review >= getattr(self.config, "review_interval_lines", 15)
                ):
                    lines_to_check = self._lines_since_review
                    self._lines_since_review = 0
                    await self._review_code_pause(lines_count=lines_to_check)

            # Non-blocking pause
            pause_time = self._calculate_pause_duration(char)
            await asyncio.sleep(pause_time)

        # If a block of code has completed and contains multiple lines, perform a thorough code review
        total_lines_typed = clean_text.count("\n")
        if (
            getattr(self.config, "review_enabled", True)
            and (total_lines_typed >= 3 or self._lines_since_review >= 3)
        ):
            lines_to_check = min(max(total_lines_typed, self._lines_since_review), 15)
            self._lines_since_review = 0
            await self._review_code_pause(lines_count=lines_to_check)

    def _is_cancelled(self, cancel_event: Optional[asyncio.Event]) -> bool:
        if self._cancel_requested:
            return True
        if cancel_event is not None and cancel_event.is_set():
            return True
        return False
