"""Mouse controller with coordinate bounds safety and backend abstraction."""
from abc import ABC, abstractmethod
from typing import List, Optional, Tuple

from src.core.config import AppConfig


class CoordinateOutOfBoundsError(Exception):
    """Raised when mouse coordinates fall outside configured screen boundaries."""
    pass


class MouseBackend(ABC):
    """Abstract interface for low-level mouse manipulation."""

    @abstractmethod
    def move_to(self, x: int, y: int) -> None:
        """Move cursor to target coordinates."""
        pass

    @abstractmethod
    def click(self, x: int, y: int, button: str = "left", clicks: int = 1) -> None:
        """Click mouse button at specified coordinates."""
        pass

    @abstractmethod
    def double_click(self, x: int, y: int) -> None:
        """Double-click mouse button at specified coordinates."""
        pass

    @abstractmethod
    def right_click(self, x: int, y: int) -> None:
        """Right-click mouse button at specified coordinates."""
        pass

    @abstractmethod
    def scroll(self, clicks: int, x: Optional[int] = None, y: Optional[int] = None) -> None:
        """Scroll mouse wheel vertically."""
        pass

    @abstractmethod
    def get_position(self) -> Tuple[int, int]:
        """Return current cursor (x, y) coordinates."""
        pass


class MockMouseBackend(MouseBackend):
    """In-memory mock mouse backend for fast unit testing."""

    def __init__(self, initial_x: int = 0, initial_y: int = 0):
        self.current_x = initial_x
        self.current_y = initial_y
        self.click_history: List[Tuple[int, int, str, int]] = []
        self.scroll_history: List[Tuple[int, Optional[int], Optional[int]]] = []
        self.move_history: List[Tuple[int, int]] = []

    def move_to(self, x: int, y: int) -> None:
        self.current_x = x
        self.current_y = y
        self.move_history.append((x, y))

    def click(self, x: int, y: int, button: str = "left", clicks: int = 1) -> None:
        self.move_to(x, y)
        self.click_history.append((x, y, button, clicks))

    def double_click(self, x: int, y: int) -> None:
        self.click(x, y, button="left", clicks=2)

    def right_click(self, x: int, y: int) -> None:
        self.click(x, y, button="right", clicks=1)

    def scroll(self, clicks: int, x: Optional[int] = None, y: Optional[int] = None) -> None:
        if x is not None and y is not None:
            self.move_to(x, y)
        self.scroll_history.append((clicks, x, y))

    def get_position(self) -> Tuple[int, int]:
        return (self.current_x, self.current_y)

    def clear(self) -> None:
        self.click_history.clear()
        self.scroll_history.clear()
        self.move_history.clear()


class PyAutoGUIMouseBackend(MouseBackend):
    """Hardware mouse backend using PyAutoGUI."""

    def __init__(self):
        import pyautogui
        self._pag = pyautogui
        self._pag.FAILSAFE = True

    def move_to(self, x: int, y: int) -> None:
        self._pag.moveTo(x, y, duration=0.15)

    def click(self, x: int, y: int, button: str = "left", clicks: int = 1) -> None:
        self._pag.click(x=x, y=y, button=button, clicks=clicks)

    def double_click(self, x: int, y: int) -> None:
        self._pag.doubleClick(x=x, y=y)

    def right_click(self, x: int, y: int) -> None:
        self._pag.rightClick(x=x, y=y)

    def scroll(self, clicks: int, x: Optional[int] = None, y: Optional[int] = None) -> None:
        self._pag.scroll(clicks, x=x, y=y)

    def get_position(self) -> Tuple[int, int]:
        pos = self._pag.position()
        return (int(pos.x), int(pos.y))


def get_default_mouse_backend() -> MouseBackend:
    """Return PyAutoGUIMouseBackend if available, otherwise MockMouseBackend."""
    try:
        import pyautogui
        return PyAutoGUIMouseBackend()
    except Exception:
        return MockMouseBackend()


class MouseController:
    """Controls mouse movement, clicking, and scrolling with boundary checks."""

    def __init__(
        self,
        config: Optional[AppConfig] = None,
        backend: Optional[MouseBackend] = None,
    ):
        self.config = config or AppConfig()
        self.backend = backend or get_default_mouse_backend()

    def _verify_coordinates(self, x: int, y: int) -> None:
        """Verify target coordinates are within screen boundaries."""
        if x < 0 or x > self.config.screen_width:
            raise CoordinateOutOfBoundsError(
                f"X coordinate {x} exceeds screen boundary [0, {self.config.screen_width}]"
            )
        if y < 0 or y > self.config.screen_height:
            raise CoordinateOutOfBoundsError(
                f"Y coordinate {y} exceeds screen boundary [0, {self.config.screen_height}]"
            )

    def move_to(self, x: int, y: int) -> None:
        """Move mouse cursor to verified coordinates."""
        self._verify_coordinates(x, y)
        self.backend.move_to(x, y)

    def click(self, x: int, y: int, button: str = "left", clicks: int = 1) -> None:
        """Click at verified target coordinates."""
        self._verify_coordinates(x, y)
        self.backend.click(x, y, button=button, clicks=clicks)

    def double_click(self, x: int, y: int) -> None:
        """Double-click at verified target coordinates."""
        self._verify_coordinates(x, y)
        self.backend.double_click(x, y)

    def right_click(self, x: int, y: int) -> None:
        """Right-click at verified target coordinates."""
        self._verify_coordinates(x, y)
        self.backend.right_click(x, y)

    def scroll(self, clicks: int, x: Optional[int] = None, y: Optional[int] = None) -> None:
        """Scroll mouse wheel with optional position anchor."""
        if x is not None and y is not None:
            self._verify_coordinates(x, y)
        self.backend.scroll(clicks, x=x, y=y)

    def get_position(self) -> Tuple[int, int]:
        """Get current mouse position."""
        return self.backend.get_position()
