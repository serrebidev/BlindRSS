# Copyright (c) serrebidev and contributors
# This file is part of BlindRSS
# SPDX-License-Identifier: MIT

"""GUI-free tests for chunked + memoized article-list rendering.

These exercise MainFrame._render_articles_list and its helpers without a real
wx.App by binding the methods onto a lightweight host and driving a fake
ListCtrl. wx.CallAfter is monkeypatched so the deferred render batches can be
drained deterministically (mirroring the fake-object pattern used by
tests/test_mainframe_issue22_shortcuts.py).
"""

import os
import sqlite3
import sys
import time
from types import SimpleNamespace

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import gui.mainframe as mainframe
from core import article_columns, db, playback_state
from gui.mainframe import (
    ARTICLE_COL_TITLE,
    ARTICLE_COL_AUTHOR,
    ARTICLE_COL_DATE,
    ARTICLE_COL_FEED,
    ARTICLE_COL_DESCRIPTION,
    ARTICLE_COL_STATUS,
)


class _FakeFeed:
    def __init__(self, title):
        self.title = title


class _FakeConfig:
    """Stand-in for ConfigManager exposing just the get() the layout code uses."""

    def __init__(self, values=None):
        self.values = dict(values or {})

    def get(self, key, default=None):
        return self.values.get(key, default)


class _FakeListCtrl:
    """Minimal non-virtual ListCtrl double that records rows as column dicts."""

    def __init__(self):
        self.rows = []  # list of {col_index: value}
        self.freeze_depth = 0
        self.thaws = 0  # each repaints the whole list
        self.delete_all_calls = 0
        self.focused = -1
        self.selected = -1
        self.top = 0
        self.columns = []  # list of header labels, in display order
        self.state_calls = []

    def DeleteAllItems(self):
        self.delete_all_calls += 1
        self.rows = []
        self.focused = -1
        self.selected = -1

    def SetItemState(self, index, state, mask):
        self.state_calls.append((index, state, mask))
        if mask & mainframe.wx.LIST_STATE_FOCUSED:
            self.focused = index if state & mainframe.wx.LIST_STATE_FOCUSED else -1
        if mask & mainframe.wx.LIST_STATE_SELECTED:
            self.selected = index if state & mainframe.wx.LIST_STATE_SELECTED else -1

    def DeleteAllColumns(self):
        self.columns = []

    def InsertColumn(self, index, label, width=0):
        self.columns.insert(index, label)
        return index

    def InsertItem(self, index, label):
        index = max(0, min(int(index), len(self.rows)))
        self.rows.insert(index, {ARTICLE_COL_TITLE: label})
        if self.focused >= index:
            self.focused += 1
        if self.selected >= index:
            self.selected += 1
        if self.top >= index and len(self.rows) > 1:
            self.top += 1
        return index

    def SetItem(self, index, col, value):
        self.rows[index][col] = value

    def GetItemCount(self):
        return len(self.rows)

    def GetItemText(self, index, col=ARTICLE_COL_TITLE):
        if 0 <= index < len(self.rows):
            return self.rows[index].get(col, "")
        return ""

    def DeleteItem(self, index):
        del self.rows[index]
        if self.focused > index:
            self.focused -= 1
        elif self.focused == index:
            self.focused = -1
        if self.selected > index:
            self.selected -= 1
        elif self.selected == index:
            self.selected = -1
        if self.top > index:
            self.top -= 1

    def GetFocusedItem(self):
        return self.focused

    def GetFirstSelected(self):
        return self.selected

    def GetTopItem(self):
        return self.top

    def EnsureVisible(self, index):
        self.ensure_visible_calls = getattr(self, "ensure_visible_calls", []) + [index]

    def GetHandle(self):
        return 0

    def Freeze(self):
        self.freeze_depth += 1

    def Thaw(self):
        self.freeze_depth -= 1
        self.thaws += 1

    # Test convenience.
    def col(self, index, col):
        return self.rows[index].get(col, "")

    def titles(self):
        return [self.rows[i].get(ARTICLE_COL_TITLE, "") for i in range(len(self.rows))]


class _RenderHost:
    # Methods under test.
    _render_articles_list = mainframe.MainFrame._render_articles_list
    _insert_article_row = mainframe.MainFrame._insert_article_row
    _article_media_label = mainframe.MainFrame._article_media_label
    _should_play_in_player = mainframe.MainFrame._should_play_in_player
    _render_articles_batch = mainframe.MainFrame._render_articles_batch
    _render_batch_delay_ms = mainframe.MainFrame._render_batch_delay_ms
    _reassert_load_more_placeholder_last = mainframe.MainFrame._reassert_load_more_placeholder_last
    _defer_restore_during_render = mainframe.MainFrame._defer_restore_during_render
    _article_render_done = mainframe.MainFrame._article_render_done
    _article_description_preview = mainframe.MainFrame._article_description_preview
    _get_display_title = mainframe.MainFrame._get_display_title
    _add_loading_more_placeholder = mainframe.MainFrame._add_loading_more_placeholder
    _remove_loading_more_placeholder = mainframe.MainFrame._remove_loading_more_placeholder
    _update_loading_placeholder = mainframe.MainFrame._update_loading_placeholder
    _is_load_more_row = mainframe.MainFrame._is_load_more_row
    # Column layout (article list columns): the real methods, so renders exercise the same
    # key->index resolution the app uses.
    _apply_column_layout = mainframe.MainFrame._apply_column_layout
    _resolve_column_layout = mainframe.MainFrame._resolve_column_layout
    _global_column_layout = mainframe.MainFrame._global_column_layout
    _feed_column_override = mainframe.MainFrame._feed_column_override
    _col = mainframe.MainFrame._col
    _set_col = mainframe.MainFrame._set_col
    _clear_non_title_cells = mainframe.MainFrame._clear_non_title_cells
    _focus_first_row_if_unvisited = mainframe.MainFrame._focus_first_row_if_unvisited
    _user_focused_row = mainframe.MainFrame._user_focused_row
    _get_selected_article_index = mainframe.MainFrame._get_selected_article_index
    _window_is_or_child = mainframe.MainFrame._window_is_or_child

    def __init__(self, *, first_chunk=2, batch_size=2, feed_map=None, columns=None):
        self.list_ctrl = _FakeListCtrl()
        self.feed_map = feed_map or {}
        self.current_feed_id = "all"
        self.config_manager = _FakeConfig({"article_columns": columns})
        self._column_keys = []
        self._column_index = {}
        self._applied_column_keys = None
        self._apply_column_layout(self._resolve_column_layout(None))
        self._render_generation = 0
        self._render_first_chunk = first_chunk
        self._render_batch_size = batch_size
        self._article_render_inflight = False
        self._after_article_render = []
        self._cursor_lost = False
        self._render_slice_s = float("inf")
        self._feed_column_overrides = {}
        self._refresh_ui_batch_active = False
        self._loading_more_placeholder = False
        self._load_more_label = "Load more items (Enter)"
        self._loading_label = "Loading more..."
        # Spy: count builder calls per article id so memoization is observable.
        self.desc_text_calls = {}
        self.focus_window = None  # the window with keyboard focus
        self._last_key_at = 0.0

    def _queue_render_batch(self, *batch):
        # The app waits with a wx.Timer. Here the test drains the queue itself.
        mainframe.wx.CallLater(self._render_batch_delay_ms(), self._render_articles_batch, *batch)

    def _get_focused_window(self):
        return self.focus_window

    def _article_description_text(self, article, include_images=None):
        _ = include_images
        key = article.id
        self.desc_text_calls[key] = self.desc_text_calls.get(key, 0) + 1
        return f"Description for {article.title}"


def _make_article(idx, *, title=None, author=None, read=False):
    return mainframe.Article(
        title=title if title is not None else f"Title {idx}",
        url=f"https://example.com/{idx}",
        content="",
        date="",  # humanize_article_date("") -> "" (deterministic)
        author=author if author is not None else f"Author {idx}",
        feed_id="feed-1",
        id=f"article-{idx}",
        is_read=read,
    )


def _install_capturing_call_after(monkeypatch):
    captured = []

    def _fake_call_after(callback, *args, **kwargs):
        captured.append((callback, args, kwargs))

    def _fake_call_later(_ms, callback, *args, **kwargs):
        # Render batches chain via wx.CallLater(1, ...) so the real event loop
        # can interleave input between batches; for tests it drains the same.
        captured.append((callback, args, kwargs))

    monkeypatch.setattr(mainframe.wx, "CallAfter", _fake_call_after)
    monkeypatch.setattr(mainframe.wx, "CallLater", _fake_call_later)
    return captured


def _drain(captured):
    """Run queued callbacks FIFO; a callback may enqueue further batches."""
    guard = 0
    while captured:
        guard += 1
        assert guard < 10000, "runaway deferred-render queue"
        callback, args, kwargs = captured.pop(0)
        callback(*args, **kwargs)


def test_description_preview_memoized_across_renders(monkeypatch):
    captured = _install_capturing_call_after(monkeypatch)
    host = _RenderHost(first_chunk=2, batch_size=2)
    articles = [_make_article(i) for i in range(5)]
    preview_calls = []
    original_preview = mainframe.utils.html_to_text_preview

    def counting_preview(html, max_chars=320):
        preview_calls.append(html)
        return original_preview(html, max_chars=max_chars)

    monkeypatch.setattr(mainframe.utils, "html_to_text_preview", counting_preview)

    host._render_articles_list(articles)
    _drain(captured)
    # First full render builds each article's preview exactly once.
    assert len(preview_calls) == len(articles)

    host._render_articles_list(articles)
    _drain(captured)
    # Second render of the same articles reuses the memoized preview: no rebuilds.
    assert len(preview_calls) == len(articles)


def test_chunked_render_produces_one_row_per_article_in_order(monkeypatch):
    captured = _install_capturing_call_after(monkeypatch)
    feed_map = {"feed-1": _FakeFeed("My Feed")}
    host = _RenderHost(first_chunk=2, batch_size=2, feed_map=feed_map)
    articles = [_make_article(i, read=(i % 2 == 0)) for i in range(5)]

    host._render_articles_list(articles)
    # Only the synchronous first chunk is present immediately.
    assert host.list_ctrl.GetItemCount() == 2
    assert host._article_render_inflight is True
    assert len(captured) == 1

    _drain(captured)

    # Draining the deferred batches completes the list: one row per article,
    # input order preserved, no placeholder, correct column values.
    assert host.list_ctrl.GetItemCount() == 5
    assert host._article_render_inflight is False
    for i, a in enumerate(articles):
        assert host.list_ctrl.col(i, ARTICLE_COL_TITLE) == a.title
        assert host.list_ctrl.col(i, ARTICLE_COL_AUTHOR) == a.author
        assert host.list_ctrl.col(i, ARTICLE_COL_DATE) == ""
        assert host.list_ctrl.col(i, ARTICLE_COL_FEED) == "My Feed"
        assert host.list_ctrl.col(i, ARTICLE_COL_DESCRIPTION) == a._desc_preview_240
        assert host.list_ctrl.col(i, ARTICLE_COL_STATUS) == ("Read" if a.is_read else "Unread")


def test_slow_rows_are_spread_over_more_callbacks(monkeypatch):
    # While feeds refresh, one row can take longer than the whole time slice.
    # Keys and NVDA must get a turn after each, and no row may go missing.
    captured = _install_capturing_call_after(monkeypatch)
    host = _RenderHost(first_chunk=3, batch_size=3)
    host._render_slice_s = 0.0
    articles = [_make_article(i) for i in range(5)]

    host._render_articles_list(articles)
    host._add_loading_more_placeholder()
    assert host.list_ctrl.titles() == ["Title 0", host._load_more_label]
    assert host._article_render_inflight is True

    callback, args, kwargs = captured.pop(0)
    callback(*args, **kwargs)
    assert host.list_ctrl.titles() == ["Title 0", "Title 1", host._load_more_label]

    _drain(captured)
    assert host.list_ctrl.titles() == [*(a.title for a in articles), host._load_more_label]
    assert host._article_render_inflight is False
    assert host.list_ctrl.freeze_depth == 0


def test_a_batch_waits_at_most_twice_until_nvda_has_read_the_row(monkeypatch):
    _install_capturing_call_after(monkeypatch)
    host = _RenderHost(first_chunk=2, batch_size=2)
    host._queue_render_batch = mainframe.MainFrame._queue_render_batch.__get__(host)
    pauses = []
    host._render_timer = SimpleNamespace(StartOnce=pauses.append)
    host._ms_to_next_step = lambda: 250  # the user moves on all the time
    articles = [_make_article(i) for i in range(5)]

    host._render_articles_list(articles)
    mainframe.MainFrame._on_render_timer(host, None)
    mainframe.MainFrame._on_render_timer(host, None)
    assert host.list_ctrl.titles() == ["Title 0", "Title 1"]
    assert pauses == [1, 250, 250]

    # Without the rest the list would soon end.
    mainframe.MainFrame._on_render_timer(host, None)
    assert host.list_ctrl.titles() == [f"Title {i}" for i in range(4)]
    mainframe.MainFrame._on_render_timer(host, None)
    assert pauses == [1, 250, 250, 1, 250]


def test_a_batch_that_did_not_wait_is_the_one_step_after_the_key(monkeypatch):
    # Otherwise a step of the refresh could follow it before the next key.
    _install_capturing_call_after(monkeypatch)
    host = _RenderHost(first_chunk=2, batch_size=2)
    host._queue_render_batch = mainframe.MainFrame._queue_render_batch.__get__(host)
    host._ms_to_next_step = mainframe.MainFrame._ms_to_next_step.__get__(host)
    host._render_timer = SimpleNamespace(StartOnce=lambda _ms: None)
    monkeypatch.setattr(mainframe.time, "perf_counter", lambda: 100.3)

    host._render_articles_list([_make_article(i) for i in range(5)])
    host._last_key_at, host._stepped_after, host._render_waits = 100.2, None, 2
    mainframe.MainFrame._on_render_timer(host, None)
    assert host.list_ctrl.GetItemCount() == 4
    monkeypatch.setattr(mainframe.time, "perf_counter", lambda: 100.5)
    assert host._ms_to_next_step() == 200


def test_a_rebuilt_list_does_not_wait_for_a_user_without_a_cursor(monkeypatch):
    # It comes back after the last row. Each key would hold that back, and lead
    # the user further away from the article.
    _install_capturing_call_after(monkeypatch)
    host = _RenderHost(first_chunk=2, batch_size=2)
    host._queue_render_batch = mainframe.MainFrame._queue_render_batch.__get__(host)
    pauses = []
    host._render_timer = SimpleNamespace(StartOnce=pauses.append)
    host._ms_to_next_step = lambda: 250  # the user moves on all the time

    host._render_articles_list([_make_article(i) for i in range(5)])
    host._defer_restore_during_render(lambda: None, cursor=False)  # a merge
    mainframe.MainFrame._restore_list_view(host, None, None)  # the user was not in the list
    mainframe.MainFrame._on_render_timer(host, None)
    assert pauses == [1, 250]

    mainframe.MainFrame._restore_list_view(host, "article", None)
    mainframe.MainFrame._on_render_timer(host, None)
    mainframe.MainFrame._on_render_timer(host, None)
    assert host.list_ctrl.GetItemCount() == 5
    assert pauses == [1, 250, 1]
    assert host._cursor_lost is False


def test_one_step_per_key_and_the_others_when_the_user_pauses(monkeypatch):
    # A key every 450 ms must not hold back counts and new articles for good, and
    # no step may fall between the key and the end of NVDA's questions.
    now = [100.0]
    monkeypatch.setattr(mainframe.time, "perf_counter", lambda: now[0])
    host = SimpleNamespace(_last_key_at=100.0, _stepped_after=None)

    def wait():
        return mainframe.MainFrame._ms_to_next_step(host)

    for _key in range(2):
        host._last_key_at = now[0]
        assert wait() == pytest.approx(250, abs=1)
        now[0] += 0.2501
        assert wait() == 0
        assert wait() == pytest.approx(250, abs=1)
        now[0] += 0.2
    now[0] += 0.1
    assert wait() == wait() == 0


def test_all_batches_wait_on_one_timer(monkeypatch):
    # wx cleans up after every CallLater with a CallAfter. While feeds refresh,
    # that alone outlasted the pause, and NVDA got no answer until the end.
    captured = _install_capturing_call_after(monkeypatch)
    host = _RenderHost(first_chunk=2, batch_size=2)
    host._queue_render_batch = mainframe.MainFrame._queue_render_batch.__get__(host)
    pauses = []
    host._render_timer = SimpleNamespace(StartOnce=pauses.append)
    host._ms_to_next_step = lambda: 0
    articles = [_make_article(i) for i in range(5)]

    host._render_articles_list(articles)
    mainframe.MainFrame._on_render_timer(host, None)
    mainframe.MainFrame._on_render_timer(host, None)

    assert host.list_ctrl.titles() == [a.title for a in articles]
    assert host._article_render_inflight is False
    assert pauses == [1, 1]
    assert captured == []
    # Nor may a batch use up its pause by repainting the rows that are there.
    assert host.list_ctrl.thaws == 1


def test_no_rows_are_added_while_a_step_in_the_feed_tree_is_pending(monkeypatch):
    # NVDA is reading the new tree item then, and its commit drops this render.
    captured = _install_capturing_call_after(monkeypatch)
    host = _RenderHost(first_chunk=2, batch_size=2)
    articles = [_make_article(i) for i in range(5)]
    host._render_articles_list(articles)

    host._tree_pending_feed_id = "feed-2"
    callback, args, kwargs = captured.pop(0)
    callback(*args, **kwargs)
    assert host.list_ctrl.GetItemCount() == 2

    # The user went back to the first view: its render goes on.
    host._tree_pending_feed_id = None
    _drain(captured)
    assert host.list_ctrl.titles() == [a.title for a in articles]
    assert host._article_render_inflight is False


def test_superseded_generation_stops_stale_batches(monkeypatch):
    captured = _install_capturing_call_after(monkeypatch)
    host = _RenderHost(first_chunk=2, batch_size=2)
    first = [_make_article(i, title=f"A{i}") for i in range(5)]
    second = [_make_article(100 + i, title=f"B{i}") for i in range(3)]

    host._render_articles_list(first)  # renders A0,A1; queues a batch for A2..A4
    assert host.list_ctrl.titles() == ["A0", "A1"]
    assert len(captured) == 1

    # A new render (same feed) supersedes the first by bumping _render_generation.
    host._render_articles_list(second)
    assert host.list_ctrl.titles() == ["B0", "B1"]

    _drain(captured)

    # The stale first-render batch must add nothing; only the new view remains.
    assert host.list_ctrl.titles() == ["B0", "B1", "B2"]
    assert host._article_render_inflight is False


def test_view_switch_without_generation_bump_stops_batches(monkeypatch):
    captured = _install_capturing_call_after(monkeypatch)
    host = _RenderHost(first_chunk=2, batch_size=2)
    articles = [_make_article(i) for i in range(5)]

    host._render_articles_list(articles)  # gen=1, feed="all", batch queued
    assert host._article_render_inflight is True

    # Mirror _select_view's empty cached-view branch: swap the current view and
    # clear the list WITHOUT calling _render_articles_list (no generation bump).
    host.current_feed_id = "feed-9"
    host.list_ctrl.DeleteAllItems()
    host.list_ctrl.InsertItem(0, "No articles found.")

    _drain(captured)

    # The stale batch detects the view change and abandons instead of injecting
    # the old view's rows into the new (empty) view.
    assert host.list_ctrl.titles() == ["No articles found."]
    assert host._article_render_inflight is False


def test_empty_input_renders_single_empty_label(monkeypatch):
    captured = _install_capturing_call_after(monkeypatch)
    host = _RenderHost()

    host._render_articles_list([], empty_label="No articles found.")

    assert host.list_ctrl.GetItemCount() == 1
    assert host.list_ctrl.col(0, ARTICLE_COL_TITLE) == "No articles found."
    assert host._article_render_inflight is False
    assert captured == []


def test_async_batches_keep_load_more_placeholder_last(monkeypatch):
    captured = _install_capturing_call_after(monkeypatch)
    host = _RenderHost(first_chunk=2, batch_size=2)
    articles = [_make_article(i) for i in range(5)]

    host._render_articles_list(articles)
    # Caller adds the placeholder synchronously right after render returns, like
    # _select_view / _populate_articles do. It lands right after the first chunk.
    host._add_loading_more_placeholder()
    assert host._loading_more_placeholder is True
    assert host.list_ctrl.GetItemCount() == 3
    assert host.list_ctrl.col(2, ARTICLE_COL_TITLE) == host._load_more_label

    _drain(captured)

    # All articles rendered in order and the placeholder remains the LAST row,
    # even though later batches appended rows above it.
    assert host.list_ctrl.GetItemCount() == 6
    for i, a in enumerate(articles):
        assert host.list_ctrl.col(i, ARTICLE_COL_TITLE) == a.title
    assert host.list_ctrl.col(5, ARTICLE_COL_TITLE) == host._load_more_label
    assert host._is_load_more_row(5) is True
    assert host._is_load_more_row(4) is False


def test_description_preview_long_max_len_is_not_memoized_short(monkeypatch):
    # The 4000-char sort path must never receive the 240-char list truncation.
    _install_capturing_call_after(monkeypatch)
    host = _RenderHost()
    article = _make_article(0)
    article.description = "word " * 200  # ~1000 chars of plain text

    # Provide the real text builder path for this one article via a stub that
    # returns the raw description so lengths are meaningful.
    host._article_description_text = lambda a, include_images=None: a.description

    short = host._article_description_preview(article)  # default max_len=240
    long = host._article_description_preview(article, max_len=4000)

    assert len(short) <= 240
    assert short.endswith("...")
    assert len(long) > 240  # full text, not the cached 240-char preview
    assert getattr(article, "_desc_preview_240") == short


def test_refresh_batch_uses_longer_gaps_between_native_render_chunks():
    host = _RenderHost()

    assert host._render_batch_delay_ms() == 1
    host._refresh_ui_batch_active = True
    assert host._render_batch_delay_ms() == 15


def test_render_batches_slow_down_while_the_feed_tree_has_focus(monkeypatch):
    # Arrowing through the tree: each step's render is cancelled by the next
    # step, so its batches must leave NVDA room to speak the tree item.
    host = _RenderHost()
    host.tree = host.focus_window = object()

    assert host._render_batch_delay_ms() == 60
    host._refresh_ui_batch_active = True
    assert host._render_batch_delay_ms() == 60

    # During a refresh a batch would hold up the next step: none in the second after a key.
    monkeypatch.setattr(mainframe.time, "perf_counter", lambda: 100.25)
    host._last_key_at = 100.0
    assert host._render_batch_delay_ms() == 750

    host.focus_window = host.list_ctrl
    assert host._render_batch_delay_ms() == 15
    host._refresh_ui_batch_active = False
    assert host._render_batch_delay_ms() == 1


def test_incremental_plan_accepts_insert_plus_capped_oldest_suffix_trim():
    host = _RenderHost()
    host._article_cache_id = lambda article: article.cache_id
    old = [_make_article(i) for i in range(4)]
    fresh = _make_article(9)
    new = [fresh, *old[:3]]

    plan = mainframe.MainFrame._plan_incremental_list_update(
        host, old, new, {fresh.cache_id}
    )

    assert plan == ([(0, fresh)], 1)


def test_incremental_plan_rejects_middle_removal():
    host = _RenderHost()
    host._article_cache_id = lambda article: article.cache_id
    old = [_make_article(i) for i in range(4)]
    fresh = _make_article(9)
    new = [fresh, old[0], old[2], old[3]]

    plan = mainframe.MainFrame._plan_incremental_list_update(
        host, old, new, {fresh.cache_id}
    )

    assert plan is None


class _MergeHost(_RenderHost):
    _quick_merge_articles = mainframe.MainFrame._quick_merge_articles
    _merge_article_rows = mainframe.MainFrame._merge_article_rows
    _on_merge_timer = mainframe.MainFrame._on_merge_timer
    _ms_to_next_step = mainframe.MainFrame._ms_to_next_step
    _rows_held = False
    _last_key_at = 0.0
    _stepped_after = None
    _refresh_step_pause_ms = 60
    _plan_incremental_list_update = mainframe.MainFrame._plan_incremental_list_update
    _set_base_articles = mainframe.MainFrame._set_base_articles
    _capture_top_article_for_restore = mainframe.MainFrame._capture_top_article_for_restore
    _read_filter_mode_for_view = mainframe.MainFrame._read_filter_mode_for_view
    _has_stale_read_filter_rows = mainframe.MainFrame._has_stale_read_filter_rows

    def __init__(self):
        super().__init__(first_chunk=4, batch_size=4)
        self.article_page_size = 4
        self.current_feed_id = "all"
        self.current_request_id = 1
        self._base_view_id = "all"
        self._updating_list = False
        self._state = {"paged_offset": 4, "total": 10}
        self._removed_since_request = set()
        self.merge_pauses = []
        self._merge_timer = SimpleNamespace(StartOnce=self.merge_pauses.append)

    def _article_cache_id(self, article):
        return article.cache_id

    def _ensure_view_state(self, _feed_id):
        return self._state

    def _is_search_active(self):
        return False

    def _sort_articles_for_display(self, articles):
        return sorted(
            articles,
            key=lambda article: (article.timestamp, article.cache_id),
            reverse=True,
        )

    def _queue_fulltext_prefetch(self, _articles):
        return None

    def _restore_list_view(self, *_args):
        raise AssertionError("incremental merge must not restore the whole list")

    def _restore_load_more_focus(self):
        raise AssertionError("incremental merge must not restore the placeholder")


def test_quick_merge_updates_capped_page_without_full_native_rebuild():
    host = _MergeHost()
    old = [_make_article(i) for i in range(4)]
    for timestamp, article in zip((4, 3, 2, 1), old):
        article.timestamp = timestamp
    host._base_articles = list(old)
    host.current_articles = list(old)
    for idx, article in enumerate(old):
        host._insert_article_row(idx, article)
    host.list_ctrl.delete_all_calls = 0
    host.list_ctrl.focused = 1
    host.list_ctrl.selected = 1
    host.list_ctrl.top = 1

    fresh = _make_article(9)
    fresh.timestamp = 5
    host._quick_merge_articles([fresh, *old[:3]], 1, "all")

    assert host.list_ctrl.delete_all_calls == 0
    assert host.list_ctrl.titles()[:4] == [fresh.title, *(a.title for a in old[:3])]
    assert host.list_ctrl.titles()[4] == host._load_more_label
    assert host.list_ctrl.focused == 2
    assert host.list_ctrl.selected == 2


def _host_with_new_articles(monkeypatch, *, old_count=4, new_count=3):
    """A rendered _MergeHost, and a page with new articles between the old ones."""
    captured = _install_capturing_call_after(monkeypatch)
    host = _MergeHost()
    host.article_page_size = old_count
    host._state = {"paged_offset": old_count, "total": 100}
    old = [_make_article(i) for i in range(old_count)]
    fresh = [_make_article(100 + i) for i in range(new_count)]
    for i, article in enumerate(old):
        article.timestamp = 100 - 2 * i
    for i, article in enumerate(fresh):
        article.timestamp = 101 - 2 * i  # one above each old article
    host._base_articles = list(old)
    host.current_articles = list(old)
    host._render_articles_list(host.current_articles)
    host._add_loading_more_placeholder()
    _drain(captured)
    page = sorted([*old, *fresh], key=lambda a: a.timestamp, reverse=True)[:old_count]
    host.list_ctrl.delete_all_calls = 0
    host._render_slice_s = 0.0  # from here on, one row takes longer than a slice
    return captured, host, page


def _assert_rows_match_the_view(host):
    titles = host.list_ctrl.titles()
    assert titles == [*(a.title for a in host.current_articles), host._load_more_label]
    # The view itself knows no article without a row, so whatever happens before
    # the next step, that article still counts as new.
    ids = {a.cache_id for a in host.current_articles}
    assert {a.cache_id for a in host._base_articles} <= ids
    assert host._state["id_set"] <= ids


def test_many_new_articles_are_merged_in_steps(monkeypatch):
    # A refresh after a long break can bring dozens of articles into the open view.
    # In one callback their rows held back keys and speech while feeds refreshed.
    _captured, host, page = _host_with_new_articles(monkeypatch)

    host._quick_merge_articles(page, 1, "all")
    steps = 1
    while host.merge_pauses:
        assert host.merge_pauses == [60]
        host.merge_pauses.clear()
        _assert_rows_match_the_view(host)
        assert len(host.current_articles) == 4
        host._on_merge_timer(None)
        steps += 1

    assert steps == 2  # one per new article on the page
    _assert_rows_match_the_view(host)
    assert host.current_articles == page
    assert host._base_articles == page
    assert host.list_ctrl.delete_all_calls == 0


def test_the_article_under_the_cursor_stays_there_during_a_merge_in_steps(monkeypatch):
    _captured, host, page = _host_with_new_articles(monkeypatch)
    host.focus_window = host.list_ctrl
    host.list_ctrl.focused = host.list_ctrl.selected = 1
    title = host.list_ctrl.titles()[1]
    host.selected_article_id = host.current_articles[1].cache_id

    host._quick_merge_articles(page, 1, "all")
    while host.merge_pauses:
        host.merge_pauses.clear()
        assert host.list_ctrl.titles()[host.list_ctrl.focused] == title
        host._on_merge_timer(None)

    assert host.list_ctrl.titles()[host.list_ctrl.focused] == title
    assert host.list_ctrl.selected == host.list_ctrl.focused


def test_a_newer_request_ends_a_merge_in_steps(monkeypatch):
    # That request fetches the same rows again.
    _captured, host, page = _host_with_new_articles(monkeypatch)
    host._quick_merge_articles(page, 1, "all")
    assert host.merge_pauses
    host.merge_pauses.clear()
    before = host.list_ctrl.titles()

    host.current_request_id = 2
    host._on_merge_timer(None)

    assert host.list_ctrl.titles() == before
    assert host.merge_pauses == []


def test_a_new_render_does_not_lose_the_rest_of_a_merge(monkeypatch):
    # Changing the sort order between two steps renders the list again, without
    # the articles that still wait.
    captured, host, page = _host_with_new_articles(monkeypatch)
    host._quick_merge_articles(page, 1, "all")
    assert host.merge_pauses
    host.merge_pauses.clear()

    host._remove_loading_more_placeholder()
    host._render_articles_list(host.current_articles)
    host._add_loading_more_placeholder()
    host._on_merge_timer(None)  # the timer ends before the render does
    _drain(captured)
    while host.merge_pauses:
        host.merge_pauses.clear()
        host._on_merge_timer(None)

    _assert_rows_match_the_view(host)
    assert host.current_articles == page


@pytest.mark.parametrize("steps_before", [0, 1])
def test_a_merge_waits_while_the_user_has_just_moved(monkeypatch, steps_before):
    # NVDA is reading the article the user came to.
    _captured, host, page = _host_with_new_articles(monkeypatch)
    host._next_merge = (page, 1, "all")
    for _step in range(steps_before):
        host._on_merge_timer(None)
    before = host.list_ctrl.titles()
    host.merge_pauses.clear()

    host._last_key_at = time.perf_counter()
    host._on_merge_timer(None)
    assert host.list_ctrl.titles() == before
    (wait_ms,) = host.merge_pauses
    assert 200 < wait_ms <= 250

    host._last_key_at -= 0.5
    for _step in range(2 - steps_before):
        host._on_merge_timer(None)
    _assert_rows_match_the_view(host)
    assert host.current_articles == page


def test_no_row_moves_while_the_article_menu_is_open(monkeypatch):
    # wx also runs timers and posted calls there, and the command that follows
    # knows only row numbers.
    _captured, host, page = _host_with_new_articles(monkeypatch)
    before = host.list_ctrl.titles()
    host._rows_held = True
    host._quick_merge_articles(page, 1, "all")
    host._on_merge_timer(None)
    assert host.list_ctrl.titles() == before
    assert host.merge_pauses == [250, 250]

    host._rows_held = False
    host._on_merge_timer(None)
    host._on_merge_timer(None)
    _assert_rows_match_the_view(host)
    assert host.current_articles == page


def test_no_new_page_is_fetched_while_articles_still_wait():
    # That page may no longer reach the articles that wait for their row.
    calls = []
    host = SimpleNamespace(
        tree=SimpleNamespace(GetSelection=lambda: object()),
        _get_feed_id_from_tree_item=lambda _item: "all",
        _wrap_view_id_with_filter=lambda view: view,
        _is_search_active=lambda: False,
        _base_view_id="all",
        _base_articles=[object()],
        current_feed_id="all",
        current_articles=[object()],
        _merge_timer=SimpleNamespace(IsRunning=lambda: True),
        _request_article_reload=lambda: calls.append("later"),
        _begin_articles_load=lambda *_args, **_kwargs: calls.append("now"),
    )
    reload = mainframe.MainFrame._reload_selected_articles
    reload(host)
    host._merge_timer = SimpleNamespace(IsRunning=lambda: False)
    reload(host)
    assert calls == ["later", "now"]


def test_an_article_deleted_between_two_steps_does_not_come_back(monkeypatch):
    # The page was read before the user deleted it.
    _captured, host, page = _host_with_new_articles(monkeypatch)
    host._quick_merge_articles(page, 1, "all")
    assert host.merge_pauses
    host.merge_pauses.clear()

    deleted = host.current_articles[1]
    assert deleted in page
    mainframe.MainFrame._remove_article_from_current_list(host, 1)
    host._on_merge_timer(None)

    _assert_rows_match_the_view(host)
    assert host.current_articles == [a for a in page if a is not deleted]


@pytest.mark.parametrize("only_one", [False, True])
def test_a_page_read_before_a_deletion_does_not_bring_the_article_back(monkeypatch, only_one):
    # A deletion waits for the writes of a refresh, so a page is often read first.
    _captured, host, page = _host_with_new_articles(monkeypatch)
    if only_one:
        host.current_articles = host.current_articles[:1]
        host._base_articles = list(host.current_articles)
        host.list_ctrl.rows = host.list_ctrl.rows[:1]
    old_page = list(host.current_articles)
    deleted = old_page[0]
    host._populate_articles = lambda articles, *_args: pytest.fail(f"back again: {articles}")

    mainframe.MainFrame._remove_article_from_current_list(host, 0)
    host._quick_merge_articles(old_page, 1, "all")

    assert deleted not in host.current_articles
    assert deleted not in host._base_articles
    assert deleted.title not in host.list_ctrl.titles()


def _merge_host_mid_render(monkeypatch):
    """A _MergeHost whose 4-row page is still being appended in batches."""
    captured = _install_capturing_call_after(monkeypatch)
    host = _MergeHost()
    host._render_first_chunk = 1
    host._render_batch_size = 1
    old = [_make_article(i) for i in range(4)]
    for timestamp, article in zip((4, 3, 2, 1), old):
        article.timestamp = timestamp
    host._base_articles = list(old)
    host.current_articles = list(old)
    host._render_articles_list(host.current_articles)
    host._add_loading_more_placeholder()
    host.list_ctrl.delete_all_calls = 0
    assert host._article_render_inflight is True
    return captured, host, old


def test_quick_merge_waits_for_inflight_render_instead_of_restarting_it(monkeypatch):
    # Startup freeze: refresh top-ups arrived while the first 400-row render
    # was still batching, took the full path and restarted it from row 0, over
    # and over. The merge must wait and then apply incrementally.
    captured, host, old = _merge_host_mid_render(monkeypatch)
    fresh = _make_article(9)
    fresh.timestamp = 5

    host._quick_merge_articles([fresh, *old[:3]], 1, "all")

    assert host.list_ctrl.delete_all_calls == 0
    assert host.list_ctrl.titles() == [old[0].title, host._load_more_label]
    # Only the next batch is queued. A merge that polls fills the pauses
    # between the batches, in which keys and NVDA get their turn.
    assert len(captured) == 1

    _drain(captured)

    assert host._article_render_inflight is False
    assert host.list_ctrl.delete_all_calls == 0
    assert host.list_ctrl.titles() == [
        fresh.title, *(a.title for a in old[:3]), host._load_more_label
    ]


def test_deferred_quick_merge_is_dropped_by_a_newer_request(monkeypatch):
    # The newer request fetches the latest rows itself, so the deferred page
    # must neither apply nor keep re-queueing (_drain guards a runaway).
    captured, host, old = _merge_host_mid_render(monkeypatch)
    fresh = _make_article(9)
    fresh.timestamp = 5

    host._quick_merge_articles([fresh, *old[:3]], 1, "all")
    host.current_request_id = 2
    _drain(captured)

    assert host.list_ctrl.titles() == [*(a.title for a in old), host._load_more_label]


def _rendered_host(monkeypatch, *, focus_list=False, remembered_id=None):
    captured = _install_capturing_call_after(monkeypatch)
    host = _RenderHost(first_chunk=2, batch_size=2)
    host.selected_article_id = remembered_id
    if focus_list:
        host.focus_window = host.list_ctrl
    host._render_articles_list([_make_article(i) for i in range(5)])
    _drain(captured)
    return host


def test_render_gives_an_unfocused_list_a_focused_first_row_without_selecting(monkeypatch):
    # Tab into a fresh list said only "list": no row had the focused state.
    # It is set while the list is NOT focused, so it fires no event and the
    # listview announces the row itself on entry. Never selected: selecting
    # loads the article.
    host = _rendered_host(monkeypatch)

    assert (host.list_ctrl.focused, host.list_ctrl.selected) == (0, -1)
    assert all(not (mask & mainframe.wx.LIST_STATE_SELECTED) for _i, _s, mask in host.list_ctrl.state_calls)


def test_render_leaves_row_focus_alone_while_the_list_has_keyboard_focus(monkeypatch):
    # Focusing row 0 then would make NVDA read it during a background rebuild.
    host = _rendered_host(monkeypatch, focus_list=True)

    assert host.list_ctrl.state_calls == []


def test_render_leaves_row_focus_to_the_restore_of_a_remembered_article(monkeypatch):
    # Mid-rebuild the pending restore focuses the user's article; row 0 first
    # would be read before it.
    host = _rendered_host(monkeypatch, remembered_id="feed-1:article-3")

    assert host.list_ctrl.state_calls == []


def test_placeholder_focus_is_no_command_target_or_merge_anchor(monkeypatch):
    host = _rendered_host(monkeypatch)

    assert host._user_focused_row() == mainframe.wx.NOT_FOUND
    assert host._get_selected_article_index() == mainframe.wx.NOT_FOUND
    host.focus_window = host.list_ctrl  # the user tabbed in: now it is theirs
    assert host._user_focused_row() == 0
    assert host._get_selected_article_index() == 0


def test_incremental_merge_returns_the_placeholder_focus_to_the_newest_row(monkeypatch):
    # Rows inserted above shift the native focus down; Tab must still land on
    # the newest article, not on the old first row.
    captured = _install_capturing_call_after(monkeypatch)
    host = _MergeHost()
    old = [_make_article(i) for i in range(4)]
    for timestamp, article in zip((4, 3, 2, 1), old):
        article.timestamp = timestamp
    host._base_articles = list(old)
    host.current_articles = list(old)
    host._render_articles_list(host.current_articles)
    host._add_loading_more_placeholder()
    _drain(captured)
    assert (host.list_ctrl.focused, host.list_ctrl.selected) == (0, -1)
    fresh = _make_article(9)
    fresh.timestamp = 5

    host._quick_merge_articles([fresh, *old[:3]], 1, "all")

    assert host.list_ctrl.titles()[0] == fresh.title
    assert (host.list_ctrl.focused, host.list_ctrl.selected) == (0, -1)


class _FocusedChildWindow:
    """The generic ListCtrl (GTK/macOS) keeps keyboard focus on an inner window."""

    def __init__(self, parent):
        self._parent = parent

    def GetParent(self):
        return self._parent


def test_focus_on_the_generic_lists_inner_window_counts_as_list_focus(monkeypatch):
    host = _rendered_host(monkeypatch)
    assert (host.list_ctrl.focused, host.list_ctrl.selected) == (0, -1)

    host.focus_window = _FocusedChildWindow(host.list_ctrl)
    assert host._user_focused_row() == 0
    calls_before = list(host.list_ctrl.state_calls)
    host._render_articles_list([_make_article(i) for i in range(3)])
    assert host.list_ctrl.state_calls == calls_before
    assert host.list_ctrl.focused == -1


class _SearchMergeHost(_MergeHost):
    """Search is active, so every merge takes the full path; restores are real."""

    def __init__(self):
        super().__init__()
        self._search_query = ""
        self.restores = []

    def _is_search_active(self):
        return True

    def _filter_articles(self, articles, _query):
        return list(articles)

    def SetStatusText(self, *_args):
        return None

    def _restore_list_view(self, focused_id, top_id, selected_id=None):
        self.restores.append((focused_id, top_id, selected_id))
        mainframe.MainFrame._restore_list_view(self, focused_id, top_id, selected_id)


def _host_with_placeholder_focus(monkeypatch, host_cls):
    captured = _install_capturing_call_after(monkeypatch)
    host = host_cls()
    old = [_make_article(i) for i in range(4)]
    for timestamp, article in zip((4, 3, 2, 1), old):
        article.timestamp = timestamp
    host._base_articles = list(old)
    host.current_articles = list(old)
    host._render_articles_list(host.current_articles)
    _drain(captured)
    assert (host.list_ctrl.focused, host.list_ctrl.selected) == (0, -1)
    return captured, host, old


def test_full_path_merge_does_not_anchor_the_placeholder_focus(monkeypatch):
    # Anchoring it restored focus (and the scroll top) to the old first row,
    # now below the new one.
    captured, host, old = _host_with_placeholder_focus(monkeypatch, _SearchMergeHost)
    fresh = _make_article(9)
    fresh.timestamp = 5

    host._quick_merge_articles([fresh, *old[:3]], 1, "all")
    _drain(captured)

    assert host.restores == [(None, None, None)]
    assert host.list_ctrl.titles()[0] == fresh.title
    assert (host.list_ctrl.focused, host.list_ctrl.selected) == (0, -1)


def test_captured_view_state_ignores_the_placeholder_focus(monkeypatch):
    _captured, host, _old = _host_with_placeholder_focus(monkeypatch, _MergeHost)
    host._capture_list_view_state = mainframe.MainFrame._capture_list_view_state.__get__(host)

    assert host._capture_list_view_state() == (None, None, None, False)


class _ViewChangeHost(_MergeHost):
    """Sort/media-filter change that drops the selected article from the view."""

    _restore_list_view = mainframe.MainFrame._restore_list_view
    _capture_list_view_state = mainframe.MainFrame._capture_list_view_state
    _refresh_articles_for_sort_change = mainframe.MainFrame._refresh_articles_for_sort_change

    def __init__(self):
        super().__init__()
        self.hidden_id = None
        self.content_ctrl = SimpleNamespace(SetValue=lambda _value: None)

    def _get_base_articles_for_current_view(self):
        return list(self._base_articles)

    def _sort_articles_for_display(self, articles):
        kept = [a for a in articles if a.cache_id != self.hidden_id]
        return super()._sort_articles_for_display(kept)

    def _should_show_load_more_placeholder(self, _base_count=None):
        return False

    def _invalidate_reader_text_tracking(self):
        return None


def test_view_change_that_drops_the_selected_article_leaves_a_focused_row(monkeypatch):
    # The render runs while the old article id is still remembered, then the
    # id is dropped and the restore finds nothing: the list was left with no
    # focused row and Tab said only "list" again.
    captured, host, old = _host_with_placeholder_focus(monkeypatch, _ViewChangeHost)
    state = mainframe.wx.LIST_STATE_FOCUSED | mainframe.wx.LIST_STATE_SELECTED
    host.list_ctrl.SetItemState(2, state, state)
    host.selected_article_id = old[2].cache_id
    host.hidden_id = old[2].cache_id

    host._refresh_articles_for_sort_change()
    _drain(captured)

    assert host.selected_article_id is None
    assert old[2].title not in host.list_ctrl.titles()
    assert (host.list_ctrl.focused, host.list_ctrl.selected) == (0, -1)


def test_article_list_has_no_focus_time_handler():
    # Python in the list's EVT_SET_FOCUS runs between user32's list focus event
    # and the listview's item focus event; NVDA then read the row twice.
    import inspect

    source = inspect.getsource(mainframe.MainFrame.init_ui)
    assert "self.list_ctrl.Bind(wx.EVT_SET_FOCUS" not in source


# --- Column layout (article list columns) ----------------------------------------------


def test_render_honors_a_custom_global_column_layout(monkeypatch):
    """Hiding Media and moving Feed ahead of Author must move the actual cells,
    not just the headers: a stale key->index map would write Author's text into
    whatever column now sits at index 1."""
    captured = _install_capturing_call_after(monkeypatch)
    feed_map = {"feed-1": _FakeFeed("My Feed")}
    layout = article_columns.set_visible(
        article_columns.move_key(article_columns.default_layout(), "feed", -3),
        "media",
        False,
    )
    host = _RenderHost(first_chunk=10, batch_size=10, feed_map=feed_map, columns=layout)
    article = _make_article(0)

    host._render_articles_list([article])
    _drain(captured)

    assert host.list_ctrl.columns == ["Title", "Feed", "Author", "Date", "Description", "Status"]
    row = host.list_ctrl.rows[0]
    assert row[0] == article.title
    assert row[1] == "My Feed"
    assert row[2] == article.author
    # The hidden Media column has no index at all -- nothing may be written past
    # the last real column.
    assert host._col("media") is None
    assert max(row.keys()) == len(host.list_ctrl.columns) - 1


def test_render_applies_per_feed_override_and_reverts_for_mixed_views(monkeypatch):
    """A single-feed view uses that feed's override; a category/All view (whose
    id is not a feed) falls back to the global layout."""
    captured = _install_capturing_call_after(monkeypatch)
    feed_map = {"feed-1": _FakeFeed("My Feed")}
    host = _RenderHost(first_chunk=10, batch_size=10, feed_map=feed_map)

    feed_layout = article_columns.set_visible(article_columns.default_layout(), "media", False)
    monkeypatch.setattr(
        host, "_feed_column_override",
        lambda view_id: feed_layout if view_id == "feed-1" else None,
    )

    host.current_feed_id = "feed-1"
    host._render_articles_list([_make_article(0)])
    _drain(captured)
    assert "Media" not in host.list_ctrl.columns

    host.current_feed_id = "all"
    host._render_articles_list([_make_article(1)])
    _drain(captured)
    assert "Media" in host.list_ctrl.columns


def test_render_does_not_open_the_database(monkeypatch, tmp_path):
    """Opening it on the UI thread took hundreds of milliseconds while feeds refresh."""
    captured = _install_capturing_call_after(monkeypatch)
    monkeypatch.setattr(db, "DB_FILE", str(tmp_path / "rss.db"))
    db.init_db()
    playback_state.upsert_playback_state("article:article-0", 5_000, duration_ms=60_000)
    connections = []
    real_get_connection = db.get_connection

    def counting_get_connection():
        connections.append(1)
        return real_get_connection()

    monkeypatch.setattr(db, "get_connection", counting_get_connection)
    monkeypatch.setattr(playback_state, "get_connection", counting_get_connection)

    host = _RenderHost(first_chunk=10, batch_size=10, feed_map={"feed-1": _FakeFeed("My Feed")})
    host._refresh_playback_states_cache = (
        lambda: mainframe.MainFrame._refresh_playback_states_cache(host)
    )
    host.current_feed_id = "feed-1"
    host._feed_column_override("feed-1")  # what the loader thread does for each view
    host._render_articles_list([_make_article(0)])
    assert host._playback_states_cache["article:article-0"].position_ms == 5_000
    connections.clear()

    host._render_articles_list([_make_article(0)])
    _drain(captured)
    assert connections == []

    # A saved position still shows at the next render.
    playback_state.upsert_playback_state("article:article-0", 9_000, duration_ms=60_000)
    host._render_articles_list([_make_article(0)])
    assert host._playback_states_cache["article:article-0"].position_ms == 9_000


def test_feed_properties_change_the_columns_at_once(monkeypatch):
    captured = _install_capturing_call_after(monkeypatch)
    host = _RenderHost(first_chunk=10, batch_size=10, feed_map={"feed-1": _FakeFeed("My Feed")})
    host.current_feed_id = "feed-1"
    host.current_articles = [_make_article(0)]
    settings = {}
    monkeypatch.setattr(db, "get_feed_settings", lambda _feed_id, **_kwargs: settings)
    host._render_articles_list(host.current_articles)
    assert "Media" in host.list_ctrl.columns

    # The dialog saves the feed's own layout and then calls this.
    settings["columns"] = article_columns.set_visible(article_columns.default_layout(), "media", False)
    mainframe.MainFrame._refresh_article_columns(host)
    _drain(captured)
    assert "Media" not in host.list_ctrl.columns
    assert host.list_ctrl.titles() == ["Title 0"]


def test_columns_of_a_feed_come_back_after_a_failed_read(monkeypatch, tmp_path):
    monkeypatch.setattr(db, "DB_FILE", str(tmp_path / "rss.db"))
    db.init_db()
    conn = db.get_connection()
    conn.execute("INSERT INTO feeds (id, url, title) VALUES ('feed-1', 'https://example.com', 'F')")
    conn.commit()
    conn.close()
    own_layout = article_columns.set_visible(article_columns.default_layout(), "media", False)
    db.set_feed_settings("feed-1", {"columns": own_layout})
    host = _RenderHost(feed_map={"feed-1": _FakeFeed("My Feed")})

    class _LockedDatabase:
        def cursor(self):
            raise sqlite3.OperationalError("database is locked")

        def close(self):
            pass

    with monkeypatch.context() as locked:
        locked.setattr(db, "get_connection", _LockedDatabase)
        assert host._feed_column_override("feed-1") is None
    assert host._feed_column_override("feed-1") == own_layout


@pytest.mark.parametrize("ending", ["short view", "empty view", "view left"])
def test_what_waits_for_a_render_runs_once_however_it_ends(monkeypatch, ending):
    # Nothing polls for the end of a render, so every way out of it must release
    # a waiting focus restore or merge.
    captured = _install_capturing_call_after(monkeypatch)
    host = _RenderHost(first_chunk=2, batch_size=2)
    host._render_articles_list([_make_article(i) for i in range(5)])
    ran = []
    assert host._defer_restore_during_render(lambda: ran.append(1)) is True

    if ending == "view left":  # _select_view clears the list without a render
        host.current_feed_id = "feed-9"
        host.list_ctrl.DeleteAllItems()
    else:
        host._render_articles_list([_make_article(9)] if ending == "short view" else [])
    assert ran == []  # the caller still has to add its "Load more" row
    _drain(captured)
    assert ran == [1]

    host._render_articles_list([_make_article(9)])
    _drain(captured)
    assert ran == [1]


def test_repeat_render_does_not_rebuild_unchanged_columns(monkeypatch):
    """Column rebuilds clear the list, so the throttled mid-refresh reload path
    must not pay for one on every cycle."""
    captured = _install_capturing_call_after(monkeypatch)
    host = _RenderHost(first_chunk=10, batch_size=10, feed_map={"feed-1": _FakeFeed("My Feed")})

    assert host._apply_column_layout(host._resolve_column_layout(None)) is False
    before = list(host.list_ctrl.columns)
    host._render_articles_list([_make_article(0)])
    _drain(captured)
    assert host.list_ctrl.columns == before


def test_placeholder_rows_clear_cells_under_a_custom_layout(monkeypatch):
    """'No articles found.' must own column 0 whatever the layout, with no stale
    text in the remaining columns."""
    captured = _install_capturing_call_after(monkeypatch)
    layout = article_columns.set_visible(article_columns.default_layout(), "media", False)
    host = _RenderHost(first_chunk=10, batch_size=10, columns=layout)

    host._render_articles_list([])
    _drain(captured)
    assert host.list_ctrl.rows[0][0] == "No articles found."

    host._add_loading_more_placeholder()
    row = host.list_ctrl.rows[-1]
    assert row[0] == host._load_more_label
    assert all(row[i] == "" for i in range(1, len(host.list_ctrl.columns)))
