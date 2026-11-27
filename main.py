"""Entry point for macOS AI Desktop Automation Agent."""
import argparse
import asyncio
import sys

from src.core.config import AppConfig
from src.ui.controller import AgentUIController
from src.ui.cli import run_interactive_cli
from src.ui.web import create_app


def parse_args():
    parser = argparse.ArgumentParser(description="Local macOS AI Desktop Automation Agent")
    parser.add_argument("--serve", action="store_true", help="Launch minimal web dashboard server")
    parser.add_argument("--port", type=int, default=8000, help="Web dashboard port (default: 8000)")
    parser.add_argument("--task", type=str, default=None, help="Directly execute a task instruction and exit")
    parser.add_argument("--check", action="store_true", help="Inspect local environment and model status")
    return parser.parse_args()


def main():
    args = parse_args()
    config = AppConfig.load()
    controller = AgentUIController(config=config)

    if args.check:
        print("=" * 60)
        print("  macOS ENVIRONMENT & PERMISSION DIAGNOSTICS")
        print("=" * 60)
        info = asyncio.run(controller.check_model_status())
        print(f"Ollama Endpoint:     {info.get('endpoint')}")
        print(f"Target Model:        {info.get('model')}")
        print(f"Ollama Status:       {'ONLINE' if info.get('online') else 'OFFLINE / UNREACHABLE'}")
        if info.get("error"):
            print(f"  Error: {info.get('error')}")

        # Check Window Management & Automation permission
        from src.automation.window_manager import WindowManager
        wm = WindowManager()
        active_app = wm.get_active_application()
        print(f"Active Window Check: {active_app}")
        if "Unknown" in active_app or "not allowed" in active_app.lower():
            print("  [!] Automation Permission may be missing. Check: System Settings > Privacy & Security > Automation")
        else:
            print("  [✓] Automation / Apple Events working.")

        # Check Screen Capture
        import subprocess, os
        test_path = "/tmp/test_perm_capture.png"
        try:
            res = subprocess.run(["screencapture", "-x", test_path], capture_output=True, timeout=2.0)
            if res.returncode == 0 and os.path.exists(test_path):
                print("  [✓] Screen Recording permission working.")
                os.remove(test_path)
            else:
                print("  [!] Screen Recording permission missing. Check: System Settings > Privacy & Security > Screen Recording")
        except Exception:
            print("  [!] Could not execute screencapture.")

        print("=" * 60)
        print("Accessibility Check:")
        print("  Enable your terminal/VS Code in: System Settings > Privacy & Security > Accessibility")
        print("=" * 60)
        sys.exit(0 if info.get("online") else 1)

    if args.serve:
        import uvicorn
        print(f"Starting web dashboard on http://127.0.0.1:{args.port}...")
        app = create_app(controller)
        uvicorn.run(app, host="127.0.0.1", port=args.port, log_level="info")
        return

    if args.task:
        print(f"Executing task: {args.task}")
        summary = asyncio.run(controller.start_task(args.task))
        print(f"Task {summary.task_id} completed: status={summary.status}, steps={summary.step_count}")
        print(f"Summary: {summary.summary}")
        return

    # Default to interactive CLI
    run_interactive_cli(controller)


if __name__ == "__main__":
    main()
