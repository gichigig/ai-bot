"""Configuration settings for the desktop automation agent."""
import json
import os
from typing import Optional
from pydantic import BaseModel, Field


class AppConfig(BaseModel):
    """Global configuration settings."""

    # AI Model & Ollama Runtime
    ollama_base_url: str = Field(default="http://localhost:11434", description="Ollama API base URL")
    ollama_model: str = Field(default="qwen2.5-coder:3b", description="Model identifier for inference")
    temperature: float = Field(default=0.2, ge=0.0, le=1.0, description="Sampling temperature")
    model_timeout_seconds: float = Field(default=60.0, gt=0.0, description="Ollama inference timeout")

    # Screen & Desktop bounds
    screen_width: int = Field(default=1920, gt=0, description="Assumed or detected screen width")
    screen_height: int = Field(default=1080, gt=0, description="Assumed or detected screen height")
    screenshot_max_dimension: int = Field(default=1280, gt=0, description="Downscaled max width/height for inference")

    # Typing & Interaction settings
    gradual_typing: bool = Field(default=True, description="Enable character-by-character typing")
    typing_interval_ms: int = Field(default=85, ge=1, le=500, description="Delay between individual keystrokes")
    word_pause_ms: int = Field(default=350, ge=1, le=1000, description="Pause after space/word separator")
    line_pause_ms: int = Field(default=800, ge=1, le=2000, description="Pause after newline")
    punctuation_pause_ms: int = Field(default=150, ge=1, le=1000, description="Pause after punctuation marks")
    correction_simulation: bool = Field(default=False, description="Enable controlled correction test simulation")
    intellisense_enabled: bool = Field(default=True, description="Enable VS Code IntelliSense observation")

    # Safety limits
    max_action_text_length: int = Field(default=5000, gt=0, description="Max character length for a single type_text action")
    max_scroll_clicks: int = Field(default=50, gt=0, description="Max scroll amount per action")
    max_task_steps: int = Field(default=50, gt=0, description="Max steps per task before forced termination")

    # Storage
    database_path: str = Field(default="agent_history.db", description="SQLite database file path")

    @classmethod
    def load(cls, path: str = "settings.json") -> "AppConfig":
        """Load configuration from settings.json if present, falling back to defaults."""
        if os.path.exists(path):
            try:
                with open(path, "r", encoding="utf-8") as f:
                    data = json.load(f)
                return cls.model_validate(data)
            except Exception:
                pass
        return cls()
