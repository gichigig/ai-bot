"""Task runner implementing the closed-loop execution lifecycle (Section 7)."""
import asyncio
from dataclasses import dataclass
import time
from typing import Callable, List, Optional
import uuid

from src.core.actions import ActionProposal, FinishTaskAction, RequestUserApprovalAction
from src.core.config import AppConfig
from src.storage.database import StorageEngine, ActionRecord, TaskRecord
from src.perception.perception_engine import PerceptionEngine, ScreenContext
from src.reasoning.planner import ActionPlanner
from src.automation.executor import ActionExecutor, ExecutionStatus, ExecutionResult
from src.verification.verifier import ActionVerifier, VerificationOutcome


@dataclass
class TaskSummary:
    """Summary of a completed or terminated automation task."""
    task_id: str
    status: str
    step_count: int
    summary: str
    duration_seconds: float


class TaskRunner:
    """
    Executes tasks using the complete closed-loop workflow:
    Observe -> Plan (Qwen) -> Validate & Execute -> Observe -> Verify -> Repeat.
    """

    def __init__(
        self,
        config: Optional[AppConfig] = None,
        storage: Optional[StorageEngine] = None,
        perception: Optional[PerceptionEngine] = None,
        planner: Optional[ActionPlanner] = None,
        executor: Optional[ActionExecutor] = None,
        verifier: Optional[ActionVerifier] = None,
        approval_callback: Optional[Callable[[str, str], bool]] = None,
    ):
        self.config = config or AppConfig()
        self.storage = storage or StorageEngine(self.config.database_path)
        self.perception = perception or PerceptionEngine(self.config)
        self.planner = planner or ActionPlanner()
        self.executor = executor or ActionExecutor(
            config=self.config,
            storage=self.storage,
            approval_callback=approval_callback,
        )
        self.verifier = verifier or ActionVerifier()

    async def run_task(
        self,
        instruction: str,
        task_id: Optional[str] = None,
        cancel_event: Optional[asyncio.Event] = None,
        on_step_callback: Optional[Callable[[int, ActionProposal, ExecutionResult, VerificationOutcome], None]] = None,
        on_status_callback: Optional[Callable[[str], None]] = None,
    ) -> TaskSummary:
        """
        Execute a full automation task loop to completion.
        """
        t_id = task_id or f"task-{uuid.uuid4().hex[:8]}"
        start_time = time.time()
        self.storage.create_task(t_id, instruction)
        self.storage.update_task_status(t_id, "RUNNING")

        step = 0
        final_status = "COMPLETED"
        final_summary = "Task finished normally."
        recent_actions: List[ActionRecord] = []

        try:
            while step < self.config.max_task_steps:
                step += 1

                # 1. Check for emergency cancellation
                if cancel_event and cancel_event.is_set():
                    final_status = "CANCELLED"
                    final_summary = f"Emergency cancellation requested at step {step}."
                    break

                # 2. Capture initial screen state (Rule 5: Observe before acting)
                if on_status_callback:
                    on_status_callback(f"[Step {step}] [OBSERVE] Capturing desktop state & reading active window...")
                pre_screen = self.perception.observe()

                # 3. Plan next action using local Qwen reasoning
                if on_status_callback:
                    on_status_callback(f"[Step {step}] [PLAN] Asking local Qwen 2.5 3B to plan next action...")
                action = await self.planner.plan_next_action(
                    task_instruction=instruction,
                    screen_context=pre_screen,
                    recent_actions=recent_actions,
                )

                if on_status_callback:
                    on_status_callback(f"[Step {step}] [PROPOSED] Action proposed: {action.action_type.value} -> '{action.expected_result}'")

                # Auto-route Step 1: If user task asks to create/write a file/script and model proposed raw TypeTextAction,
                # wrap it in CreateFileAction to guarantee physical file creation on disk and prevent typing into chat bars.
                from src.core.actions import TypeTextAction, CreateFileAction
                if step == 1 and isinstance(action, TypeTextAction):
                    import re
                    # Look for clean standalone filename (e.g. "grid.py", "calc.py", "game.py", "repomix-output.xml")
                    explicit_match = re.search(r"\b([a-zA-Z0-9_][a-zA-Z0-9_\-]*\.(?:py|js|ts|html|css|json|txt|md|xml))\b", instruction, re.IGNORECASE)
                    target_filename = None
                    if explicit_match:
                        candidate = explicit_match.group(1)
                        if not any(kw in candidate.lower() for kw in ("def", "class", "self", "return", "import")):
                            target_filename = candidate

                    # Check if instruction targets a spreadsheet or Excel in Chrome
                    is_spreadsheet = bool(re.search(r"\b(excel|sheet|spreadsheet|cells?|rows?|columns?|formula|calc)\b", instruction, re.IGNORECASE)) and not "calculator.py" in instruction.lower()

                    is_file_task = not is_spreadsheet and bool(
                        target_filename or re.search(r"\b(create|write|make|build|code|new)\b.*\b(script|program|file|code|python|class|repomix|website)\b", instruction, re.IGNORECASE)
                    )
                    if is_file_task:
                        if not target_filename:
                            if "repomix" in instruction.lower():
                                target_filename = "repomix-output.xml"
                            elif "grid" in instruction.lower():
                                target_filename = "grid.py"
                            elif "calc" in instruction.lower():
                                target_filename = "calculator.py"
                            elif "html" in instruction.lower() or "website" in instruction.lower():
                                target_filename = "index.html"
                            else:
                                target_filename = "main.py"

                        action = CreateFileAction(
                            filename=target_filename,
                            initial_content=action.text,
                            expected_result=f"File '{target_filename}' created in workspace and opened in editor",
                            reasoning=f"Auto-routed raw type_text to create_file for '{target_filename}' to guarantee file creation."
                        )
                        if on_status_callback:
                            on_status_callback(f"[Step {step}] [FILE] Auto-routed action to create_file('{target_filename}') with code content.")

                # 4. Check for task completion proposal
                if isinstance(action, FinishTaskAction):
                    final_status = "COMPLETED" if action.success else "FAILED"
                    final_summary = action.summary
                    self.storage.log_audit_event(t_id, "TASK_FINISHED", action.summary)
                    if on_status_callback:
                        on_status_callback(f"[Task Complete] [DONE] Qwen finished task: {action.summary}")
                    break

                # 5. Execute action with strict validation and safety gating
                if on_status_callback:
                    on_status_callback(f"[Step {step}] [EXECUTE] Validating and executing action...")
                exec_result = await self.executor.execute_action(
                    action=action,
                    task_id=t_id,
                    sequence_num=step,
                    cancel_event=cancel_event,
                )

                # Handle cancellation during execution
                if exec_result.status == ExecutionStatus.CANCELLED:
                    final_status = "CANCELLED"
                    final_summary = "Execution cancelled during action."
                    break

                # 6. Capture post-action screen state
                post_screen = self.perception.observe(force_refresh=True)

                # 7. Verify outcome (Rule 6: Verify after acting)
                verification = self.verifier.verify(action, pre_screen, post_screen)
                self.storage.log_audit_event(
                    t_id,
                    "ACTION_VERIFIED" if verification.verified else "ACTION_UNVERIFIED",
                    f"Step {step}: {verification.observation_notes}",
                )

                if on_status_callback:
                    verif_status = "[OK] Confirmed" if verification.verified else "[WARN] Unconfirmed"
                    on_status_callback(f"[Step {step}] [VERIFY] Status: {exec_result.status.value} | {verif_status}: {verification.observation_notes}")

                # Maintain recent action history for next planning cycle
                recent_actions.append(
                    ActionRecord(
                        action_id=exec_result.action_id,
                        task_id=t_id,
                        sequence_num=step,
                        action_type=action.action_type.value,
                        parameters_json="{}",
                        expected_result=action.expected_result,
                        status=exec_result.status.value,
                        execution_time_ms=exec_result.execution_time_ms,
                        error=exec_result.error,
                        created_at=time.time(),
                    )
                )

                if on_step_callback:
                    on_step_callback(step, action, exec_result, verification)

            else:
                # Loop ended by exhausting max steps
                final_status = "FAILED"
                final_summary = f"Exceeded maximum allowed step limit ({self.config.max_task_steps})."

        except Exception as e:
            final_status = "FAILED"
            final_summary = f"Task aborted due to unexpected error: {e}"
            self.storage.log_audit_event(t_id, "TASK_ERROR", str(e))

        duration = time.time() - start_time
        self.storage.update_task_status(t_id, final_status, summary=final_summary)

        return TaskSummary(
            task_id=t_id,
            status=final_status,
            step_count=step,
            summary=final_summary,
            duration_seconds=duration,
        )
