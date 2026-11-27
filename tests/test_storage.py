"""Unit tests for SQLite storage engine and audit logging."""
import os
import pytest
from src.storage.database import StorageEngine, scrub_sensitive_dict


@pytest.fixture
def storage(tmp_path):
    db_file = tmp_path / "test_agent_history.db"
    return StorageEngine(db_path=str(db_file))


def test_task_lifecycle(storage):
    task = storage.create_task("task-100", "Open VS Code and write test.py")
    assert task.task_id == "task-100"
    assert task.status == "PENDING"

    # Fetch task
    fetched = storage.get_task("task-100")
    assert fetched is not None
    assert fetched.instruction == "Open VS Code and write test.py"
    assert fetched.status == "PENDING"

    # Update status
    storage.update_task_status("task-100", "COMPLETED", summary="File written successfully")
    updated = storage.get_task("task-100")
    assert updated.status == "COMPLETED"
    assert updated.summary == "File written successfully"
    assert updated.finished_at is not None


def test_action_logging_and_ordering(storage):
    storage.create_task("task-200", "Automate text entry")

    storage.log_action(
        action_id="act-1",
        task_id="task-200",
        sequence_num=1,
        action_type="click",
        parameters={"x": 100, "y": 200},
        expected_result="Clicked editor",
    )
    storage.log_action(
        action_id="act-2",
        task_id="task-200",
        sequence_num=2,
        action_type="type_text",
        parameters={"text": "hello"},
        expected_result="Text typed",
    )

    actions = storage.get_task_actions("task-200")
    assert len(actions) == 2
    assert actions[0].action_id == "act-1"
    assert actions[0].sequence_num == 1
    assert actions[1].action_id == "act-2"
    assert actions[1].sequence_num == 2

    # Update action result
    storage.update_action_result("act-1", status="SUCCESS", execution_time_ms=45.2)
    updated_actions = storage.get_task_actions("task-200")
    assert updated_actions[0].status == "SUCCESS"
    assert updated_actions[0].execution_time_ms == 45.2


def test_sensitive_data_scrubbing(storage):
    sensitive_data = {
        "username": "developer",
        "password": "supersecretpassword123",
        "api_key": "sk-1234567890",
        "nested": {
            "oauth_token": "bearer xyz",
            "normal_field": "safe_value",
        },
    }
    scrubbed = scrub_sensitive_dict(sensitive_data)
    assert scrubbed["password"] == "[REDACTED]"
    assert scrubbed["api_key"] == "[REDACTED]"
    assert scrubbed["nested"]["oauth_token"] == "[REDACTED]"
    assert scrubbed["nested"]["normal_field"] == "safe_value"
    assert scrubbed["username"] == "developer"

    # Verify when logging action
    storage.create_task("task-300", "Login task")
    storage.log_action(
        action_id="act-sec-1",
        task_id="task-300",
        sequence_num=1,
        action_type="type_text",
        parameters=sensitive_data,
        expected_result="Submitted",
    )
    actions = storage.get_task_actions("task-300")
    assert "[REDACTED]" in actions[0].parameters_json
    assert "supersecretpassword123" not in actions[0].parameters_json
