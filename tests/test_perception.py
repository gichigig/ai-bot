"""Unit tests for screen perception engine, OCR extraction, and element detection."""
import time
import pytest
from src.core.config import AppConfig
from src.automation.window_manager import WindowManager
from src.perception.screen_capture import (
    CapturedScreen,
    MockCaptureBackend,
    ScreenCaptureEngine,
)
from src.perception.ocr_engine import OCREngine, OCRBlock
from src.perception.element_detector import (
    ElementDetector,
    ElementType,
    UIElement,
)
from src.perception.perception_engine import PerceptionEngine, ScreenContext


def test_captured_screen_scaling():
    backend = MockCaptureBackend(width=1920, height=1080)
    screen = backend.capture_screen(max_dimension=960)

    assert screen.original_width == 1920
    assert screen.original_height == 1080
    assert screen.width == 960
    assert screen.height == 540
    assert screen.scale_factor == 0.5

    # Test coordinate mapping back to original 1920x1080 space
    orig_x, orig_y = screen.scale_to_original(480, 270)
    assert orig_x == 960
    assert orig_y == 540


def test_screen_capture_throttling():
    backend = MockCaptureBackend(width=1920, height=1080)
    engine = ScreenCaptureEngine(backend=backend, throttle_interval_seconds=0.3)

    screen1 = engine.capture()
    assert backend.capture_count == 1

    # Immediate second capture should return cached frame
    screen2 = engine.capture()
    assert backend.capture_count == 1
    assert screen1 is screen2

    # Force refresh should bypass throttle
    screen3 = engine.capture(force_refresh=True)
    assert backend.capture_count == 2
    assert screen3 is not screen1


def test_ocr_engine_mock_extraction():
    ocr = OCREngine()
    mock_blocks = [
        OCRBlock(text="File", x=20, y=10, w=40, h=20, confidence=95.0),
        OCRBlock(text="Save", x=150, y=100, w=60, h=30, confidence=90.0),
        OCRBlock(text="Run", x=250, y=100, w=50, h=30, confidence=88.0),
    ]
    ocr.set_mock_blocks(mock_blocks)

    backend = MockCaptureBackend()
    screen = backend.capture_screen()
    blocks = ocr.extract_text_blocks(screen)

    assert len(blocks) == 3
    assert blocks[1].text == "Save"
    assert blocks[1].center == (180, 115)

    # Search for text
    matches = ocr.find_text(screen, "run")
    assert len(matches) == 1
    assert matches[0].text == "Run"


def test_element_detector():
    detector = ElementDetector()
    backend = MockCaptureBackend()
    screen = backend.capture_screen()

    ocr_blocks = [
        OCRBlock(text="Save", x=100, y=200, w=80, h=40, confidence=95.0),
        OCRBlock(text="Search files...", x=300, y=50, w=200, h=30, confidence=92.0),
        OCRBlock(text="Terminal", x=50, y=10, w=60, h=20, confidence=90.0),
        OCRBlock(text="General Label", x=400, y=400, w=100, h=25, confidence=85.0),
    ]

    elements = detector.detect_elements(screen, ocr_blocks)
    assert len(elements) == 4

    # Verify classification
    save_btn = detector.find_element_by_label(elements, "Save")
    assert save_btn is not None
    assert save_btn.element_type == ElementType.BUTTON
    assert save_btn.center_x == 140
    assert save_btn.center_y == 220

    search_box = detector.find_element_by_label(elements, "Search")
    assert search_box is not None
    assert search_box.element_type == ElementType.TEXT_FIELD

    menu = detector.find_element_by_label(elements, "Terminal")
    assert menu is not None
    assert menu.element_type == ElementType.MENU_ITEM


def test_perception_engine_full_observation():
    config = AppConfig(screen_width=1920, screen_height=1080)
    capture_backend = MockCaptureBackend(width=1920, height=1080)
    capture_engine = ScreenCaptureEngine(config=config, backend=capture_backend)

    ocr = OCREngine()
    ocr.set_mock_blocks([
        OCRBlock(text="Run", x=500, y=300, w=60, h=30, confidence=95.0),
    ])
    detector = ElementDetector()
    wm = WindowManager(override_app_name="Visual Studio Code")

    engine = PerceptionEngine(
        config=config,
        capture_engine=capture_engine,
        ocr_engine=ocr,
        element_detector=detector,
        window_manager=wm,
    )

    ctx = engine.observe()

    assert isinstance(ctx, ScreenContext)
    assert ctx.active_window == "Visual Studio Code"
    assert ctx.screen_dimensions == (1920, 1080)
    assert len(ctx.detected_elements) == 1
    assert ctx.detected_elements[0].label == "Run"
    assert "Run" in ctx.visible_text_summary
