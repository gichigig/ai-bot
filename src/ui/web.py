"""Minimal, lightweight web dashboard and API (Section 10)."""
import asyncio
from typing import Optional
from fastapi import FastAPI, BackgroundTasks
from fastapi.responses import HTMLResponse, JSONResponse
from pydantic import BaseModel

from src.ui.controller import AgentUIController


class TaskStartRequest(BaseModel):
    instruction: str


DASHBOARD_HTML = """<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>macOS AI Desktop Automation Agent</title>
    <style>
        body {
            font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Helvetica, Arial, sans-serif;
            background: #f7f7f8;
            color: #1a1a1a;
            margin: 0;
            padding: 24px;
            max-width: 900px;
            margin: 0 auto;
        }
        h1 { font-size: 1.4rem; margin-bottom: 4px; }
        .subtitle { font-size: 0.9rem; color: #666; margin-bottom: 20px; }
        .card {
            background: #ffffff;
            border: 1px solid #e1e4e8;
            border-radius: 6px;
            padding: 16px;
            margin-bottom: 16px;
        }
        label { display: block; font-weight: 600; font-size: 0.85rem; margin-bottom: 6px; }
        input[type="text"] {
            width: 100%;
            padding: 10px;
            box-sizing: border-box;
            border: 1px solid #ccc;
            border-radius: 4px;
            font-size: 0.95rem;
            margin-bottom: 12px;
        }
        .btn-group { display: flex; gap: 8px; }
        button {
            padding: 8px 16px;
            font-size: 0.9rem;
            font-weight: 500;
            border-radius: 4px;
            border: 1px solid #ccc;
            cursor: pointer;
            background: #f0f0f0;
        }
        button:hover { background: #e4e4e4; }
        .btn-primary { background: #0066cc; color: #fff; border-color: #0055aa; }
        .btn-primary:hover { background: #0055aa; }
        .btn-danger { background: #cc0000; color: #fff; border-color: #aa0000; }
        .btn-danger:hover { background: #aa0000; }
        .status-grid {
            display: grid;
            grid-template-columns: repeat(2, 1fr);
            gap: 12px;
            margin-top: 10px;
            font-size: 0.85rem;
        }
        .status-item { background: #f9f9f9; padding: 10px; border-radius: 4px; border: 1px solid #eee; }
        .status-item strong { display: block; color: #555; margin-bottom: 4px; }
        table { width: 100%; border-collapse: collapse; font-size: 0.85rem; margin-top: 8px; }
        th, td { text-align: left; padding: 8px; border-bottom: 1px solid #eee; }
        th { background: #fafafa; color: #555; }
        .error-box { background: #fff2f2; border: 1px solid #ffcccc; color: #cc0000; padding: 10px; border-radius: 4px; margin-top: 10px; font-size: 0.85rem; display: none; }
    </style>
</head>
<body>
    <h1>macOS AI Desktop Automation Agent</h1>
    <div class="subtitle">Local Ollama Qwen 2.5 3B &bull; Minimal Control Dashboard</div>

    <!-- Task Input & Controls -->
    <div class="card">
        <label for="taskInput">Task Instruction</label>
        <input type="text" id="taskInput" placeholder="e.g. In VS Code, type def hello(): and save file" />
        <div class="btn-group">
            <button class="btn-primary" onclick="startTask()">Start</button>
            <button onclick="pauseTask()">Pause</button>
            <button onclick="resumeTask()">Resume</button>
            <button class="btn-danger" onclick="stopTask()">Emergency Stop</button>
        </div>
        <div id="errorBox" class="error-box"></div>
    </div>

    <!-- Live Status -->
    <div class="card">
        <label>Current Status</label>
        <div class="status-grid">
            <div class="status-item">
                <strong>Agent State</strong>
                <span id="stateDisplay">IDLE</span>
            </div>
            <div class="status-item">
                <strong>Active Action (Step)</strong>
                <span id="actionDisplay">None (0)</span>
            </div>
            <div class="status-item">
                <strong>Model Status</strong>
                <span id="modelDisplay">Checking...</span>
            </div>
            <div class="status-item">
                <strong>Current Task ID</strong>
                <span id="taskIdDisplay">None</span>
            </div>
        </div>
    </div>

    <!-- Execution History -->
    <div class="card">
        <label>Recent Execution History</label>
        <table>
            <thead>
                <tr>
                    <th>Task ID</th>
                    <th>Instruction</th>
                    <th>Status</th>
                    <th>Summary</th>
                </tr>
            </thead>
            <tbody id="historyBody">
                <tr><td colspan="4" style="text-align:center; color:#888;">Loading history...</td></tr>
            </tbody>
        </table>
    </div>

    <script>
        async function fetchStatus() {
            try {
                const res = await fetch('/api/status');
                const data = await res.json();
                document.getElementById('stateDisplay').innerText = data.state;
                document.getElementById('actionDisplay').innerText = (data.current_action || 'None') + ' (Step ' + data.current_step + ')';
                document.getElementById('taskIdDisplay').innerText = data.task_id || 'None';

                if (data.errors && data.errors.length > 0) {
                    const errorBox = document.getElementById('errorBox');
                    errorBox.style.display = 'block';
                    errorBox.innerText = data.errors.join('\\n');
                } else {
                    document.getElementById('errorBox').style.display = 'none';
                }
            } catch (e) {}

            try {
                const mRes = await fetch('/api/model');
                const mData = await mRes.json();
                document.getElementById('modelDisplay').innerText = mData.online ? 'Online (' + mData.model + ')' : 'Offline';
            } catch (e) {}
        }

        async function fetchHistory() {
            try {
                const res = await fetch('/api/history');
                const list = await res.json();
                const tbody = document.getElementById('historyBody');
                if (list.length === 0) {
                    tbody.innerHTML = '<tr><td colspan="4" style="text-align:center; color:#888;">No tasks recorded yet</td></tr>';
                    return;
                }
                tbody.innerHTML = list.map(item => `
                    <tr>
                        <td><code>${item.task_id}</code></td>
                        <td>${item.instruction.substring(0, 40)}</td>
                        <td><strong>${item.status}</strong></td>
                        <td>${item.summary || '-'}</td>
                    </tr>
                `).join('');
            } catch (e) {}
        }

        async function startTask() {
            const val = document.getElementById('taskInput').value.trim();
            if (!val) return;
            await fetch('/api/task/start', {
                method: 'POST',
                headers: {'Content-Type': 'application/json'},
                body: JSON.stringify({instruction: val})
            });
            fetchStatus();
        }

        async function pauseTask() { await fetch('/api/task/pause', {method: 'POST'}); fetchStatus(); }
        async function resumeTask() { await fetch('/api/task/resume', {method: 'POST'}); fetchStatus(); }
        async function stopTask() { await fetch('/api/task/stop', {method: 'POST'}); fetchStatus(); }

        setInterval(fetchStatus, 1500);
        setInterval(fetchHistory, 4000);
        fetchStatus();
        fetchHistory();
    </script>
</body>
</html>
"""


def create_app(controller: Optional[AgentUIController] = None) -> FastAPI:
    """Build and configure the minimal FastAPI management application."""
    ctrl = controller or AgentUIController()
    app = FastAPI(title="macOS AI Desktop Automation Agent", docs_url=None, redoc_url=None)

    @app.get("/", response_class=HTMLResponse)
    async def dashboard():
        return HTMLResponse(content=DASHBOARD_HTML)

    @app.get("/api/status")
    async def get_status():
        return JSONResponse(content=ctrl.get_status())

    @app.get("/api/model")
    async def get_model_status():
        status = await ctrl.check_model_status()
        return JSONResponse(content=status)

    @app.get("/api/history")
    async def get_history():
        return JSONResponse(content=ctrl.get_history(limit=10))

    @app.post("/api/task/start")
    async def start_task(req: TaskStartRequest, background_tasks: BackgroundTasks):
        if ctrl.state == "RUNNING":
            return JSONResponse(status_code=400, content={"error": "Agent is already running a task"})

        background_tasks.add_task(ctrl.start_task, req.instruction)
        return JSONResponse(content={"status": "Task started", "instruction": req.instruction})

    @app.post("/api/task/pause")
    async def pause_task():
        ctrl.pause()
        return JSONResponse(content={"status": "Task paused"})

    @app.post("/api/task/resume")
    async def resume_task():
        ctrl.resume()
        return JSONResponse(content={"status": "Task resumed"})

    @app.post("/api/task/stop")
    async def stop_task():
        ctrl.stop()
        return JSONResponse(content={"status": "Emergency stop signal sent"})

    return app
