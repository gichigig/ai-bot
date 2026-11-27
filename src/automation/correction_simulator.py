"""Controlled correction simulation mechanism for testing text-entry and recovery workflows."""
import asyncio
from typing import List, Optional
from src.automation.typing_controller import KeyboardBackend, MockKeyboardBackend


class CorrectionSimulator:
    """
    Simulates deliberate keystroke mistakes followed by backspaces and corrections.
    
    STRICT SAFETY NOTICE:
    This mechanism is solely for validating editor error-recovery and text-entry handlers.
    It must NEVER be run during production code generation and must NEVER be used to
    misrepresent machine activity as human typing.
    """

    def __init__(self, backend: KeyboardBackend):
        self.backend = backend

    @staticmethod
    def get_neighbor_key(char: str) -> str:
        """Return an adjacent QWERTY keyboard character to simulate an authentic human typo."""
        QWERTY_NEIGHBORS = {
            'q': 'w', 'w': 'e', 'e': 'r', 'r': 't', 't': 'y', 'y': 'u', 'u': 'i', 'i': 'o', 'o': 'p', 'p': 'o',
            'a': 's', 's': 'd', 'd': 'f', 'f': 'g', 'g': 'h', 'h': 'j', 'j': 'k', 'k': 'l', 'l': 'k',
            'z': 'x', 'x': 'c', 'c': 'v', 'v': 'b', 'b': 'n', 'n': 'm', 'm': 'n'
        }
        lower = char.lower()
        if lower in QWERTY_NEIGHBORS:
            neighbor = QWERTY_NEIGHBORS[lower]
            return neighbor.upper() if char.isupper() else neighbor
        return "e" if char != "e" else "r"

    async def simulate_typo_for_char(
        self,
        intended_char: str,
        detection_delay_seconds: float = 0.22,
    ) -> List[str]:
        """Automatically pick a realistic neighbor key typo, pause, backspace, and correct it."""
        wrong_char = self.get_neighbor_key(intended_char)
        return await self.simulate_typo_and_correction(
            intended_char=intended_char,
            wrong_char=wrong_char,
            delay_before_fix_seconds=detection_delay_seconds,
        )

    async def simulate_typo_and_correction(
        self,
        intended_char: str,
        wrong_char: str,
        delay_before_fix_seconds: float = 0.22,
    ) -> List[str]:
        """
        Types a wrong character, pauses briefly, hits Backspace, then types the intended character.
        Returns the sequence of actions performed.
        """
        actions = []

        # 1. Type incorrect character
        self.backend.type_character(wrong_char)
        actions.append(f"type:{wrong_char}")

        # 2. Visible pause simulating human visual detection of the typo
        await asyncio.sleep(delay_before_fix_seconds)

        # 3. Hit backspace to delete the typo
        self.backend.press_key("backspace")
        actions.append("press:backspace")

        # 4. Brief pause before typing intended correct character
        await asyncio.sleep(max(0.08, delay_before_fix_seconds * 0.6))

        # 5. Type intended correct character
        self.backend.type_character(intended_char)
        actions.append(f"type:{intended_char}")

        return actions
