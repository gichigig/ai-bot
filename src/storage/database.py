"""SQLite storage engine for tasks, actions, and audit logs with sensitive data scrubbing."""
from dataclasses import dataclass
import json
import re
import sqlite3
import time
from typing import Any, Dict, List, Optional


@dataclass
class TaskRecord:
    task_id: str
    instruction: str
    status: str
    created_at: float
    finished_at: Optional[float] = None
    summary: Optional[str] = None


@dataclass
class ActionRecord:
    action_id: str
    task_id: str
    sequence_num: int
    action_type: str
    parameters_json: str
    expected_result: str
    status: str
    execution_time_ms: Optional[float] = None
    error: Optional[str] = None
    created_at: float = 0.0


# Redaction patterns for sensitive data
_SENSITIVE_KEY_PATTERNS = [
    re.compile(r"passw(or)?d", re.IGNORECASE),
    re.compile(r"token", re.IGNORECASE),
    re.compile(r"api[_-]?key", re.IGNORECASE),
    re.compile(r"secret", re.IGNORECASE),
    re.compile(r"auth", re.IGNORECASE),
]


def scrub_sensitive_dict(data: Any) -> Any:
    """Recursively scrub sensitive keys and credential patterns from dictionaries or lists."""
    if isinstance(data, dict):
        scrubbed = {}
        for k, v in data.items():
            if any(pattern.search(str(k)) for pattern in _SENSITIVE_KEY_PATTERNS):
                scrubbed[k] = "[REDACTED]"
            else:
                scrubbed[k] = scrub_sensitive_dict(v)
        return scrubbed
    elif isinstance(data, list):
        return [scrub_sensitive_dict(item) for item in data]
    return data


class StorageEngine:
    """Manages SQLite storage for the automation agent."""

    def __init__(self, db_path: str = "agent_history.db"):
        self.db_path = db_path
        self._init_db()

    def _get_connection(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON;")
        return conn

    def _init_db(self) -> None:
        """Create necessary database tables if they do not exist."""
        with self._get_connection() as conn:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS tasks (
                    task_id TEXT PRIMARY KEY,
                    instruction TEXT NOT NULL,
                    status TEXT NOT NULL,
                    created_at REAL NOT NULL,
                    finished_at REAL,
                    summary TEXT
                );
            """)
            conn.execute("""
                CREATE TABLE IF NOT EXISTS actions (
                    action_id TEXT PRIMARY KEY,
                    task_id TEXT NOT NULL,
                    sequence_num INTEGER NOT NULL,
                    action_type TEXT NOT NULL,
                    parameters_json TEXT NOT NULL,
                    expected_result TEXT NOT NULL,
                    status TEXT NOT NULL,
                    execution_time_ms REAL,
                    error TEXT,
                    created_at REAL NOT NULL,
                    FOREIGN KEY(task_id) REFERENCES tasks(task_id)
                );
            """)
            conn.execute("""
                CREATE TABLE IF NOT EXISTS audit_logs (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    task_id TEXT,
                    event_type TEXT NOT NULL,
                    details TEXT NOT NULL,
                    timestamp REAL NOT NULL
                );
            """)
            conn.commit()

    def create_task(self, task_id: str, instruction: str) -> TaskRecord:
        """Create and store a new task."""
        now = time.time()
        record = TaskRecord(
            task_id=task_id,
            instruction=instruction,
            status="PENDING",
            created_at=now,
        )
        with self._get_connection() as conn:
            conn.execute(
                "INSERT INTO tasks (task_id, instruction, status, created_at) VALUES (?, ?, ?, ?);",
                (record.task_id, record.instruction, record.status, record.created_at),
            )
            conn.commit()
        self.log_audit_event(task_id, "TASK_CREATED", f"Task started with instruction: {instruction[:100]}")
        return record

    def update_task_status(
        self,
        task_id: str,
        status: str,
        summary: Optional[str] = None,
    ) -> None:
        """Update status and summary of an existing task."""
        now = time.time() if status in ("COMPLETED", "FAILED", "CANCELLED") else None
        with self._get_connection() as conn:
            conn.execute(
                """
                UPDATE tasks
                SET status = ?, finished_at = COALESCE(?, finished_at), summary = COALESCE(?, summary)
                WHERE task_id = ?;
                """,
                (status, now, summary, task_id),
            )
            conn.commit()
        self.log_audit_event(task_id, f"TASK_{status}", summary or f"Task transitioned to status {status}")

    def log_action(
        self,
        action_id: str,
        task_id: str,
        sequence_num: int,
        action_type: str,
        parameters: Dict[str, Any],
        expected_result: str,
        status: str = "PROPOSED",
    ) -> ActionRecord:
        """Record an action proposal, scrubbing any sensitive parameters."""
        sanitized_params = scrub_sensitive_dict(parameters)
        params_json = json.dumps(sanitized_params)
        now = time.time()

        record = ActionRecord(
            action_id=action_id,
            task_id=task_id,
            sequence_num=sequence_num,
            action_type=action_type,
            parameters_json=params_json,
            expected_result=expected_result,
            status=status,
            created_at=now,
        )

        with self._get_connection() as conn:
            conn.execute(
                """
                INSERT INTO actions (
                    action_id, task_id, sequence_num, action_type,
                    parameters_json, expected_result, status, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?);
                """,
                (
                    record.action_id,
                    record.task_id,
                    record.sequence_num,
                    record.action_type,
                    record.parameters_json,
                    record.expected_result,
                    record.status,
                    record.created_at,
                ),
            )
            conn.commit()
        return record

    def update_action_result(
        self,
        action_id: str,
        status: str,
        execution_time_ms: Optional[float] = None,
        error: Optional[str] = None,
    ) -> None:
        """Update execution outcome of an action."""
        with self._get_connection() as conn:
            conn.execute(
                """
                UPDATE actions
                SET status = ?, execution_time_ms = ?, error = ?
                WHERE action_id = ?;
                """,
                (status, execution_time_ms, error, action_id),
            )
            conn.commit()

    def log_audit_event(self, task_id: Optional[str], event_type: str, details: str) -> None:
        """Record an immutable audit event."""
        now = time.time()
        with self._get_connection() as conn:
            conn.execute(
                "INSERT INTO audit_logs (task_id, event_type, details, timestamp) VALUES (?, ?, ?, ?);",
                (task_id, event_type, details, now),
            )
            conn.commit()

    def get_task(self, task_id: str) -> Optional[TaskRecord]:
        """Fetch a task record by ID."""
        with self._get_connection() as conn:
            row = conn.execute("SELECT * FROM tasks WHERE task_id = ?;", (task_id,)).fetchone()
            if not row:
                return None
            return TaskRecord(
                task_id=row["task_id"],
                instruction=row["instruction"],
                status=row["status"],
                created_at=row["created_at"],
                finished_at=row["finished_at"],
                summary=row["summary"],
            )

    def get_task_actions(self, task_id: str) -> List[ActionRecord]:
        """Fetch all actions for a specific task ordered by sequence number."""
        with self._get_connection() as conn:
            rows = conn.execute(
                "SELECT * FROM actions WHERE task_id = ? ORDER BY sequence_num ASC;",
                (task_id,),
            ).fetchall()
            return [
                ActionRecord(
                    action_id=r["action_id"],
                    task_id=r["task_id"],
                    sequence_num=r["sequence_num"],
                    action_type=r["action_type"],
                    parameters_json=r["parameters_json"],
                    expected_result=r["expected_result"],
                    status=r["status"],
                    execution_time_ms=r["execution_time_ms"],
                    error=r["error"],
                    created_at=r["created_at"],
                )
                for r in rows
            ]
