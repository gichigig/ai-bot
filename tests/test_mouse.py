"""Unit tests for mouse controller and coordinate validation."""
import pytest
from src.core.config import AppConfig
from src.automation.mouse_controller import (
    MouseController,
    MockMouseBackend,
    CoordinateOutOfBoundsError,
)


@pytest.fixture
def mouse():
    config = AppConfig(screen_width=1920, screen_height=1080)
    backend = MockMouseBackend(initial_x=100, initial_y=100)
    return MouseController(config=config, backend=backend)


def test_mouse_move_and_position(mouse):
    mouse.move_to(500, 400)
    assert mouse.get_position() == (500, 400)
    assert mouse.backend.move_history == [(500, 400)]


def test_mouse_click(mouse):
    mouse.click(350, 250, button="left", clicks=1)
    assert mouse.get_position() == (350, 250)
    assert mouse.backend.click_history == [(350, 250, "left", 1)]


def test_mouse_double_click(mouse):
    mouse.double_click(200, 300)
    assert mouse.get_position() == (200, 300)
    assert mouse.backend.click_history == [(200, 300, "left", 2)]


def test_mouse_right_click(mouse):
    mouse.right_click(800, 600)
    assert mouse.get_position() == (800, 600)
    assert mouse.backend.click_history == [(800, 600, "right", 1)]


def test_mouse_scroll(mouse):
    mouse.scroll(clicks=5, x=400, y=300)
    assert mouse.get_position() == (400, 300)
    assert mouse.backend.scroll_history == [(5, 400, 300)]


def test_out_of_bounds_x_raises(mouse):
    with pytest.raises(CoordinateOutOfBoundsError, match="X coordinate 2000 exceeds screen boundary"):
        mouse.move_to(2000, 500)


def test_out_of_bounds_y_raises(mouse):
    with pytest.raises(CoordinateOutOfBoundsError, match="Y coordinate -10 exceeds screen boundary"):
        mouse.click(100, -10)
