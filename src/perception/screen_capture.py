"""Screen capture engine with downscaling and resource-efficient throttling."""
from abc import ABC, abstractmethod
from dataclasses import dataclass
import io
import os
import subprocess
import time
from typing import Optional, Tuple
from PIL import Image

from src.core.config import AppConfig


@dataclass
class CapturedScreen:
    """Represents a captured desktop frame with resolution scaling metadata."""
    image_bytes: bytes
    width: int
    height: int
    original_width: int
    original_height: int
    scale_factor: float
    timestamp: float

    def to_pil_image(self) -> Image.Image:
        """Convert raw bytes to a PIL Image object."""
        return Image.open(io.BytesIO(self.image_bytes))

    def scale_to_original(self, x: int, y: int) -> Tuple[int, int]:
        """Convert coordinates from scaled image space back to original screen space."""
        if self.scale_factor <= 0 or self.scale_factor == 1.0:
            return (x, y)
        orig_x = int(round(x / self.scale_factor))
        orig_y = int(round(y / self.scale_factor))
        return (min(orig_x, self.original_width), min(orig_y, self.original_height))


class CaptureBackend(ABC):
    """Abstract interface for desktop screenshot capture."""

    @abstractmethod
    def capture_screen(self, max_dimension: Optional[int] = None) -> CapturedScreen:
        """Capture full screen, downscaling if max_dimension is provided."""
        pass


class MacOSCaptureBackend(CaptureBackend):
    """Native macOS screen capture using screencapture CLI."""

    def __init__(self, temp_path: str = "/tmp/agent_screenshot.png"):
        self.temp_path = temp_path

    def capture_screen(self, max_dimension: Optional[int] = None) -> CapturedScreen:
        now = time.time()
        # Native macOS screencapture (-x = silent, -C = capture cursor)
        cmd = ["screencapture", "-x", self.temp_path]
        try:
            subprocess.run(cmd, check=True, timeout=3.0)
            with Image.open(self.temp_path) as img:
                orig_w, orig_h = img.size
                scale = 1.0

                if max_dimension and (orig_w > max_dimension or orig_h > max_dimension):
                    scale = min(max_dimension / orig_w, max_dimension / orig_h)
                    new_w = int(orig_w * scale)
                    new_h = int(orig_h * scale)
                    img = img.resize((new_w, new_h), Image.Resampling.LANCZOS)

                buffer = io.BytesIO()
                img.save(buffer, format="PNG", optimize=True)
                raw_bytes = buffer.getvalue()
                curr_w, curr_h = img.size

            if os.path.exists(self.temp_path):
                os.remove(self.temp_path)

            return CapturedScreen(
                image_bytes=raw_bytes,
                width=curr_w,
                height=curr_h,
                original_width=orig_w,
                original_height=orig_h,
                scale_factor=scale,
                timestamp=now,
            )
        except Exception as e:
            # Fallback to generating a blank frame if permissions denied
            return MockCaptureBackend().capture_screen(max_dimension)


class MockCaptureBackend(CaptureBackend):
    """In-memory mock screen capture backend for fast, deterministic unit testing."""

    def __init__(self, width: int = 1920, height: int = 1080):
        self.width = width
        self.height = height
        self.capture_count = 0

    def capture_screen(self, max_dimension: Optional[int] = None) -> CapturedScreen:
        self.capture_count += 1
        now = time.time()
        orig_w, orig_h = self.width, self.height
        scale = 1.0

        img = Image.new("RGB", (orig_w, orig_h), color=(240, 240, 240))
        if max_dimension and (orig_w > max_dimension or orig_h > max_dimension):
            scale = min(max_dimension / orig_w, max_dimension / orig_h)
            new_w = int(orig_w * scale)
            new_h = int(orig_h * scale)
            img = img.resize((new_w, new_h), Image.Resampling.BILINEAR)

        buffer = io.BytesIO()
        img.save(buffer, format="PNG")
        curr_w, curr_h = img.size

        return CapturedScreen(
            image_bytes=buffer.getvalue(),
            width=curr_w,
            height=curr_h,
            original_width=orig_w,
            original_height=orig_h,
            scale_factor=scale,
            timestamp=now,
        )


def get_default_capture_backend(width: int = 1920, height: int = 1080) -> CaptureBackend:
    """Return MacOSCaptureBackend on macOS, otherwise MockCaptureBackend."""
    import platform
    if platform.system() == "Darwin":
        return MacOSCaptureBackend()
    return MockCaptureBackend(width, height)


class ScreenCaptureEngine:
    """Manages screenshot acquisition with caching and throttling (Rule 8)."""

    def __init__(
        self,
        config: Optional[AppConfig] = None,
        backend: Optional[CaptureBackend] = None,
        throttle_interval_seconds: float = 0.2,
    ):
        self.config = config or AppConfig()
        self.backend = backend or get_default_capture_backend(self.config.screen_width, self.config.screen_height)
        self.throttle_interval = throttle_interval_seconds
        self._cached_screen: Optional[CapturedScreen] = None

    def capture(self, force_refresh: bool = False) -> CapturedScreen:
        """Capture screen or return cached frame if within throttle window."""
        now = time.time()
        if (
            not force_refresh
            and self._cached_screen is not None
            and (now - self._cached_screen.timestamp) < self.throttle_interval
        ):
            return self._cached_screen

        screen = self.backend.capture_screen(max_dimension=self.config.screenshot_max_dimension)
        self._cached_screen = screen
        return screen
