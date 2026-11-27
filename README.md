# Local macOS AI Desktop Automation Agent

A lightweight, reliable, locally running AI desktop automation agent for macOS powered by local Ollama and Qwen 2.5 3B.

---

## Key Features

- **100% Local Inference**: All reasoning runs strictly through local Ollama (`qwen2.5:3b` / `qwen2.5-coder:3b`). Remote AI APIs and cloud fallbacks are strictly prohibited (Rule 3).
- **Strict Action Boundaries**: Qwen proposes structured actions in JSON; a separate Python validation engine enforces screen bounds, parameter limits, and rejects arbitrary code execution (Rule 4).
- **Gradual Human-Like Typing**: Character-by-character typing with configurable semantics-aware pauses (spaces, punctuation, newlines) and immediate cancellation support.
- **VS Code Editor Awareness**: Native IntelliSense suggestion navigation and safe completion acceptance without blind tab pressing.
- **Resource-Efficient Perception**: Aspect-ratio preserving downscaling and screenshot caching to stay lightweight on 8GB MacBook memory (Rule 8).
- **Closed-Loop Verification**: Compares pre- and post-action screen states to objectively confirm task outcomes rather than assuming success (Rule 6).
- **SQLite Audit Trail**: Logs task and action history while scrubbing sensitive tokens, passwords, and keys from persistent storage.
- **Emergency Stop & Safety Gating**: Instant global stop and mandatory human approval for sensitive or potentially destructive operations (Rule 9).
- **Minimal User Interface**: Both an interactive terminal CLI and a clean, lightweight web dashboard (zero animations, no CSS bloat).

---

## Architecture Overview

```
.
├── src/
│   ├── core/              # Configuration, Action Schemas, Safety Validator, and Task Runner
│   ├── automation/        # Mouse & Keyboard controllers, Window focus manager, VS Code helper
│   ├── perception/        # Screen capture downscaling, OCR engine, and UI element detector
│   ├── reasoning/         # Local Ollama client, structured prompt builder, and action planner
│   ├── verification/      # Pre/post-action state comparison and verification engine
│   ├── storage/           # SQLite database engine with sensitive data scrubbing
│   └── ui/                # Minimal CLI runner and FastAPI web dashboard
└── tests/                 # 67 unit tests covering all system modules
```

---

## Quick Start Guide

### 1. Requirements & macOS Permissions
- **Hardware/OS**: macOS on Apple Silicon (or Intel)
- **Python**: Python 3.12+ (Python 3.14 used in development)
- **AI Runtime**: [Ollama](https://ollama.com) installed and running locally with `qwen2.5-coder:3b` or `qwen2.5:3b`

#### Required macOS Permissions
Because this agent observes the screen and controls real desktop applications, macOS requires explicit security authorizations under **System Settings > Privacy & Security**:

1. **Accessibility**:
   - *Why*: Allows sending simulated keyboard keystrokes, shortcuts, and mouse clicks.
   - *Grant to*: The terminal application you run the agent from (e.g. **Visual Studio Code**, **Terminal**, or **iTerm2**).
   - *Path*: *System Settings → Privacy & Security → Accessibility* → Enable your terminal/editor.

2. **Screen Recording**:
   - *Why*: Allows capturing screenshots of active windows and interface elements for OCR and AI perception.
   - *Grant to*: **Visual Studio Code**, **Terminal**, or **iTerm2**.
   - *Path*: *System Settings → Privacy & Security → Screen Recording* → Enable your terminal/editor.

3. **Automation (Apple Events)**:
   - *Why*: Allows querying `System Events` via AppleScript to detect active frontmost application names and verify window focus.
   - *Grant to*: When prompted, click **OK** to allow **Visual Studio Code** / **Terminal** to control **System Events**.
   - *Path*: *System Settings → Privacy & Security → Automation* → Verify `System Events` is toggled on under your terminal/editor.

### 2. Environment Setup
```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

### 3. Check System & Ollama Status
```bash
.venv/bin/python main.py --check
```

### 4. Run Interactive CLI
```bash
.venv/bin/python main.py
```

### 5. Run Single Task Directly
```bash
.venv/bin/python main.py --task "In VS Code, create a function def add(a, b): return a + b and save"
```

### 6. Launch Minimal Web Dashboard
```bash
.venv/bin/python main.py --serve --port 8000
```
Open [http://127.0.0.1:8000](http://127.0.0.1:8000) in your browser.

### 7. Run Test Suite
```bash
.venv/bin/pytest -v
```

---

## Active Development Rules

See [DEVELOPMENT_RULES.md](DEVELOPMENT_RULES.md) and [AGENTS.md](AGENTS.md) for the active project development rules and [PROJECT_STATUS.md](PROJECT_STATUS.md) for implementation history.
# ai-bot
