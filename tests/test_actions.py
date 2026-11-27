"""Unit tests for action schemas and parser."""
import pytest
from src.core.actions import (
    ActionType,
    ClickAction,
    DoubleClickAction,
    RightClickAction,
    TypeTextAction,
    PressKeyAction,
    ScrollAction,
    WaitAction,
    FinishTaskAction,
    RequestUserApprovalAction,
    ObserveScreenAction,
    CreateFileAction,
    parse_action,
)


def test_click_action_parsing():
    payload = {
        "action_type": "click",
        "x": 450,
        "y": 300,
        "button": "left",
        "expected_result": "Button clicked",
    }
    action = parse_action(payload)
    assert isinstance(action, ClickAction)
    assert action.x == 450
    assert action.y == 300
    assert action.action_type == ActionType.CLICK
    assert action.expected_result == "Button clicked"


def test_type_text_action_parsing():
    payload = {
        "action_type": "type_text",
        "text": "print('hello')",
        "gradual": True,
        "expected_result": "Code typed into editor",
    }
    action = parse_action(payload)
    assert isinstance(action, TypeTextAction)
    assert action.text == "print('hello')"
    assert action.gradual is True


def test_markdown_codeblock_json_parsing():
    raw_response = """
    Here is the proposed action:
    ```json
    {
        "action_type": "press_key",
        "key": "s",
        "modifiers": ["command"],
        "expected_result": "File saved",
        "reasoning": "Saving file in VS Code"
    }
    ```
    """
    action = parse_action(raw_response)
    assert isinstance(action, PressKeyAction)
    assert action.key == "s"
    assert action.modifiers == ["command"]
    assert action.reasoning == "Saving file in VS Code"


def test_invalid_action_type_raises():
    with pytest.raises(ValueError, match="Unknown or unsupported action_type"):
        parse_action({"action_type": "execute_bash", "expected_result": "Run shell"})


def test_create_file_alias_mapping():
    action = parse_action({"action_type": "create_file", "filename": "grid.py"})
    assert isinstance(action, CreateFileAction)
    assert action.filename == "grid.py"
    assert "grid.py" in action.expected_result


def test_save_file_alias_mapping():
    action = parse_action({"action_type": "save_file"})
    assert isinstance(action, PressKeyAction)
    assert action.key == "s"
    assert action.modifiers == ["command"]


def test_write_file_alias_mapping():
    action = parse_action({"action_type": "write_file", "content": "import sys"})
    assert isinstance(action, TypeTextAction)
    assert action.text == "import sys"


def test_write_file_with_filename_maps_to_create_file():
    action = parse_action({"action_type": "write_file", "filename": "game.py", "content": "import pygame"})
    assert isinstance(action, CreateFileAction)
    assert action.filename == "game.py"
    assert action.initial_content == "import pygame"


def test_missing_action_type_raises():
    with pytest.raises(ValueError, match="Missing required field 'action_type'"):
        parse_action({"x": 10, "expected_result": "Do something"})


def test_missing_expected_result_raises():
    with pytest.raises(Exception):
        parse_action({"action_type": "click", "x": 100, "y": 200})


def test_all_action_types_instantiable():
    actions = [
        ObserveScreenAction(expected_result="Screen captured"),
        ClickAction(x=10, y=20, expected_result="Clicked"),
        DoubleClickAction(x=10, y=20, expected_result="Double clicked"),
        RightClickAction(x=10, y=20, expected_result="Context menu opened"),
        TypeTextAction(text="test", expected_result="Text entered"),
        PressKeyAction(key="enter", expected_result="Line submitted"),
        ScrollAction(clicks=5, expected_result="Scrolled down"),
        WaitAction(duration_seconds=2.0, expected_result="Waited"),
        FinishTaskAction(summary="Task done", success=True, expected_result="Completed"),
        RequestUserApprovalAction(reason="Needs auth", proposed_action="Delete file", expected_result="Approved"),
        CreateFileAction(filename="test.py", expected_result="Created"),
    ]
    assert len(actions) == 11


def test_json_with_raw_newlines_and_trailing_commas():
    # Model often outputs raw literal newlines in multi-line code and trailing commas
    raw = '{\n  "action_type": "type_text",\n  "text": "class Grid:\n    def __init__(self):\n        pass",\n  "expected_result": "Typed code",\n}'
    action = parse_action(raw)
    assert isinstance(action, TypeTextAction)
    assert "class Grid:" in action.text
    assert action.expected_result == "Typed code"
