# Copyright (c) serrebidev and contributors
# This file is part of BlindRSS
# SPDX-License-Identifier: MIT

"""What every arrow key in the article list does must not wait for the GIL.

While feeds are refreshed, the UI thread gets it back only after 5 to 20 ms.
"""

import sys
import threading

import pytest

wx = pytest.importorskip("wx")

from core.utils import start_later
from gui.reader_performance import LARGE_READER_TEXT_CHARS, replace_text_control_value
from gui.widgets import call_later, replace_short_text

ARTICLE = "Title\nDate: today\n" + "-" * 40 + "\n\n" + "Zażółć gęślą jaźń. 🎧\n" * 60


@pytest.fixture
def frame():
    app = wx.App.Get() or wx.App()
    frame = wx.Frame(None, size=(400, 300))
    yield frame
    frame.Destroy()
    wx.SafeYield()
    del app


@pytest.mark.skipif(sys.platform != "win32", reason="checks the native Win32 text control")
@pytest.mark.parametrize("old_lines", [100, 5000])
@pytest.mark.parametrize("text", ["Loading...", ARTICLE, "", "\n🎧", "one\r\ntwo\rthree\nfour"])
def test_a_text_is_written_as_with_setvalue(frame, text, old_lines):
    states = []
    for with_wx in (True, False):
        ctrl = wx.TextCtrl(frame, size=(300, 80), style=wx.TE_MULTILINE | wx.TE_READONLY | wx.TE_RICH2)
        ctrl.SetValue("old text\n" * old_lines)
        ctrl.SetInsertionPointEnd()
        if with_wx:
            ctrl.SetValue(text)
        else:
            assert replace_short_text(ctrl, text, LARGE_READER_TEXT_CHARS) is True
            assert replace_text_control_value(ctrl, text) is False  # the same text again
        first_line = ctrl.HitTestPos(wx.Point(2, 2))[1]
        states.append((ctrl.GetValue(), ctrl.GetSelection(), ctrl.IsModified(), first_line))
    assert states[0] == states[1]


@pytest.mark.skipif(sys.platform != "win32", reason="checks the native Win32 text control")
def test_long_texts_are_left_to_wx(frame):
    ctrl = wx.TextCtrl(frame, style=wx.TE_MULTILINE | wx.TE_RICH2)
    assert replace_short_text(ctrl, "x" * 100, 100) is None
    assert ctrl.GetValue() == ""


def test_a_job_without_ui_waits_in_its_own_thread():
    seen, done = [], threading.Event()

    def job(value):
        thread = threading.current_thread()
        seen.append((value, thread is threading.main_thread(), thread.daemon))
        done.set()

    start_later(0.01, job, 7)
    assert done.wait(5)
    assert seen == [(7, False, True)]


def test_one_timer_makes_the_last_of_the_calls(frame):
    calls = []
    loop = wx.GUIEventLoop()

    def last_call(name):
        calls.append(name)
        loop.Exit()

    def call_again():
        calls.append("second")
        call_later(timer, 1, last_call, "third")

    timer = call_later(None, 1, calls.append, "first")
    assert call_later(timer, 1, call_again) is timer
    guard = wx.CallLater(5000, loop.Exit)
    loop.Run()
    guard.Stop()
    assert calls == ["second", "third"]
    assert not timer.IsRunning()
