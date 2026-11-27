"""Unified desktop action execution engine with safety gating and audit logging."""
import asyncio
from dataclasses import dataclass
from enum import Enum
import time
from typing import Callable, Optional

from src.core.actions import (
    ActionProposal,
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
)
from src.core.config import AppConfig
from src.core.validator import ActionValidator
from src.storage.database import StorageEngine
from src.automation.mouse_controller import MouseController
from src.automation.typing_controller import TypingController, TypingCancelledError


class ExecutionStatus(str, Enum):
    SUCCESS = "SUCCESS"
    FAILED = "FAILED"
    REJECTED = "REJECTED"
    CANCELLED = "CANCELLED"
    REQUIRES_APPROVAL = "REQUIRES_APPROVAL"


@dataclass
class ExecutionResult:
    action_id: str
    status: ExecutionStatus
    execution_time_ms: float
    error: Optional[str] = None
    requires_user_approval: bool = False
    approval_reason: Optional[str] = None


class ActionExecutor:
    """
    Executes validated actions through desktop controllers.
    Enforces safety validation, approval gating, emergency cancellation, and audit logging.
    """

    def __init__(
        self,
        config: Optional[AppConfig] = None,
        validator: Optional[ActionValidator] = None,
        storage: Optional[StorageEngine] = None,
        mouse: Optional[MouseController] = None,
        typing: Optional[TypingController] = None,
        approval_callback: Optional[Callable[[str, str], bool]] = None,
    ):
        self.config = config or AppConfig()
        self.validator = validator or ActionValidator(self.config)
        self.storage = storage or StorageEngine(self.config.database_path)
        self.mouse = mouse or MouseController(self.config)
        self.typing = typing or TypingController()
        self.approval_callback = approval_callback

    async def execute_action(
        self,
        action: ActionProposal,
        task_id: str,
        sequence_num: int,
        action_id: Optional[str] = None,
        cancel_event: Optional[asyncio.Event] = None,
    ) -> ExecutionResult:
        """
        Validate, dispatch, and log execution of an action proposal.
        """
        act_id = action_id or f"{task_id}-act-{sequence_num}"
        start_time = time.time()

        # 1. Log action proposal into storage
        self.storage.log_action(
            action_id=act_id,
            task_id=task_id,
            sequence_num=sequence_num,
            action_type=action.action_type.value,
            parameters=action.model_dump(exclude={"action_type", "expected_result", "timeout_seconds", "reasoning"}),
            expected_result=action.expected_result,
            status="PROPOSED",
        )

        # 2. Check for emergency cancellation before execution
        if cancel_event and cancel_event.is_set():
            duration_ms = (time.time() - start_time) * 1000.0
            self.storage.update_action_result(act_id, status=ExecutionStatus.CANCELLED.value, execution_time_ms=duration_ms)
            return ExecutionResult(
                action_id=act_id,
                status=ExecutionStatus.CANCELLED,
                execution_time_ms=duration_ms,
                error="Cancelled before execution",
            )

        # 3. Validate against safety bounds
        val_result = self.validator.validate(action)
        if not val_result.is_valid:
            duration_ms = (time.time() - start_time) * 1000.0
            self.storage.update_action_result(
                act_id,
                status=ExecutionStatus.REJECTED.value,
                execution_time_ms=duration_ms,
                error=val_result.error,
            )
            return ExecutionResult(
                action_id=act_id,
                status=ExecutionStatus.REJECTED,
                execution_time_ms=duration_ms,
                error=val_result.error,
            )

        # 4. Human Approval Gating (Rule 9)
        if val_result.requires_human_approval:
            is_approved = False
            if self.approval_callback:
                is_approved = self.approval_callback(action.action_type.value, val_result.approval_reason or "")

            if not is_approved:
                duration_ms = (time.time() - start_time) * 1000.0
                self.storage.update_action_result(
                    act_id,
                    status=ExecutionStatus.REQUIRES_APPROVAL.value,
                    execution_time_ms=duration_ms,
                    error=val_result.approval_reason,
                )
                return ExecutionResult(
                    action_id=act_id,
                    status=ExecutionStatus.REQUIRES_APPROVAL,
                    execution_time_ms=duration_ms,
                    requires_user_approval=True,
                    approval_reason=val_result.approval_reason,
                )

        # 5. Dispatch action to appropriate input controller
        try:
            await self._dispatch_action(action, cancel_event=cancel_event)
            duration_ms = (time.time() - start_time) * 1000.0
            self.storage.update_action_result(
                act_id,
                status=ExecutionStatus.SUCCESS.value,
                execution_time_ms=duration_ms,
            )
            return ExecutionResult(
                action_id=act_id,
                status=ExecutionStatus.SUCCESS,
                execution_time_ms=duration_ms,
            )

        except TypingCancelledError as e:
            duration_ms = (time.time() - start_time) * 1000.0
            self.storage.update_action_result(
                act_id,
                status=ExecutionStatus.CANCELLED.value,
                execution_time_ms=duration_ms,
                error=str(e),
            )
            return ExecutionResult(
                action_id=act_id,
                status=ExecutionStatus.CANCELLED,
                execution_time_ms=duration_ms,
                error=str(e),
            )

        except Exception as e:
            duration_ms = (time.time() - start_time) * 1000.0
            self.storage.update_action_result(
                act_id,
                status=ExecutionStatus.FAILED.value,
                execution_time_ms=duration_ms,
                error=str(e),
            )
            return ExecutionResult(
                action_id=act_id,
                status=ExecutionStatus.FAILED,
                execution_time_ms=duration_ms,
                error=str(e),
            )

    async def _dispatch_action(
        self,
        action: ActionProposal,
        cancel_event: Optional[asyncio.Event] = None,
    ) -> None:
        """Low-level dispatch to respective input controller."""
        if isinstance(action, ClickAction):
            self.mouse.click(action.x, action.y, button=action.button, clicks=action.clicks)

        elif isinstance(action, DoubleClickAction):
            self.mouse.double_click(action.x, action.y)

        elif isinstance(action, RightClickAction):
            self.mouse.right_click(action.x, action.y)

        elif isinstance(action, TypeTextAction):
            # Only focus editor canvas (Cmd+1) if frontmost app is explicitly a code editor (NEVER in Chrome/Excel/Browsers)
            active_app = self.typing.window_manager.get_active_application().lower()
            editor_only = {"visual studio code", "cursor", "vscodium"}
            browser_names = {"chrome", "safari", "arc", "brave", "edge", "firefox"}
            if (active_app == "code" or any(ed in active_app for ed in editor_only)) and not any(b in active_app for b in browser_names):
                self.typing.backend.press_key("1", ["command"])
                await asyncio.sleep(0.15)
            await self.typing.type_text(action.text, cancel_event=cancel_event)

        elif isinstance(action, PressKeyAction):
            self.typing.backend.press_key(action.key, action.modifiers)

        elif isinstance(action, ScrollAction):
            self.mouse.scroll(action.clicks, x=action.x, y=action.y)

        elif isinstance(action, WaitAction):
            await asyncio.sleep(action.duration_seconds)

        elif isinstance(action, ObserveScreenAction):
            # Screen perception integration point
            pass

        elif isinstance(action, FinishTaskAction):
            # Task completion handled at task loop level
            pass

        elif isinstance(action, RequestUserApprovalAction):
            pass

        elif isinstance(action, CreateFileAction):
            import os
            # 1. Physically create the file in workspace if it does not exist, or write initial_content
            workspace_dir = os.getcwd()
            clean_rel = os.path.normpath(action.filename.strip()).lstrip("/\\")
            full_path = os.path.abspath(os.path.join(workspace_dir, clean_rel))

            os.makedirs(os.path.dirname(full_path), exist_ok=True)
            if not os.path.exists(full_path) or action.initial_content:
                with open(full_path, "w", encoding="utf-8") as f:
                    f.write(action.initial_content or "")

            # 2. Activate editor window
            self.typing.window_manager.focus_editor()
            await asyncio.sleep(0.3)

            # 3. Open file in editor using Quick Open (Cmd+P) to focus editor tab
            self.typing.backend.press_key("p", ["command"])
            await asyncio.sleep(0.3)
            for ch in os.path.basename(clean_rel):
                self.typing.backend.type_character(ch)
            await asyncio.sleep(0.2)
            self.typing.backend.press_key("enter")
            await asyncio.sleep(0.5)

            # 4. Guarantee focus on main editor group (Cmd+1) so typing targets the file canvas
            self.typing.backend.press_key("1", ["command"])
            await asyncio.sleep(0.2)

        else:
            raise ValueError(f"No execution dispatcher available for action type: {type(action)}")
