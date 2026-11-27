"""Unified perception engine coordinating screen capture, OCR, and element detection."""
from dataclasses import dataclass
import time
from typing import List, Optional, Tuple

from src.core.config import AppConfig
from src.automation.window_manager import WindowManager
from src.perception.screen_capture import CapturedScreen, ScreenCaptureEngine
from src.perception.ocr_engine import OCREngine, OCRBlock
from src.perception.element_detector import ElementDetector, UIElement


@dataclass
class ScreenContext:
    """Structured perception state provided to the AI reasoning engine."""
    active_window: str
    screen_dimensions: Tuple[int, int]
    detected_elements: List[UIElement]
    visible_text_summary: str
    timestamp: float
    captured_screen: CapturedScreen


class PerceptionEngine:
    """Coordinates screen capture, OCR analysis, and element recognition."""

    def __init__(
        self,
        config: Optional[AppConfig] = None,
        capture_engine: Optional[ScreenCaptureEngine] = None,
        ocr_engine: Optional[OCREngine] = None,
        element_detector: Optional[ElementDetector] = None,
        window_manager: Optional[WindowManager] = None,
    ):
        self.config = config or AppConfig()
        self.capture_engine = capture_engine or ScreenCaptureEngine(self.config)
        self.ocr_engine = ocr_engine or OCREngine()
        self.element_detector = element_detector or ElementDetector()
        self.window_manager = window_manager or WindowManager()

    def observe(self, force_refresh: bool = False) -> ScreenContext:
        """
        Capture the current screen and synthesize an actionable ScreenContext.
        Enforces Rule 5 (Observe before acting) and Rule 8 (Resource efficiency).
        """
        now = time.time()

        # 1. Capture screen with automatic downscaling
        screen = self.capture_engine.capture(force_refresh=force_refresh)

        # 2. Query active frontmost window
        active_app = self.window_manager.get_active_application()

        # 3. Extract visible text blocks
        ocr_blocks = self.ocr_engine.extract_text_blocks(screen)

        # 4. Detect interface elements and candidate targets
        elements = self.element_detector.detect_elements(screen, ocr_blocks)

        # 5. Build concise summary for reasoning engine context
        labels = [e.label for e in elements[:30]]
        text_summary = ", ".join(labels) if labels else "No prominent text detected"

        return ScreenContext(
            active_window=active_app,
            screen_dimensions=(screen.original_width, screen.original_height),
            detected_elements=elements,
            visible_text_summary=text_summary,
            timestamp=now,
            captured_screen=screen,
        )
