# Development Rules for Qwen-Assisted Coding

These rules should remain active throughout the project.

---

### Rule 1 — No massive code generation
Implement one module at a time. Never generate 20 files in one response.

### Rule 2 — Verify before proceeding
Every completed module must have working tests.

### Rule 3 — Ollama is the only AI inference provider
All reasoning must use the locally installed Qwen model. No hidden cloud API fallback.

### Rule 4 — Strict action boundaries
Qwen proposes actions. Python validates and executes them. The model cannot execute arbitrary code.

### Rule 5 — Observe before acting
The agent must inspect the current screen before interacting with an unfamiliar interface.

### Rule 6 — Verify after acting
Every meaningful action must have an expected result and a verification step.

### Rule 7 — Protect existing code
Inspect existing files before modifying them. Never replace working implementations without justification.

### Rule 8 — Resource efficiency
Avoid unnecessary screenshots, excessive model calls, memory duplication and background polling.

### Rule 9 — Human approval
Require approval for sensitive or irreversible actions.

### Rule 10 — Document everything
Update `README.md` and `PROJECT_STATUS.md` as development progresses.
