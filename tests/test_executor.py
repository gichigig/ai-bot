"""Unit tests for desktop action execution engine, approval gating, and audit logging."""
import asyncio
import pytest

from src.core.actions import (
    ClickAction,
    TypeTextAction,
    PressKeyAction,
    ScrollAction,
    WaitAction,
    CreateFileAction,
)
from src.core.config import AppConfig
from src.core.validator import ActionValidator
from src.storage.database import StorageEngine
from src.automation.mouse_controller import MouseController, MockMouseBackend
from src.automation.typing_controller import TypingController, MockKeyboardBackend
from src.automation.typing_config import TypingConfig
from src.automation.window_manager import WindowManager
from src.automation.executor import ActionExecutor, ExecutionStatus


@pytest.fixture
def executor(tmp_path):
    config = AppConfig(
        screen_width=1920,
        screen_height=1080,
        database_path=str(tmp_path / "test_exec.db"),
    )
    storage = StorageEngine(db_path=config.database_path)
    validator = ActionValidator(config=config)
    mouse_backend = MockMouseBackend()
    mouse = MouseController(config=config, backend=mouse_backend)

    typing_backend = MockKeyboardBackend()
    wm = WindowManager(override_app_name="Code")
    typing_cfg = TypingConfig(
        gradual_typing=False,
        target_app_name="Code",
        require_window_focus=False,
    )
    typing = TypingController(config=typing_cfg, backend=typing_backend, window_manager=wm)

    return ActionExecutor(
        config=config,
        validator=validator,
        storage=storage,
        mouse=mouse,
        typing=typing,
    )


def test_execute_click_action(executor):
    executor.storage.create_task("task-1", "Test click")
    action = ClickAction(x=300, y=400, expected_result="Clicked button")

    result = asyncio.run(executor.execute_action(action, task_id="task-1", sequence_num=1))

    assert result.status == ExecutionStatus.SUCCESS
    assert result.execution_time_ms >= 0
    assert executor.mouse.backend.click_history == [(300, 400, "left", 1)]

    # Check database record
    actions = executor.storage.get_task_actions("task-1")
    assert len(actions) == 1
    assert actions[0].status == "SUCCESS"


def test_execute_type_text_action(executor):
    executor.storage.create_task("task-2", "Test type text")
    action = TypeTextAction(text="hello world", expected_result="Typed hello")

    result = asyncio.run(executor.execute_action(action, task_id="task-2", sequence_num=1))

    assert result.status == ExecutionStatus.SUCCESS
    assert executor.typing.backend.get_typed_text() == "hello world"


def test_execute_press_key_action(executor):
    executor.storage.create_task("task-3", "Test key press")
    action = PressKeyAction(key="s", modifiers=["command"], expected_result="Saved")

    result = asyncio.run(executor.execute_action(action, task_id="task-3", sequence_num=1))

    assert result.status == ExecutionStatus.SUCCESS
    assert executor.typing.backend.pressed_keys == [("s", ["command"])]


def test_execute_scroll_action(executor):
    executor.storage.create_task("task-4", "Test scroll")
    action = ScrollAction(clicks=3, x=500, y=500, expected_result="Scrolled down")

    result = asyncio.run(executor.execute_action(action, task_id="task-4", sequence_num=1))

    assert result.status == ExecutionStatus.SUCCESS
    assert executor.mouse.backend.scroll_history == [(3, 500, 500)]


def test_execute_out_of_bounds_rejection(executor):
    executor.storage.create_task("task-5", "Test bad coordinate")
    action = ClickAction(x=3000, y=500, expected_result="Invalid click")

    result = asyncio.run(executor.execute_action(action, task_id="task-5", sequence_num=1))

    assert result.status == ExecutionStatus.REJECTED
    assert "out of screen bounds" in result.error
    assert len(executor.mouse.backend.click_history) == 0

    actions = executor.storage.get_task_actions("task-5")
    assert actions[0].status == "REJECTED"


def test_execute_human_approval_required(executor):
    executor.storage.create_task("task-6", "Test dangerous action")
    action = TypeTextAction(text="rm -rf /test", expected_result="Files removed")

    # No approval callback configured -> should halt and require approval
    result = asyncio.run(executor.execute_action(action, task_id="task-6", sequence_num=1))

    assert result.status == ExecutionStatus.REQUIRES_APPROVAL
    assert result.requires_user_approval is True
    assert "destructive text command" in result.approval_reason
    assert len(executor.typing.backend.typed_characters) == 0  # Did NOT execute


def test_execute_human_approval_granted(executor):
    executor.storage.create_task("task-7", "Test dangerous action with approval")
    executor.approval_callback = lambda act_type, reason: True  # Grant approval
    action = TypeTextAction(text="sudo apt update", expected_result="Updated")

    result = asyncio.run(executor.execute_action(action, task_id="task-7", sequence_num=1))

    assert result.status == ExecutionStatus.SUCCESS
    assert "sudo apt update" in executor.typing.backend.get_typed_text()


def test_execute_pre_cancellation(executor):
    executor.storage.create_task("task-8", "Test cancellation")
    cancel_evt = asyncio.Event()
    cancel_evt.set()  # Cancelled before start

    action = ClickAction(x=100, y=100, expected_result="Clicked")
    result = asyncio.run(executor.execute_action(action, task_id="task-8", sequence_num=1, cancel_event=cancel_evt))

    assert result.status == ExecutionStatus.CANCELLED
    assert len(executor.mouse.backend.click_history) == 0


def test_execute_create_file_action(executor, tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    executor.storage.create_task("task-9", "Test create file")
    action = CreateFileAction(filename="grid.py", expected_result="Created grid.py")

    result = asyncio.run(executor.execute_action(action, task_id="task-9", sequence_num=1))

    assert result.status == ExecutionStatus.SUCCESS
    # Physical file should exist in cwd
    assert (tmp_path / "grid.py").exists()
    # Should have emitted Cmd+P and typed filename
    assert ("p", ["command"]) in executor.typing.backend.pressed_keys
    assert "grid.py" in executor.typing.backend.get_typed_text()
