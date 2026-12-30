# Copyright (c) serrebidev and contributors
# This file is part of BlindRSS
# SPDX-License-Identifier: MIT

"""New rows must neither repaint the article list nor wait for the GIL per cell.

wx's Thaw() repaints all of it. While feeds refresh, that repaint after every
batch of rows left NVDA without an answer until the list was complete.
"""

import os
import sys

import pytest

REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if REPO_ROOT not in sys.path:
    sys.path.insert(0, REPO_ROOT)

import wx

from gui.widgets import no_redraw, set_row_cells


@pytest.mark.skipif(sys.platform != "win32", reason="checks the native Win32 list")
@pytest.mark.parametrize("rows, repaints_visible_rows", [(200, False), (3, True)])
def test_only_changed_rows_are_repainted(rows, repaints_visible_rows):
    import ctypes
    from ctypes import wintypes

    app = wx.App.Get() or wx.App()
    frame = wx.Frame(None, size=(400, 300))
    try:
        articles = wx.ListCtrl(frame, style=wx.LC_REPORT)
        articles.InsertColumn(0, "Title")
        for i in range(rows):
            articles.InsertItem(i, str(i))
        frame.ShowWithoutActivating()
        wx.SafeYield()
        articles.Update()

        with no_redraw(articles):
            articles.InsertItem(rows, "new")

        area = wintypes.RECT()
        ctypes.windll.user32.GetUpdateRect(wintypes.HWND(articles.GetHandle()), ctypes.byref(area), False)
        first_row = articles.GetItemRect(0)
        assert (area.bottom > first_row.Bottom) is repaints_visible_rows
        assert articles.GetItemText(rows) == "new"
    finally:
        frame.Destroy()
        wx.SafeYield()
    del app


@pytest.mark.skipif(sys.platform != "win32", reason="checks the native Win32 list")
def test_drawing_is_held_back_and_returns_after_an_error():
    import ctypes
    from ctypes import wintypes

    app = wx.App.Get() or wx.App()
    frame = wx.Frame(None, size=(400, 300))
    try:
        articles = wx.ListCtrl(frame, style=wx.LC_REPORT)
        articles.InsertColumn(0, "Title")
        articles.InsertItem(0, "0")
        frame.ShowWithoutActivating()
        wx.SafeYield()

        def waits_for_paint():
            return bool(ctypes.windll.user32.GetUpdateRect(wintypes.HWND(articles.GetHandle()), None, False))

        articles.Update()
        with pytest.raises(ZeroDivisionError):
            with no_redraw(articles):
                articles.InsertItem(1, "1")
                assert not waits_for_paint()
                1 / 0
        articles.Update()
        articles.InsertItem(2, "2")
        assert waits_for_paint()
    finally:
        frame.Destroy()
        wx.SafeYield()
    del app


@pytest.mark.skipif(sys.platform != "win32", reason="checks the native Win32 list")
def test_cells_are_the_same_as_with_setitem():
    texts = ["", "Zażółć gęślą jaźń", "🎧", "two\nlines", "long " * 80]
    app = wx.App.Get() or wx.App()
    frame = wx.Frame(None, size=(400, 300))
    try:
        rows = []
        for with_wx in (True, False):
            articles = wx.ListCtrl(frame, style=wx.LC_REPORT)
            for col in range(6):
                articles.InsertColumn(col, str(col))
            articles.InsertItem(0, "first")
            articles.InsertItem(1, "second")
            if with_wx:
                for col, text in enumerate(texts, 1):
                    articles.SetItem(1, col, text)
            else:
                set_row_cells(articles, 1, list(enumerate(texts, 1)))
            rows.append([[articles.GetItemText(row, col) for col in range(6)] for row in (0, 1)])
        assert rows[0] == rows[1] == [["first", "", "", "", "", ""], ["second", *texts]]
    finally:
        frame.Destroy()
        wx.SafeYield()
    del app
