"""Configuration models for gradual typing and editor interaction."""
import json
import os
from typing import Optional
from pydantic import BaseModel, Field


class TypingConfig(BaseModel):
    """Configuration for character-by-character typing and editor interaction."""
    gradual_typing: bool = Field(default=True, description="Enable character-by-character typing")
    typing_interval_ms: int = Field(default=280, ge=1, le=1000, description="Base interval between keystrokes in ms")
    word_pause_ms: int = Field(default=950, ge=1, le=2000, description="Pause after space/word break in ms")
    line_pause_ms: int = Field(default=2400, ge=1, le=5000, description="Pause after newline in ms")
    punctuation_pause_ms: int = Field(default=600, ge=1, le=2000, description="Pause after punctuation in ms")
    human_jitter: bool = Field(default=False, description="Add subtle human-like micro-variations to typing pauses")

    # Controlled correction simulation
    correction_simulation: bool = Field(default=False, description="Enable simulated corrections in test workflows")
    correction_error_probability: float = Field(default=0.05, ge=0.0, le=1.0, description="Chance of simulated typo")

    # Periodic code inspection review (every 15 lines)
    review_interval_lines: int = Field(default=15, ge=1, le=100, description="Review code after this many lines")
    review_enabled: bool = Field(default=True, description="Enable periodic code review inspection")

    # VS Code & Browser integration
    intellisense_enabled: bool = Field(default=True, description="Enable IntelliSense interaction")
    target_app_name: Optional[str] = Field(default="auto", description="Expected active application name, or 'auto' for dynamic window focus")
    require_window_focus: bool = Field(default=True, description="Enforce active window verification before typing")

    @classmethod
    def load(cls, path: str = "settings.json") -> "TypingConfig":
        """Load typing configuration from settings.json if present."""
        search_paths = [
            path,
            os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "settings.json"),
            "/Users/macbook/Ai Bot/settings.json",
        ]
        for p in search_paths:
            if os.path.exists(p):
                try:
                    with open(p, "r", encoding="utf-8") as f:
                        data = json.load(f)
                    return cls.model_validate(data)
                except Exception:
                    pass
        return cls()
