# Copyright (c) serrebidev and contributors
# This file is part of BlindRSS
# SPDX-License-Identifier: MIT

"""Media shortcuts and F1 work in every window, without a filter on every event.

The app handles the keys that no window has used. It used to look at them
through two Python ``wx.EventFilter`` objects, which wx also passes every other
event of every window. Each time, the UI thread had to get the GIL back from the
feed workers: over 100 times per arrow key with NVDA running, so that speech
lagged by up to seconds during a refresh.
"""

import pathlib
import re
import sys
from types import SimpleNamespace

import pytest

wx = pytest.importorskip("wx")

import main
from gui import help_context
from gui.dialogs import ShortcutCaptureDialog
from gui.mainframe import MainFrame
from gui.shortcut_keys import event_to_accel


class _App(wx.App):
    """RSSApp's handling of unused keys, without the rest of its start-up."""

    _bind_global_keys = main.RSSApp._bind_global_keys
    _on_unused_key = main.RSSApp._on_unused_key


class _Hotkeys:
    def __init__(self):
        self.keys = []

    def handle_ctrl_key(self, event, actions):
        assert event.GetKeyCode() in actions
        self.keys.append(event.GetKeyCode())
        return True


class _Player:
    playing = True

    def is_audio_playing(self):
        return self.playing


class _Frame:
    _shortcut_cmd_map = {"F1": "help.user_guide", "Ctrl+P": "player.play_pause"}

    def __init__(self):
        self.dispatched = 0
        self.player_window = _Player()
        self._media_hotkeys = _Hotkeys()

    def dispatch_shortcut(self, event, focus=None, apply_text_guard=True):
        assert apply_text_guard
        self.dispatched += 1
        return True


@pytest.fixture(scope="module")
def wx_app():
    try:
        app = _App()
    except Exception as exc:  # pragma: no cover - depends on display availability
        pytest.skip(f"no display / wx.App() unavailable: {exc}")
    yield app


@pytest.fixture
def frame(wx_app):
    wx_app.frame = _Frame()
    wx_app._bind_global_keys()
    yield wx_app.frame
    wx_app.Unbind(wx.EVT_CHAR_HOOK)
    wx_app.Unbind(wx.EVT_HELP)


@pytest.fixture
def text_in_dialog(wx_app):
    dialog = wx.Dialog(None)
    yield wx.TextCtrl(dialog)
    dialog.Destroy()


@pytest.fixture
def help_calls(monkeypatch):
    calls = []
    monkeypatch.setattr(help_context, "show_context_help", lambda **kw: calls.append(kw))
    return calls


def _press(window, keycode, *, ctrl=False):
    """Send a key the way wx does. Returns whether anything used it."""
    event = wx.KeyEvent(wx.wxEVT_CHAR_HOOK)
    event.SetKeyCode(keycode)
    event.SetControlDown(ctrl)
    return window.GetEventHandler().ProcessEvent(event)


def test_play_pause_works_in_a_dialog(frame, text_in_dialog):
    assert _press(text_in_dialog, ord("P"), ctrl=True)
    assert frame.dispatched == 1


def test_seek_works_in_a_dialog_only_while_audio_plays(frame, text_in_dialog):
    assert _press(text_in_dialog, wx.WXK_RIGHT, ctrl=True)
    assert frame._media_hotkeys.keys == [wx.WXK_RIGHT]

    frame.player_window.playing = False
    assert not _press(text_in_dialog, wx.WXK_RIGHT, ctrl=True)
    assert frame._media_hotkeys.keys == [wx.WXK_RIGHT]


def test_f1_works_in_a_dialog(frame, text_in_dialog, help_calls):
    assert _press(text_in_dialog, wx.WXK_F1)
    assert len(help_calls) == 1


def test_f1_in_an_open_menu_names_the_highlighted_item(frame, wx_app, help_calls):
    """While a menu is open Windows sends its owner WM_HELP and no key at all."""
    window = wx.Frame(None)
    menu = wx.Menu()
    item = menu.Append(wx.ID_ANY, "Import OPML...")
    help_context.register_menu_command(item, "feeds.import_opml")
    try:
        assert window.GetEventHandler().ProcessEvent(wx.HelpEvent(wx.wxEVT_HELP, item.GetId()))
        assert [call["menu_id"] for call in help_calls] == [item.GetId()]
    finally:
        window.Destroy()


def test_other_keys_go_on_to_the_focused_control(frame, text_in_dialog, help_calls):
    assert not _press(text_in_dialog, wx.WXK_DOWN)
    assert not _press(text_in_dialog, ord("A"))
    assert not _press(text_in_dialog, ord("A"), ctrl=True)
    assert frame.dispatched == 0
    assert frame._media_hotkeys.keys == []
    assert help_calls == []


def test_a_window_can_use_the_keys_itself(frame, wx_app):
    """The shortcut capture dialog must be able to record Ctrl+P."""
    dialog = ShortcutCaptureDialog(None, "Play or pause")
    try:
        assert _press(dialog, ord("P"), ctrl=True)
        assert dialog.result == "Ctrl+P"
        assert frame.dispatched == 0
    finally:
        dialog.Destroy()


def test_the_program_has_no_event_filter_in_python():
    root = pathlib.Path(main.__file__).parent
    sources = [root / "main.py", *(root / "gui").rglob("*.py")]
    filters = [
        path.name
        for path in sources
        if re.search(r"\(wx\.EventFilter\)|\bdef FilterEvent\b", path.read_text(encoding="utf-8"))
    ]
    assert filters == []


class _ArrowKey:
    """Notes every call into wx. Each of them gives up the GIL."""

    def __init__(self):
        self.calls = []

    def GetKeyCode(self):
        self.calls.append("GetKeyCode")
        return wx.WXK_DOWN

    def __getattr__(self, name):
        return lambda: self.calls.append(name) or 0


def test_a_plain_key_needs_two_calls_into_wx():
    event = _ArrowKey()
    assert event_to_accel(event) is None
    assert event.calls == ["GetKeyCode", "GetModifiers"]


@pytest.mark.skipif(sys.platform != "win32", reason="wxGTK drops a key after DoAllowNextEvent")
def test_an_arrow_key_ends_in_the_main_window(frame, wx_app, monkeypatch):
    """The app is not asked about it, and the list or tree still gets it."""
    asked = []
    monkeypatch.setattr(wx_app._help_keys, "handle", lambda event: asked.append(event) or False)
    main_window = SimpleNamespace()
    window = wx.Frame(None)
    try:
        window.Bind(wx.EVT_CHAR_HOOK, lambda event: MainFrame.on_char_hook(main_window, event))
        event = wx.KeyEvent(wx.wxEVT_CHAR_HOOK)
        event.SetKeyCode(wx.WXK_DOWN)
        window.GetEventHandler().ProcessEvent(event)
        assert event.IsNextEventAllowed()
        assert asked == []
    finally:
        window.Destroy()

    event = _ArrowKey()
    MainFrame.on_char_hook(main_window, event)
    assert event.calls == ["GetKeyCode", "GetModifiers", "DoAllowNextEvent"]
