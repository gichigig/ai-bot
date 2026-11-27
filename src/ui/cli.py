"""Interactive command line interface for desktop automation agent."""
import asyncio
import sys
from typing import Optional

from src.ui.controller import AgentUIController, UIState


def cli_approval_callback(action_type: str, reason: str) -> bool:
    """Prompt user interactively in the terminal for authorization (Rule 9)."""
    print("\n" + "=" * 60)
    print("  [!] HUMAN APPROVAL REQUIRED (Rule 9)")
    print(f"  Proposed Action: {action_type}")
    print(f"  Reason: {reason}")
    print("=" * 60)
    try:
        ans = input("  Authorize and proceed? [y/N]: ").strip().lower()
        approved = ans in ("y", "yes")
        print(f"  Decision: {'APPROVED' if approved else 'REJECTED'}\n", flush=True)
        return approved
    except (EOFError, KeyboardInterrupt):
        print("  Decision: REJECTED (Aborted)\n", flush=True)
        return False


def run_interactive_cli(controller: Optional[AgentUIController] = None) -> None:
    """Run an interactive CLI session."""
    ctrl = controller or AgentUIController(approval_callback=cli_approval_callback)
    if ctrl.approval_callback is None:
        ctrl.approval_callback = cli_approval_callback
        ctrl.task_runner.executor.approval_callback = cli_approval_callback

    print("=" * 65)
    print("  LOCAL macOS AI DESKTOP AUTOMATION AGENT")
    print(f"  Model Runtime: Ollama ({ctrl.config.ollama_model}) @ {ctrl.config.ollama_base_url}")
    print("=" * 65)

    # Check model health
    model_info = asyncio.run(ctrl.check_model_status())
    if model_info.get("online"):
        print("  [Model Status]: ONLINE and ready.")
    else:
        print(f"  [Model Status]: WARNING - Ollama offline or unreachable at {ctrl.config.ollama_base_url}")

    print("\nPress Ctrl+C at any time during execution for an Emergency Stop.\n")

    while True:
        try:
            instruction = input("Enter task instruction (or 'quit' to exit): ").strip()
            if not instruction or instruction.lower() in ("quit", "exit", "q"):
                print("Exiting agent.")
                break

            print(f"\n[STARTING TASK]: {instruction}")
            print("  --> Click inside your Code Editor window/tab now so keystrokes type into your editor!")
            print("  [*] Local Qwen 2.5 3B is reasoning... (approx. 5-15s per step on Apple Silicon)")
            print("  [*] Streaming live step updates below:\n", flush=True)

            # Attempt automatic activation of editor window
            try:
                from src.automation.window_manager import WindowManager
                WindowManager().focus_editor()
            except Exception:
                pass

            def _print_status(msg: str):
                print(f"  {msg}", flush=True)

            async def _execute():
                try:
                    summary = await ctrl.start_task(instruction, on_status_callback=_print_status)
                    print(f"\n[TASK COMPLETED]: status={summary.status}, steps={summary.step_count}, duration={summary.duration_seconds:.2f}s")
                    print(f"[SUMMARY]: {summary.summary}\n")
                except asyncio.CancelledError:
                    print("\n[EMERGENCY STOP]: Task was cancelled.")

            asyncio.run(_execute())

        except KeyboardInterrupt:
            print("\n[EMERGENCY STOP]: KeyboardInterrupt detected. Triggering immediate halt...")
            ctrl.stop()
            print("[STOPPED]: Execution terminated safely.\n")
