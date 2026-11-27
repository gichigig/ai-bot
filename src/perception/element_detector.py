"""UI element detection and classification from OCR and visual bounding boxes."""
from dataclasses import dataclass
from enum import Enum
from typing import List, Optional

from src.perception.ocr_engine import OCRBlock
from src.perception.screen_capture import CapturedScreen


class ElementType(str, Enum):
    BUTTON = "button"
    TEXT_FIELD = "text_field"
    MENU_ITEM = "menu_item"
    TAB = "tab"
    LABEL = "label"
    UNKNOWN = "unknown"


@dataclass
class UIElement:
    """Represents an interactive or visual UI element."""
    element_type: ElementType
    label: str
    x: int
    y: int
    w: int
    h: int
    center_x: int
    center_y: int


# Common keywords identifying actionable buttons
_COMMON_BUTTON_KEYWORDS = {
    "save", "run", "ok", "cancel", "submit", "apply", "close", "open",
    "edit", "delete", "create", "start", "stop", "pause", "continue", "next",
}


class ElementDetector:
    """Detects and classifies UI elements from OCR text blocks."""

    def detect_elements(
        self,
        screen: CapturedScreen,
        ocr_blocks: List[OCRBlock],
    ) -> List[UIElement]:
        """Identify UI elements from recognized text blocks."""
        elements = []

        for block in ocr_blocks:
            clean_text = block.text.strip()
            if not clean_text:
                continue

            elem_type = ElementType.LABEL
            lower_text = clean_text.lower()

            if lower_text in _COMMON_BUTTON_KEYWORDS or lower_text.endswith(".py"):
                elem_type = ElementType.BUTTON
            elif "search" in lower_text or "type" in lower_text or "..." in lower_text:
                elem_type = ElementType.TEXT_FIELD
            elif lower_text in ("file", "edit", "selection", "view", "go", "terminal", "help"):
                elem_type = ElementType.MENU_ITEM

            center_x = block.x + block.w // 2
            center_y = block.y + block.h // 2

            elements.append(UIElement(
                element_type=elem_type,
                label=clean_text,
                x=block.x,
                y=block.y,
                w=block.w,
                h=block.h,
                center_x=center_x,
                center_y=center_y,
            ))

        return elements

    def find_element_by_label(self, elements: List[UIElement], label: str) -> Optional[UIElement]:
        """Find the best matching UI element for a given target label."""
        target = label.lower().strip()
        # 1. Exact match
        for elem in elements:
            if elem.label.lower() == target:
                return elem

        # 2. Substring match
        for elem in elements:
            if target in elem.label.lower():
                return elem

        return None
