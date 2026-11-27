"""Unit tests for action verification engine."""
import pytest
from src.core.actions import (
    ClickAction,
    TypeTextAction,
    WaitAction,
    ObserveScreenAction,
    FinishTaskAction,
    CreateFileAction,
)
from src.perception.element_detector import UIElement, ElementType
from src.perception.perception_engine import ScreenContext
from src.perception.screen_capture import MockCaptureBackend
from src.verification.verifier import ActionVerifier


@pytest.fixture
def base_screen():
    mock_screen = MockCaptureBackend().capture_screen()
    return ScreenContext(
        active_window="Visual Studio Code",
        screen_dimensions=(1920, 1080),
        detected_elements=[
            UIElement(element_type=ElementType.BUTTON, label="Save", x=100, y=100, w=50, h=30, center_x=125, center_y=115)
        ],
        visible_text_summary="Save, Run",
        timestamp=100.0,
        captured_screen=mock_screen,
    )


def test_verify_observe_and_wait(base_screen):
    verifier = ActionVerifier()
    res1 = verifier.verify(ObserveScreenAction(expected_result="Observed"), base_screen, base_screen)
    assert res1.verified is True

    res2 = verifier.verify(WaitAction(duration_seconds=1.5, expected_result="Waited"), base_screen, base_screen)
    assert res2.verified is True


def test_verify_text_typing_success(base_screen):
    verifier = ActionVerifier()
    action = TypeTextAction(text="def calculate_total():", expected_result="Function signature typed")

    post_screen = ScreenContext(
        active_window="Visual Studio Code",
        screen_dimensions=(1920, 1080),
        detected_elements=base_screen.detected_elements,
        visible_text_summary="def calculate_total(): Save, Run",
        timestamp=101.0,
        captured_screen=base_screen.captured_screen,
    )

    outcome = verifier.verify(action, base_screen, post_screen)
    assert outcome.verified is True
    assert outcome.confidence >= 0.8


def test_verify_text_typing_focus_loss(base_screen):
    verifier = ActionVerifier()
    action = TypeTextAction(text="print('hello')", expected_result="Typed")

    # Target window switched unexpectedly to Chrome
    post_screen = ScreenContext(
        active_window="Google Chrome",
        screen_dimensions=(1920, 1080),
        detected_elements=[],
        visible_text_summary="New Tab",
        timestamp=101.0,
        captured_screen=base_screen.captured_screen,
    )

    outcome = verifier.verify(action, base_screen, post_screen)
    assert outcome.verified is False
    assert outcome.requires_recovery is True
    assert "Focus shifted" in outcome.observation_notes


def test_verify_click_window_change(base_screen):
    verifier = ActionVerifier()
    action = ClickAction(x=125, y=115, expected_result="Dialog opened")

    post_screen = ScreenContext(
        active_window="Save File Dialog",
        screen_dimensions=(1920, 1080),
        detected_elements=[],
        visible_text_summary="Save As...",
        timestamp=101.0,
        captured_screen=base_screen.captured_screen,
    )

    outcome = verifier.verify(action, base_screen, post_screen)
    assert outcome.verified is True
    assert "Window focus changed" in outcome.observation_notes


def test_verify_click_keyword_match(base_screen):
    verifier = ActionVerifier()
    action = ClickAction(x=125, y=115, expected_result="Confirmation dialog displayed")

    post_screen = ScreenContext(
        active_window="Visual Studio Code",
        screen_dimensions=(1920, 1080),
        detected_elements=base_screen.detected_elements,
        visible_text_summary="Confirmation: File saved successfully.",
        timestamp=101.0,
        captured_screen=base_screen.captured_screen,
    )

    outcome = verifier.verify(action, base_screen, post_screen)
    assert outcome.verified is True
    assert "Expected state change confirmed" in outcome.observation_notes


def test_verify_create_file(base_screen, tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    verifier = ActionVerifier()

    # File doesn't exist yet -> unverified
    action = CreateFileAction(filename="grid.py", expected_result="Created")
    outcome = verifier.verify(action, base_screen, base_screen)
    assert outcome.verified is False

    # File exists -> verified
    (tmp_path / "grid.py").write_text("print('hello')")
    outcome2 = verifier.verify(action, base_screen, base_screen)
    assert outcome2.verified is True
    assert "verified on filesystem" in outcome2.observation_notes
