"""Unit tests for UI controller, FastAPI web dashboard, and CLI controls."""
import asyncio
import pytest
from starlette.testclient import TestClient

from src.core.config import AppConfig
from src.core.task_runner import TaskRunner, TaskSummary
from src.storage.database import StorageEngine
from src.ui.controller import AgentUIController, UIState
from src.ui.web import create_app


class MockTaskRunner:
    def __init__(self):
        self.run_called = False

    async def run_task(self, instruction, task_id=None, cancel_event=None, on_step_callback=None, on_status_callback=None):
        self.run_called = True
        if on_step_callback:
            class DummyAction:
                action_type = type("DummyType", (), {"value": "click"})()
            class DummyExec:
                status = type("DummyStatus", (), {"value": "SUCCESS"})()
                error = None
            on_step_callback(1, DummyAction(), DummyExec(), None)

        return TaskSummary(
            task_id="mock-task-1",
            status="COMPLETED",
            step_count=1,
            summary="Mock completed",
            duration_seconds=0.1,
        )


@pytest.fixture
def ui_controller(tmp_path):
    config = AppConfig(database_path=str(tmp_path / "test_ui.db"))
    storage = StorageEngine(config.database_path)
    mock_runner = MockTaskRunner()
    return AgentUIController(config=config, task_runner=mock_runner, storage=storage)


def test_ui_controller_lifecycle_and_pause_resume(ui_controller):
    assert ui_controller.state == UIState.IDLE

    # Pause and resume
    ui_controller.state = UIState.RUNNING
    ui_controller.pause()
    assert ui_controller.state == UIState.PAUSED
    assert not ui_controller.pause_event.is_set()

    ui_controller.resume()
    assert ui_controller.state == UIState.RUNNING
    assert ui_controller.pause_event.is_set()

    # Emergency stop
    ui_controller.stop()
    assert ui_controller.state == UIState.STOPPED
    assert ui_controller.cancel_event.is_set()


def test_ui_controller_start_task(ui_controller):
    summary = asyncio.run(ui_controller.start_task("Test task instruction"))
    assert summary.status == "COMPLETED"
    assert ui_controller.current_step == 1
    assert "Finished: COMPLETED" in ui_controller.current_action

    status = ui_controller.get_status()
    assert status["state"] == "IDLE"
    assert status["instruction"] == "Test task instruction"


def test_fastapi_web_endpoints(ui_controller):
    app = create_app(ui_controller)
    client = TestClient(app)

    # 1. GET / (Dashboard HTML)
    resp_html = client.get("/")
    assert resp_html.status_code == 200
    assert "macOS AI Desktop Automation Agent" in resp_html.text

    # 2. GET /api/status
    resp_status = client.get("/api/status")
    assert resp_status.status_code == 200
    data = resp_status.json()
    assert data["state"] == "IDLE"

    # 3. GET /api/model
    resp_model = client.get("/api/model")
    assert resp_model.status_code == 200
    assert "endpoint" in resp_model.json()

    # 4. POST /api/task/start
    resp_start = client.post("/api/task/start", json={"instruction": "Automate something"})
    assert resp_start.status_code == 200
    assert resp_start.json()["status"] == "Task started"

    # 5. POST /api/task/pause, resume, stop
    resp_pause = client.post("/api/task/pause")
    assert resp_pause.status_code == 200
    assert resp_pause.json()["status"] == "Task paused"

    resp_resume = client.post("/api/task/resume")
    assert resp_resume.status_code == 200
    assert resp_resume.json()["status"] == "Task resumed"

    resp_stop = client.post("/api/task/stop")
    assert resp_stop.status_code == 200
    assert resp_stop.json()["status"] == "Emergency stop signal sent"

    # 6. GET /api/history
    resp_history = client.get("/api/history")
    assert resp_history.status_code == 200
    assert isinstance(resp_history.json(), list)
