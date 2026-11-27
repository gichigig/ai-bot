"""Unit tests for typing controller, window manager, correction simulator, and VS Code interaction."""
import asyncio
import pytest
import time

from src.automation.typing_config import TypingConfig
from src.automation.window_manager import WindowManager, WindowFocusError
from src.automation.typing_controller import (
    TypingController,
    MockKeyboardBackend,
    TypingCancelledError,
)
from src.automation.correction_simulator import CorrectionSimulator
from src.automation.editor_interaction import (
    VSCodeIntelliSenseHelper,
    EditorState,
    SuggestionItem,
    SuggestionKind,
)


def test_window_manager_mock():
    wm = WindowManager(override_app_name="Visual Studio Code")
    assert wm.get_active_application() == "Visual Studio Code"
    assert wm.verify_active_application("Code") is True
    assert wm.verify_active_application("Safari") is False

    with pytest.raises(WindowFocusError):
        wm.assert_active_application("Safari")


def test_window_manager_editor_aliases():
    wm_electron = WindowManager(override_app_name="Electron")
    assert wm_electron.verify_active_application("Code") is True
    assert wm_electron.verify_active_application("Visual Studio Code") is True
    assert wm_electron.focus_editor() is True

    wm_antigravity = WindowManager(override_app_name="Antigravity")
    assert wm_antigravity.verify_active_application("Code") is True

    wm_code = WindowManager(override_app_name="Code")
    assert wm_code.verify_active_application("Electron") is True


def test_window_manager_chrome_and_excel():
    wm_chrome = WindowManager(override_app_name="Google Chrome")
    assert wm_chrome.verify_active_application("Google Chrome") is True
    assert wm_chrome.verify_active_application("Chrome") is True
    assert wm_chrome.verify_active_application("auto") is True
    assert wm_chrome.verify_active_application("excel") is True
    assert wm_chrome.verify_active_application("spreadsheet") is True
    assert wm_chrome.verify_active_application("Code") is False


def test_gradual_typing_basic():
    backend = MockKeyboardBackend()
    wm = WindowManager(override_app_name="Code")
    config = TypingConfig(
        gradual_typing=True,
        typing_interval_ms=5,
        word_pause_ms=10,
        line_pause_ms=15,
        punctuation_pause_ms=10,
        target_app_name="Code",
    )
    controller = TypingController(config=config, backend=backend, window_manager=wm)

    text_to_type = "def hello():\n    pass"
    asyncio.run(controller.type_text(text_to_type))

    assert backend.get_typed_text() == text_to_type
    assert len(backend.typed_characters) == len(text_to_type)


def test_non_gradual_typing():
    backend = MockKeyboardBackend()
    wm = WindowManager(override_app_name="Code")
    config = TypingConfig(gradual_typing=False, target_app_name="Code")
    controller = TypingController(config=config, backend=backend, window_manager=wm)

    asyncio.run(controller.type_text("immediate_text"))
    assert backend.get_typed_text() == "immediate_text"


def test_typing_pause_calculations():
    config = TypingConfig(
        typing_interval_ms=20,
        word_pause_ms=80,
        line_pause_ms=200,
        punctuation_pause_ms=120,
    )
    controller = TypingController(config=config)

    assert controller._calculate_pause_duration("a") == 0.02
    assert controller._calculate_pause_duration(" ") == 0.08
    assert controller._calculate_pause_duration("\n") == 0.20
    assert controller._calculate_pause_duration(".") == 0.12
    assert controller._calculate_pause_duration(":") == 0.12


def test_typing_cancellation_flag():
    backend = MockKeyboardBackend()
    wm = WindowManager(override_app_name="Code")
    config = TypingConfig(
        gradual_typing=True,
        typing_interval_ms=30,
        target_app_name="Code",
    )
    controller = TypingController(config=config, backend=backend, window_manager=wm)

    async def run_with_cancel():
        # Start typing a long text
        typing_task = asyncio.create_task(controller.type_text("A very long sentence that will be interrupted."))
        await asyncio.sleep(0.05)
        controller.request_cancellation()
        await typing_task

    with pytest.raises(TypingCancelledError):
        asyncio.run(run_with_cancel())

    # Text should be partially typed, not complete
    typed = backend.get_typed_text()
    assert len(typed) > 0
    assert len(typed) < len("A very long sentence that will be interrupted.")


def test_typing_cancellation_event():
    backend = MockKeyboardBackend()
    wm = WindowManager(override_app_name="Code")
    config = TypingConfig(
        gradual_typing=True,
        typing_interval_ms=25,
        target_app_name="Code",
    )
    controller = TypingController(config=config, backend=backend, window_manager=wm)
    cancel_evt = asyncio.Event()

    async def run_with_event():
        typing_task = asyncio.create_task(controller.type_text("Another long sentence.", cancel_event=cancel_evt))
        await asyncio.sleep(0.04)
        cancel_evt.set()
        await typing_task

    with pytest.raises(TypingCancelledError):
        asyncio.run(run_with_event())


def test_typing_window_focus_mismatch():
    backend = MockKeyboardBackend()
    # Mock active app is Finder, but target is Code
    wm = WindowManager(override_app_name="Finder")
    config = TypingConfig(target_app_name="Code", require_window_focus=True)
    controller = TypingController(config=config, backend=backend, window_manager=wm)

    with pytest.raises(WindowFocusError, match="Active window focus mismatch"):
        asyncio.run(controller.type_text("test text"))

    assert len(backend.typed_characters) == 0


def test_correction_simulator():
    backend = MockKeyboardBackend()
    simulator = CorrectionSimulator(backend=backend)

    actions = asyncio.run(simulator.simulate_typo_and_correction(
        intended_char="m",
        wrong_char="n",
        delay_before_fix_seconds=0.01,
    ))

    assert actions == ["type:n", "press:backspace", "type:m"]
    assert backend.typed_characters == ["n", "m"]
    assert backend.pressed_keys == [("backspace", [])]


def test_vscode_intellisense_selection_and_accept():
    backend = MockKeyboardBackend()
    helper = VSCodeIntelliSenseHelper(keyboard=backend)

    state = EditorState(
        is_intellisense_visible=True,
        suggestions=[
            SuggestionItem(label="import", kind=SuggestionKind.KEYWORD),
            SuggestionItem(label="isinstance", kind=SuggestionKind.FUNCTION),
            SuggestionItem(label="issubclass", kind=SuggestionKind.FUNCTION),
        ],
        selected_index=0,
    )

    # 1. Look up 'isinstance'
    idx = helper.select_suggestion_by_name(state, "isinstance")
    assert idx == 1

    # 2. Navigate and accept
    accepted = helper.navigate_and_accept_suggestion(state, target_index=idx, accept_key="tab")
    assert accepted is True
    # Down key once to reach index 1, then tab to accept
    assert backend.pressed_keys == [("down", []), ("tab", [])]


def test_vscode_intellisense_blind_tab_prevention():
    backend = MockKeyboardBackend()
    helper = VSCodeIntelliSenseHelper(keyboard=backend)

    # IntelliSense is NOT visible
    state = EditorState(is_intellisense_visible=False)

    accepted = helper.navigate_and_accept_suggestion(state, target_index=0)
    assert accepted is False
    assert len(backend.pressed_keys) == 0  # Rejects blindly pressing tab


def test_vscode_intellisense_dismissal():
    backend = MockKeyboardBackend()
    helper = VSCodeIntelliSenseHelper(keyboard=backend)

    state = EditorState(is_intellisense_visible=True)
    helper.dismiss_intellisense(state)

    assert state.is_intellisense_visible is False
    assert backend.pressed_keys == [("escape", [])]


def test_periodic_code_review_after_lines():
    backend = MockKeyboardBackend()
    wm = WindowManager(override_app_name="Code")
    config = TypingConfig(
        gradual_typing=True,
        typing_interval_ms=1,
        word_pause_ms=1,
        line_pause_ms=1,
        review_interval_lines=3,  # trigger review after 3 newlines
        review_enabled=True,
        target_app_name="Code",
    )
    controller = TypingController(config=config, backend=backend, window_manager=wm)

    lines_text = "line1\nline2\nline3\nline4"
    asyncio.run(controller.type_text(lines_text))

    # Should have pressed Up arrows to review preceding lines, Down arrows to return, and Cmd+Right to line end
    assert ("up", []) in backend.pressed_keys
    assert ("down", []) in backend.pressed_keys
    assert ("right", ["command"]) in backend.pressed_keys


def test_strip_emojis():
    text = "Hello 🚀 world! 🎵 Test “smart quotes” and emojis 😊🎉"
    cleaned = TypingController.strip_emojis(text)
    assert "🚀" not in cleaned
    assert "🎵" not in cleaned
    assert "😊" not in cleaned
    assert "🎉" not in cleaned
    assert '"smart quotes"' in cleaned


def test_intentional_mistake_simulation():
    backend = MockKeyboardBackend()
    wm = WindowManager(override_app_name="Code")
    config = TypingConfig(
        gradual_typing=True,
        typing_interval_ms=5,
        word_pause_ms=5,
        line_pause_ms=5,
        correction_simulation=True,
        correction_error_probability=1.0,  # Force intentional typo on every alnum char
        target_app_name="Code",
    )
    controller = TypingController(config=config, backend=backend, window_manager=wm)

    asyncio.run(controller.type_text("a"))
    # Should have typed wrong neighbor char, pressed backspace, then typed correct 'a'
    assert ("backspace", []) in backend.pressed_keys
    assert "a" in backend.typed_characters
