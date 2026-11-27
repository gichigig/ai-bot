"""Action schemas and parsing for AI-proposed actions."""
from enum import Enum
import json
import re
from typing import Annotated, Any, List, Literal, Optional, Union
from pydantic import BaseModel, Field, Discriminator, Tag


class ActionType(str, Enum):
    """Supported atomic action types."""
    OBSERVE_SCREEN = "observe_screen"
    CLICK = "click"
    DOUBLE_CLICK = "double_click"
    RIGHT_CLICK = "right_click"
    TYPE_TEXT = "type_text"
    PRESS_KEY = "press_key"
    SCROLL = "scroll"
    WAIT = "wait"
    FINISH_TASK = "finish_task"
    REQUEST_USER_APPROVAL = "request_user_approval"
    CREATE_FILE = "create_file"


class BaseAction(BaseModel):
    """Base model for all proposed actions."""
    action_type: ActionType
    expected_result: str = Field(..., description="Expected visual or state outcome after action")
    timeout_seconds: float = Field(default=10.0, gt=0.0, description="Maximum execution timeout")
    reasoning: Optional[str] = Field(default=None, description="Model explanation for choosing this action")


class ObserveScreenAction(BaseAction):
    """Inspect current screen state."""
    action_type: Literal[ActionType.OBSERVE_SCREEN] = ActionType.OBSERVE_SCREEN
    region: Optional[List[int]] = Field(default=None, description="Optional bounding box [x, y, w, h] to focus on")


class ClickAction(BaseAction):
    """Click mouse at target coordinates."""
    action_type: Literal[ActionType.CLICK] = ActionType.CLICK
    x: int = Field(..., description="Target X coordinate in pixels")
    y: int = Field(..., description="Target Y coordinate in pixels")
    button: Literal["left", "right", "middle"] = Field(default="left", description="Mouse button to click")
    clicks: int = Field(default=1, ge=1, le=3, description="Number of clicks")


class DoubleClickAction(BaseAction):
    """Double-click mouse at target coordinates."""
    action_type: Literal[ActionType.DOUBLE_CLICK] = ActionType.DOUBLE_CLICK
    x: int = Field(..., description="Target X coordinate in pixels")
    y: int = Field(..., description="Target Y coordinate in pixels")


class RightClickAction(BaseAction):
    """Right-click mouse at target coordinates."""
    action_type: Literal[ActionType.RIGHT_CLICK] = ActionType.RIGHT_CLICK
    x: int = Field(..., description="Target X coordinate in pixels")
    y: int = Field(..., description="Target Y coordinate in pixels")


class TypeTextAction(BaseAction):
    """Type specified string of text."""
    action_type: Literal[ActionType.TYPE_TEXT] = ActionType.TYPE_TEXT
    text: str = Field(..., description="Text content to type")
    gradual: bool = Field(default=True, description="Whether to type character-by-character")


class PressKeyAction(BaseAction):
    """Press a single key or combination with modifiers."""
    action_type: Literal[ActionType.PRESS_KEY] = ActionType.PRESS_KEY
    key: str = Field(..., description="Key identifier (e.g. 'enter', 'tab', 'escape', 'a')")
    modifiers: List[str] = Field(default_factory=list, description="Modifier keys (e.g. ['command'], ['shift'])")


class ScrollAction(BaseAction):
    """Scroll mouse wheel."""
    action_type: Literal[ActionType.SCROLL] = ActionType.SCROLL
    clicks: int = Field(..., description="Scroll units (positive = up, negative = down)")
    direction: Literal["up", "down", "left", "right"] = Field(default="down", description="Scroll direction")
    x: Optional[int] = Field(default=None, description="Optional anchor X coordinate")
    y: Optional[int] = Field(default=None, description="Optional anchor Y coordinate")


class WaitAction(BaseAction):
    """Wait for a brief duration to allow UI updates to settle."""
    action_type: Literal[ActionType.WAIT] = ActionType.WAIT
    duration_seconds: float = Field(default=1.0, ge=0.1, le=30.0, description="Pause duration in seconds")


class FinishTaskAction(BaseAction):
    """Declare the entire task complete or terminated."""
    action_type: Literal[ActionType.FINISH_TASK] = ActionType.FINISH_TASK
    summary: str = Field(..., description="Summary of accomplishments or terminal status")
    success: bool = Field(default=True, description="Whether the task succeeded overall")


class RequestUserApprovalAction(BaseAction):
    """Halt automated execution and request explicit user confirmation."""
    action_type: Literal[ActionType.REQUEST_USER_APPROVAL] = ActionType.REQUEST_USER_APPROVAL
    reason: str = Field(..., description="Why human confirmation is required")
    proposed_action: str = Field(..., description="Description of the action waiting for authorization")


class CreateFileAction(BaseAction):
    """Create a new file in the workspace and open it in the editor."""
    action_type: Literal[ActionType.CREATE_FILE] = ActionType.CREATE_FILE
    filename: str = Field(..., description="Name or relative path of the file to create (e.g. 'grid.py')")
    initial_content: Optional[str] = Field(default="", description="Optional initial content for the file")


ActionProposal = Union[
    ObserveScreenAction,
    ClickAction,
    DoubleClickAction,
    RightClickAction,
    TypeTextAction,
    PressKeyAction,
    ScrollAction,
    WaitAction,
    FinishTaskAction,
    RequestUserApprovalAction,
    CreateFileAction,
]


def _extract_json_payload(raw_text: str) -> dict:
    """Extract JSON object from raw response string (supports markdown code blocks and raw control chars)."""
    cleaned = raw_text.strip()
    # Check for markdown code fences
    fence_match = re.search(r"```(?:json)?\s*([\s\S]*?)\s*```", cleaned)
    if fence_match:
        cleaned = fence_match.group(1).strip()

    # Check for outermost JSON object brackets { ... }
    brace_match = re.search(r"(\{[\s\S]*\})", cleaned)
    if brace_match:
        cleaned = brace_match.group(1).strip()

    try:
        return json.loads(cleaned, strict=False)
    except json.JSONDecodeError:
        # Fallback 1: Clean trailing commas before closing braces/brackets
        cleaned_no_trailing = re.sub(r",\s*([\]}])", r"\1", cleaned)
        try:
            return json.loads(cleaned_no_trailing, strict=False)
        except json.JSONDecodeError:
            pass
        # Fallback 2: Escape raw control characters if still unescaped
        cleaned_sanitized = re.sub(
            r"[\x00-\x1f\x7f-\x9f]",
            lambda m: "\\n" if m.group(0) == "\n" else ("\\t" if m.group(0) == "\t" else " "),
            cleaned,
        )
        return json.loads(cleaned_sanitized, strict=False)


_ACTION_TYPE_MAP = {
    ActionType.OBSERVE_SCREEN: ObserveScreenAction,
    ActionType.CLICK: ClickAction,
    ActionType.DOUBLE_CLICK: DoubleClickAction,
    ActionType.RIGHT_CLICK: RightClickAction,
    ActionType.TYPE_TEXT: TypeTextAction,
    ActionType.PRESS_KEY: PressKeyAction,
    ActionType.SCROLL: ScrollAction,
    ActionType.WAIT: WaitAction,
    ActionType.FINISH_TASK: FinishTaskAction,
    ActionType.REQUEST_USER_APPROVAL: RequestUserApprovalAction,
    ActionType.CREATE_FILE: CreateFileAction,
}


def parse_action(raw: Union[dict, str]) -> ActionProposal:
    """Parse and validate a model-proposed action into a typed Action model."""
    if isinstance(raw, str):
        data = _extract_json_payload(raw)
    elif isinstance(raw, dict):
        data = raw
    else:
        raise ValueError(f"Unsupported action payload type: {type(raw)}")

    raw_action_type = data.get("action_type")
    if not raw_action_type:
        raise ValueError("Missing required field 'action_type' in action proposal")

    # Gracefully map common model action variations to supported actions
    raw_lower = str(raw_action_type).lower().strip()
    if raw_lower in ("create_file", "new_file", "open_new_file", "make_file"):
        data["action_type"] = ActionType.CREATE_FILE.value
        filename = data.get("filename", data.get("file", data.get("name", "untitled.py")))
        data["filename"] = filename
        initial_content = data.get("initial_content", data.get("content", data.get("code", "")))
        data["initial_content"] = initial_content
        data.setdefault("expected_result", f"File '{filename}' created in workspace and opened in editor")
        raw_action_type = ActionType.CREATE_FILE.value
    elif raw_lower in ("save_file", "save"):
        data["action_type"] = ActionType.PRESS_KEY.value
        data.setdefault("key", "s")
        data.setdefault("modifiers", ["command"])
        data.setdefault("expected_result", "File saved")
        raw_action_type = ActionType.PRESS_KEY.value
    elif raw_lower in ("write_file", "type", "input_text", "insert_text", "write_code"):
        filename = data.get("filename", data.get("file", data.get("name")))
        # If write_file or write_code provides a filename, map it to CREATE_FILE with initial_content
        if filename and raw_lower in ("write_file", "write_code"):
            data["action_type"] = ActionType.CREATE_FILE.value
            data["filename"] = filename
            data["initial_content"] = data.get("content", data.get("code", data.get("text", "")))
            data.setdefault("expected_result", f"File '{filename}' created in workspace with code and opened in editor")
            raw_action_type = ActionType.CREATE_FILE.value
        else:
            data["action_type"] = ActionType.TYPE_TEXT.value
            data.setdefault("text", data.get("content", data.get("code", data.get("text", ""))))
            data.setdefault("expected_result", f"Text entered into editor for {data.get('filename', 'code')}")
            raw_action_type = ActionType.TYPE_TEXT.value

    try:
        action_enum = ActionType(raw_action_type)
    except ValueError:
        raise ValueError(f"Unknown or unsupported action_type: '{raw_action_type}'")

    model_cls = _ACTION_TYPE_MAP[action_enum]
    return model_cls.model_validate(data)
