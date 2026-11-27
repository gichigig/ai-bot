"""Unit tests for AI reasoning engine, Ollama client, prompt builder, and planner."""
import asyncio
import pytest

from src.core.actions import ClickAction, TypeTextAction, FinishTaskAction
from src.core.config import AppConfig
from src.perception.element_detector import UIElement, ElementType
from src.perception.perception_engine import ScreenContext
from src.perception.screen_capture import MockCaptureBackend
from src.storage.database import ActionRecord
from src.reasoning.ollama_client import (
    OllamaClient,
    MockOllamaClient,
    RemoteInferenceProhibitedError,
)
from src.reasoning.prompt_builder import PromptBuilder
from src.reasoning.planner import ActionPlanner


def test_ollama_client_local_endpoint_policy():
    # Valid local URLs
    OllamaClient(AppConfig(ollama_base_url="http://localhost:11434"))
    OllamaClient(AppConfig(ollama_base_url="http://127.0.0.1:11434"))

    # Remote URLs must be rejected (Rule 3)
    with pytest.raises(RemoteInferenceProhibitedError):
        OllamaClient(AppConfig(ollama_base_url="https://api.openai.com/v1"))

    with pytest.raises(RemoteInferenceProhibitedError):
        OllamaClient(AppConfig(ollama_base_url="http://remote-gpu-server.internal:11434"))


def test_prompt_builder_structure():
    builder = PromptBuilder()
    mock_screen = MockCaptureBackend().capture_screen()
    ctx = ScreenContext(
        active_window="Visual Studio Code",
        screen_dimensions=(1920, 1080),
        detected_elements=[
            UIElement(
                element_type=ElementType.BUTTON,
                label="Save",
                x=100,
                y=100,
                w=50,
                h=30,
                center_x=125,
                center_y=115,
            )
        ],
        visible_text_summary="Save, Run",
        timestamp=100.0,
        captured_screen=mock_screen,
    )
    history = [
        ActionRecord(
            action_id="act-1",
            task_id="t-1",
            sequence_num=1,
            action_type="observe_screen",
            parameters_json="{}",
            expected_result="Screen observed",
            status="SUCCESS",
            execution_time_ms=12.0,
            error=None,
            created_at=99.0,
        )
    ]

    messages = builder.build_messages(
        task_instruction="Save the current open file in VS Code",
        screen_context=ctx,
        recent_actions=history,
    )

    assert len(messages) == 2
    assert messages[0]["role"] == "system"
    assert "UNTRUSTED DATA" in messages[0]["content"]
    assert "click" in messages[0]["content"]

    user_msg = messages[1]["content"]
    assert "Save the current open file in VS Code" in user_msg
    assert "Visual Studio Code" in user_msg
    assert "Save\" at (125, 115)" in user_msg
    assert "Step 1: observe_screen" in user_msg


def test_action_planner_successful_click():
    mock_client = MockOllamaClient()
    mock_client.queue_response("""
    ```json
    {
        "action_type": "click",
        "x": 125,
        "y": 115,
        "button": "left",
        "clicks": 1,
        "expected_result": "Save button clicked",
        "reasoning": "Clicking the Save button in the editor toolbar"
    }
    ```
    """)
    planner = ActionPlanner(ollama_client=mock_client)

    action = asyncio.run(planner.plan_next_action(task_instruction="Save file"))

    assert isinstance(action, ClickAction)
    assert action.x == 125
    assert action.y == 115
    assert action.expected_result == "Save button clicked"
    assert action.reasoning == "Clicking the Save button in the editor toolbar"


def test_action_planner_retry_on_malformed_json():
    mock_client = MockOllamaClient()
    # First response is conversational junk
    mock_client.queue_response("Sure! I will click the save button for you now.")
    # Second response is valid JSON
    mock_client.queue_response('{"action_type": "type_text", "text": "print(123)", "gradual": true, "expected_result": "Code typed"}')

    planner = ActionPlanner(ollama_client=mock_client)
    action = asyncio.run(planner.plan_next_action(task_instruction="Type print"))

    assert isinstance(action, TypeTextAction)
    assert action.text == "print(123)"
    assert len(mock_client.call_history) == 2  # Proves retry occurred


def test_action_planner_exhausted_retries_raises():
    mock_client = MockOllamaClient()
    mock_client.queue_response("invalid 1")
    mock_client.queue_response("invalid 2")
    mock_client.queue_response("invalid 3")

    planner = ActionPlanner(ollama_client=mock_client)
    with pytest.raises(ValueError, match="Failed to obtain a valid action proposal"):
        asyncio.run(planner.plan_next_action(task_instruction="Do work", max_retries=1))
