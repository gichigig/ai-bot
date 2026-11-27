"""Desktop automation module exports."""
from src.automation.typing_config import TypingConfig
from src.automation.window_manager import WindowManager, WindowFocusError
from src.automation.typing_controller import (
    TypingController,
    KeyboardBackend,
    MockKeyboardBackend,
    TypingCancelledError,
)
from src.automation.correction_simulator import CorrectionSimulator
from src.automation.editor_interaction import (
    VSCodeIntelliSenseHelper,
    EditorState,
    SuggestionItem,
)
from src.automation.mouse_controller import (
    MouseController,
    MouseBackend,
    MockMouseBackend,
    CoordinateOutOfBoundsError,
)
from src.automation.executor import (
    ActionExecutor,
    ExecutionStatus,
    ExecutionResult,
)

__all__ = [
    "TypingConfig",
    "WindowManager",
    "WindowFocusError",
    "TypingController",
    "KeyboardBackend",
    "MockKeyboardBackend",
    "TypingCancelledError",
    "CorrectionSimulator",
    "VSCodeIntelliSenseHelper",
    "EditorState",
    "SuggestionItem",
    "MouseController",
    "MouseBackend",
    "MockMouseBackend",
    "CoordinateOutOfBoundsError",
    "ActionExecutor",
    "ExecutionStatus",
    "ExecutionResult",
]
