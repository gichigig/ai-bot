"""State controller managing execution lifecycle, pause/resume, and status reporting."""
import asyncio
from enum import Enum
import time
from typing import Any, Dict, List, Optional
import urllib.request
import urllib.error

from src.core.config import AppConfig
from src.core.task_runner import TaskRunner, TaskSummary
from src.storage.database import StorageEngine


class UIState(str, Enum):
    IDLE = "IDLE"
    RUNNING = "RUNNING"
    PAUSED = "PAUSED"
    STOPPED = "STOPPED"
    ERROR = "ERROR"


class AgentUIController:
    """Coordinates task execution, user controls, and state reporting."""

    def __init__(
        self,
        config: Optional[AppConfig] = None,
        task_runner: Optional[TaskRunner] = None,
        storage: Optional[StorageEngine] = None,
        approval_callback: Optional[Any] = None,
    ):
        self.config = config or AppConfig.load()
        self.storage = storage or StorageEngine(self.config.database_path)
        self.approval_callback = approval_callback
        self.task_runner = task_runner or TaskRunner(
            config=self.config,
            storage=self.storage,
            approval_callback=approval_callback,
        )

        self.state: UIState = UIState.IDLE
        self.current_task_id: Optional[str] = None
        self.current_instruction: Optional[str] = None
        self.current_action: Optional[str] = None
        self.current_step: int = 0
        self.errors: List[str] = []

        self.cancel_event = asyncio.Event()
        self.pause_event = asyncio.Event()
        self.pause_event.set()  # Not paused by default
        self._active_task_handle: Optional[asyncio.Task] = None

    def pause(self) -> None:
        """Pause execution between action steps."""
        if self.state == UIState.RUNNING:
            self.pause_event.clear()
            self.state = UIState.PAUSED

    def resume(self) -> None:
        """Resume paused execution."""
        if self.state == UIState.PAUSED:
            self.pause_event.set()
            self.state = UIState.RUNNING

    def stop(self) -> None:
        """Trigger emergency stop."""
        self.cancel_event.set()
        self.pause_event.set()  # Unblock if currently paused so loop can terminate
        self.state = UIState.STOPPED

    async def check_model_status(self) -> Dict[str, Any]:
        """Verify Ollama server reachability and active model."""
        endpoint = f"{self.config.ollama_base_url.rstrip('/')}/api/tags"
        try:
            req = urllib.request.Request(endpoint, headers={"User-Agent": "macOS-AI-Agent"})
            with urllib.request.urlopen(req, timeout=2.0) as resp:
                if resp.status == 200:
                    return {
                        "online": True,
                        "endpoint": self.config.ollama_base_url,
                        "model": self.config.ollama_model,
                    }
        except Exception as e:
            return {
                "online": False,
                "endpoint": self.config.ollama_base_url,
                "error": str(e),
                "model": self.config.ollama_model,
            }
        return {"online": False, "endpoint": self.config.ollama_base_url, "model": self.config.ollama_model}

    def get_status(self) -> Dict[str, Any]:
        """Return real-time state for UI display."""
        return {
            "state": self.state.value,
            "task_id": self.current_task_id,
            "instruction": self.current_instruction,
            "current_action": self.current_action,
            "current_step": self.current_step,
            "errors": self.errors[-5:] if self.errors else [],
        }

    def get_history(self, limit: int = 10) -> List[Dict[str, Any]]:
        """Retrieve recent task history from SQLite."""
        with self.storage._get_connection() as conn:
            rows = conn.execute(
                "SELECT * FROM tasks ORDER BY created_at DESC LIMIT ?;",
                (limit,),
            ).fetchall()
            return [
                {
                    "task_id": r["task_id"],
                    "instruction": r["instruction"],
                    "status": r["status"],
                    "created_at": r["created_at"],
                    "finished_at": r["finished_at"],
                    "summary": r["summary"],
                }
                for r in rows
            ]

    async def start_task(
        self,
        instruction: str,
        on_status_callback: Optional[Any] = None,
    ) -> TaskSummary:
        """Start executing a user task."""
        self.cancel_event.clear()
        self.pause_event.set()
        self.errors.clear()
        self.state = UIState.RUNNING
        self.current_instruction = instruction
        self.current_step = 0
        self.current_action = "Initializing..."

        def on_step(step, action, exec_res, verif):
            self.current_step = step
            self.current_action = f"{action.action_type.value} -> {exec_res.status.value}"
            if exec_res.error:
                self.errors.append(f"Step {step}: {exec_res.error}")

        try:
            summary = await self.task_runner.run_task(
                instruction=instruction,
                cancel_event=self.cancel_event,
                on_step_callback=on_step,
                on_status_callback=on_status_callback,
            )
            self.current_task_id = summary.task_id
            self.state = UIState.IDLE if summary.status == "COMPLETED" else UIState.STOPPED
            self.current_action = f"Finished: {summary.status}"
            return summary
        except Exception as e:
            self.state = UIState.ERROR
            self.errors.append(str(e))
            self.current_action = f"Error: {e}"
            raise
