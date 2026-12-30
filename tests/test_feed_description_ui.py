# Copyright (c) serrebidev and contributors
# This file is part of BlindRSS
# SPDX-License-Identifier: MIT

from types import SimpleNamespace

import gui.mainframe as mainframe
from core import article_columns


class _ListCtrl:
    def __init__(self):
        self.rows = []
        self.frozen = False
        self.columns = []

    def GetHandle(self):
        return 0  # no native window

    def DeleteAllItems(self):
        self.rows = []

    def DeleteAllColumns(self):
        self.columns = []

    def InsertColumn(self, index, label, width=0):
        self.columns.insert(index, label)
        return index

    def InsertItem(self, idx, text):
        row = [""] * 7
        row[mainframe.ARTICLE_COL_TITLE] = text
        self.rows.insert(idx, row)
        return idx

    def SetItem(self, idx, col, text):
        self.rows[idx][col] = text

    def GetItemCount(self):
        return len(self.rows)

    def GetFirstSelected(self):
        return -1

    def GetFocusedItem(self):
        return getattr(self, "focused", -1)

    def SetItemState(self, idx, state, mask):
        self.focused = idx

    def Freeze(self):
        self.frozen = True

    def Thaw(self):
        self.frozen = False


class _Host:
    _render_articles_list = mainframe.MainFrame._render_articles_list
    _article_render_done = mainframe.MainFrame._article_render_done
    _focus_first_row_if_unvisited = mainframe.MainFrame._focus_first_row_if_unvisited
    _window_is_or_child = mainframe.MainFrame._window_is_or_child
    _insert_article_row = mainframe.MainFrame._insert_article_row
    _article_media_label = mainframe.MainFrame._article_media_label
    _should_play_in_player = mainframe.MainFrame._should_play_in_player
    _raw_article_description = mainframe.MainFrame._raw_article_description
    _article_description_text = mainframe.MainFrame._article_description_text
    _article_description_preview = mainframe.MainFrame._article_description_preview
    _apply_column_layout = mainframe.MainFrame._apply_column_layout
    _resolve_column_layout = mainframe.MainFrame._resolve_column_layout
    _global_column_layout = mainframe.MainFrame._global_column_layout
    _feed_column_override = mainframe.MainFrame._feed_column_override
    _col = mainframe.MainFrame._col
    _set_col = mainframe.MainFrame._set_col

    def __init__(self):
        self.list_ctrl = _ListCtrl()
        self.feed_map = {"f1": SimpleNamespace(title="Example Feed")}
        self.config_manager = SimpleNamespace(get=lambda key, default=None: default)
        self._column_keys = []
        self._column_index = {}
        self._applied_column_keys = None
        self._after_article_render = []
        self._cursor_lost = False
        self._render_slice_s = float("inf")
        self._feed_column_overrides = {}
        self._apply_column_layout(self._resolve_column_layout(None))

    def _get_display_title(self, article):
        return article.title

    def _get_focused_window(self):
        return None  # keyboard focus is outside the article list

    def _show_images_for_feed(self, _feed_id):
        return False

    def _strip_html(self, html, include_images=None):
        return mainframe.utils.html_to_text(html, include_images=bool(include_images))


def _article(**kw):
    data = dict(
        title="Title",
        url="https://example.com/article",
        content="<p>Full feed content.</p>",
        description="<p>Short <strong>RSS description</strong>.</p>",
        date="2026-05-31T00:00:00Z",
        author="Author",
        feed_id="f1",
        is_read=False,
    )
    data.update(kw)
    return SimpleNamespace(**data)


def test_article_list_renders_description_column_without_moving_status():
    host = _Host()

    host._render_articles_list([_article()])

    row = host.list_ctrl.rows[0]
    assert row[mainframe.ARTICLE_COL_DESCRIPTION] == "Short RSS description."
    assert row[mainframe.ARTICLE_COL_STATUS] == "Unread"
    # New media column sits right after the title; a plain web article has none.
    assert row[mainframe.ARTICLE_COL_MEDIA] == mainframe.ARTICLE_MEDIA_NO


def test_description_preview_truncates_long_text():
    host = _Host()
    article = _article(description="<p>" + ("word " * 20) + "</p>")

    preview = host._article_description_preview(article, max_len=24)

    assert len(preview) <= 24
    assert preview.endswith("...")


def test_description_uses_content_only_when_description_is_legacy_none():
    host = _Host()
    article = _article(description=None, content="<p>Legacy content fallback.</p>")

    assert host._article_description_text(article) == "Legacy content fallback."
