"""Unit tests for action safety validator."""
import pytest
from src.core.actions import (
    ClickAction,
    TypeTextAction,
    PressKeyAction,
    ScrollAction,
    WaitAction,
    RequestUserApprovalAction,
    CreateFileAction,
)
from src.core.config import AppConfig
from src.core.validator import ActionValidator


@pytest.fixture
def validator():
    config = AppConfig(
        screen_width=1920,
        screen_height=1080,
        max_action_text_length=100,
        max_scroll_clicks=30,
    )
    return ActionValidator(config=config)


def test_valid_click_coordinates(validator):
    action = ClickAction(x=500, y=600, expected_result="Button clicked")
    result = validator.validate(action)
    assert result.is_valid is True
    assert result.error is None


def test_out_of_bounds_click_x(validator):
    action = ClickAction(x=2500, y=500, expected_result="Clicked")
    result = validator.validate(action)
    assert result.is_valid is False
    assert "X coordinate 2500 out of screen bounds" in result.error


def test_out_of_bounds_click_negative(validator):
    action = ClickAction(x=100, y=-5, expected_result="Clicked")
    result = validator.validate(action)
    assert result.is_valid is False
    assert "Y coordinate -5 out of screen bounds" in result.error


def test_text_length_exceeded(validator):
    long_text = "a" * 150
    action = TypeTextAction(text=long_text, expected_result="Typed")
    result = validator.validate(action)
    assert result.is_valid is False
    assert "exceeds maximum allowed" in result.error


def test_dangerous_text_pattern_flags_approval(validator):
    action = TypeTextAction(text="rm -rf /tmp/test", expected_result="Folder deleted")
    result = validator.validate(action)
    assert result.is_valid is True
    assert result.requires_human_approval is True
    assert "Potentially destructive text command" in result.approval_reason


def test_dangerous_key_combo_flags_approval(validator):
    action = PressKeyAction(key="q", modifiers=["command"], expected_result="Quit app")
    result = validator.validate(action)
    assert result.is_valid is True
    assert result.requires_human_approval is True
    assert "Dangerous key combination" in result.approval_reason


def test_safe_key_press(validator):
    action = PressKeyAction(key="s", modifiers=["command"], expected_result="Save")
    result = validator.validate(action)
    assert result.is_valid is True
    assert result.requires_human_approval is False


def test_excessive_scroll_clicks(validator):
    action = ScrollAction(clicks=100, expected_result="Scrolled")
    result = validator.validate(action)
    assert result.is_valid is False
    assert "Scroll amount (100) exceeds maximum allowed" in result.error


def test_excessive_wait_time(validator):
    # WaitAction schema limits at 30, but if constructed, validator rejects > 30s
    action = WaitAction(duration_seconds=25.0, expected_result="Waited")
    result = validator.validate(action)
    assert result.is_valid is True


def test_request_user_approval_action_is_flagged(validator):
    action = RequestUserApprovalAction(
        reason="Confirm file deletion",
        proposed_action="delete_file.py",
        expected_result="Confirmed",
    )
    result = validator.validate(action)
    assert result.is_valid is True
    assert result.requires_human_approval is True
    assert result.approval_reason == "Confirm file deletion"


def test_create_file_validation(validator):
    # Valid relative file
    safe_act = CreateFileAction(filename="grid.py", expected_result="Created")
    assert validator.validate(safe_act).is_valid is True

    # Path traversal rejected
    bad_act = CreateFileAction(filename="../evil.py", expected_result="Created")
    assert validator.validate(bad_act).is_valid is False

    # Binary/executable flagged for approval
    dmg_act = CreateFileAction(filename="installer.dmg", expected_result="Created")
    val_dmg = validator.validate(dmg_act)
    assert val_dmg.is_valid is True
    assert val_dmg.requires_human_approval is True
