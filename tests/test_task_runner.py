"""Unit tests for closed-loop task execution lifecycle."""
import asyncio
import pytest

from src.core.actions import ClickAction, TypeTextAction, FinishTaskAction
from src.core.config import AppConfig
from src.core.task_runner import TaskRunner
from src.storage.database import StorageEngine
from src.perception.screen_capture import MockCaptureBackend, ScreenCaptureEngine
from src.perception.ocr_engine import OCREngine, OCRBlock
from src.perception.element_detector import ElementDetector
from src.perception.perception_engine import PerceptionEngine
from src.automation.mouse_controller import MouseController, MockMouseBackend
from src.automation.typing_controller import TypingController, MockKeyboardBackend
from src.automation.typing_config import TypingConfig
from src.automation.window_manager import WindowManager
from src.automation.executor import ActionExecutor
from src.reasoning.ollama_client import MockOllamaClient
from src.reasoning.planner import ActionPlanner
from src.verification.verifier import ActionVerifier


@pytest.fixture
def task_runner(tmp_path):
    config = AppConfig(
        screen_width=1920,
        screen_height=1080,
        max_task_steps=5,
        database_path=str(tmp_path / "test_runner.db"),
    )
    storage = StorageEngine(config.database_path)

    # Perception
    capture_backend = MockCaptureBackend()
    capture_engine = ScreenCaptureEngine(config=config, backend=capture_backend)
    ocr = OCREngine()
    ocr.set_mock_blocks([OCRBlock(text="Save", x=100, y=100, w=50, h=30, confidence=95.0)])
    detector = ElementDetector()
    wm = WindowManager(override_app_name="Code")
    perception = PerceptionEngine(
        config=config,
        capture_engine=capture_engine,
        ocr_engine=ocr,
        element_detector=detector,
        window_manager=wm,
    )

    # Automation
    mouse_backend = MockMouseBackend()
    mouse = MouseController(config=config, backend=mouse_backend)
    typing_backend = MockKeyboardBackend()
    typing_cfg = TypingConfig(gradual_typing=False, require_window_focus=False)
    typing = TypingController(config=typing_cfg, backend=typing_backend, window_manager=wm)
    executor = ActionExecutor(
        config=config,
        storage=storage,
        mouse=mouse,
        typing=typing,
    )

    # Reasoning
    mock_ollama = MockOllamaClient()
    planner = ActionPlanner(ollama_client=mock_ollama)

    verifier = ActionVerifier()

    runner = TaskRunner(
        config=config,
        storage=storage,
        perception=perception,
        planner=planner,
        executor=executor,
        verifier=verifier,
    )
    runner.mock_ollama = mock_ollama
    return runner


def test_task_runner_completes_multi_step_flow(task_runner):
    # Queue sequence of 3 actions from Qwen
    task_runner.mock_ollama.queue_response('{"action_type": "click", "x": 125, "y": 115, "expected_result": "Save button clicked"}')
    task_runner.mock_ollama.queue_response('{"action_type": "type_text", "text": "pass", "gradual": false, "expected_result": "Code entered"}')
    task_runner.mock_ollama.queue_response('{"action_type": "finish_task", "summary": "Code successfully written and saved", "success": true, "expected_result": "Done"}')

    steps_recorded = []
    def on_step(step, action, exec_res, verif):
        steps_recorded.append((step, action.action_type.value, exec_res.status.value))

    summary = asyncio.run(
        task_runner.run_task(
            instruction="Write pass and save in VS Code",
            on_step_callback=on_step,
        )
    )

    assert summary.status == "COMPLETED"
    assert summary.step_count == 3
    assert "Code successfully written and saved" in summary.summary
    assert len(steps_recorded) == 2  # Step 1 click, step 2 type (step 3 finish breaks before dispatch)

    # Check database persistence
    task_record = task_runner.storage.get_task(summary.task_id)
    assert task_record.status == "COMPLETED"
    actions = task_runner.storage.get_task_actions(summary.task_id)
    assert len(actions) == 2
    assert actions[0].action_type == "click"
    assert actions[1].action_type == "type_text"


def test_task_runner_step_limit_termination(task_runner):
    # Queue endless click actions without finishing
    for _ in range(10):
        task_runner.mock_ollama.queue_response('{"action_type": "click", "x": 50, "y": 50, "expected_result": "Loop click"}')

    summary = asyncio.run(task_runner.run_task("Endless task"))

    assert summary.status == "FAILED"
    assert summary.step_count == 5  # Config max_task_steps is 5
    assert "Exceeded maximum allowed step limit" in summary.summary


def test_task_runner_emergency_cancellation(task_runner):
    cancel_evt = asyncio.Event()
    cancel_evt.set()  # Cancel before starting

    summary = asyncio.run(task_runner.run_task("Task to cancel", cancel_event=cancel_evt))

    assert summary.status == "CANCELLED"
    assert "Emergency cancellation" in summary.summary


def test_task_runner_auto_routes_step1_type_to_create_file(task_runner, tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    # Model mistakenly jumps straight to type_text at step 1 for a file creation instruction
    task_runner.mock_ollama.queue_response('{"action_type": "type_text", "text": "print(\'hello\')", "expected_result": "Code typed"}')
    task_runner.mock_ollama.queue_response('{"action_type": "finish_task", "summary": "Done", "success": true, "expected_result": "Complete"}')

    summary = asyncio.run(task_runner.run_task("Create a python script grid.py with a grid"))

    assert summary.status == "COMPLETED"
    # Physical file grid.py must have been created on disk
    assert (tmp_path / "grid.py").exists()
    assert (tmp_path / "grid.py").read_text(encoding="utf-8") == "print('hello')"
