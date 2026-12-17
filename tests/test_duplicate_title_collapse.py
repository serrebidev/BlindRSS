# Copyright (c) serrebidev and contributors
# This file is part of BlindRSS
# SPDX-License-Identifier: MIT

"""Collapsing repeated article titles down to one row.

Feeds republish, two subscriptions carry the same story, and some providers
return one entry under several ids, so the same headline can fill consecutive
rows. `collapse_duplicate_titles` keeps one row per title: the newest by
timestamp, tie-broken by cache id.

These tests bind the real filter onto a lightweight host (the pattern from
tests/test_article_read_filter_staleness.py) so no wx.App is needed.
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import gui.mainframe as mainframe


class _FakeConfig:
    def __init__(self, values=None):
        self.values = dict(values or {})

    def get(self, key, default=None):
        return self.values.get(key, default)


class _Article:
    def __init__(self, article_id, title, timestamp=0.0, is_read=False):
        self.id = article_id
        self.title = title
        self.timestamp = timestamp
        self.is_read = is_read

    def __repr__(self):
        return f"<{self.id}:{self.title}@{self.timestamp}>"


class _Host:
    """Minimal stand-in carrying only what the filter touches."""

    def __init__(self, enabled=False):
        # enabled=None omits the key entirely, to cover a config predating it.
        self.config_manager = _FakeConfig(
            {} if enabled is None else {"collapse_duplicate_titles": enabled}
        )

    _duplicate_title_key = mainframe.MainFrame.__dict__["_duplicate_title_key"]
    _apply_duplicate_title_filter = mainframe.MainFrame._apply_duplicate_title_filter

    @staticmethod
    def _article_cache_id(article):
        return getattr(article, "id", "") or ""


def _ids(articles):
    return [a.id for a in articles]


def test_disabled_by_default_keeps_every_row():
    host = _Host(enabled=None)
    items = [_Article("a", "Same"), _Article("b", "Same")]
    assert _ids(host._apply_duplicate_title_filter(items)) == ["a", "b"]


def test_disabled_explicitly_keeps_every_row():
    host = _Host(enabled=False)
    items = [_Article("a", "Same"), _Article("b", "Same")]
    assert _ids(host._apply_duplicate_title_filter(items)) == ["a", "b"]


def test_keeps_newest_of_a_duplicate_group():
    host = _Host(enabled=True)
    items = [
        _Article("old", "Breaking news", timestamp=100.0),
        _Article("new", "Breaking news", timestamp=300.0),
        _Article("mid", "Breaking news", timestamp=200.0),
    ]
    assert _ids(host._apply_duplicate_title_filter(items)) == ["new"]


def test_preserves_input_order_of_survivors():
    host = _Host(enabled=True)
    items = [
        _Article("a1", "Alpha", timestamp=10.0),
        _Article("b1", "Beta", timestamp=50.0),
        _Article("a2", "Alpha", timestamp=90.0),
        _Article("c1", "Gamma", timestamp=20.0),
    ]
    # Alpha collapses to a2, but the surviving rows stay in list order.
    assert _ids(host._apply_duplicate_title_filter(items)) == ["b1", "a2", "c1"]


def test_title_comparison_ignores_case_and_whitespace():
    host = _Host(enabled=True)
    items = [
        _Article("a", "  Breaking   News ", timestamp=10.0),
        _Article("b", "breaking news", timestamp=20.0),
        _Article("c", "BREAKING NEWS", timestamp=5.0),
    ]
    assert _ids(host._apply_duplicate_title_filter(items)) == ["b"]


def test_untitled_articles_are_never_grouped():
    host = _Host(enabled=True)
    items = [
        _Article("a", "", timestamp=10.0),
        _Article("b", None, timestamp=20.0),
        _Article("c", "   ", timestamp=30.0),
    ]
    # Collapsing these would hide every untitled entry behind one row.
    assert _ids(host._apply_duplicate_title_filter(items)) == ["a", "b", "c"]


def test_distinct_titles_are_untouched():
    host = _Host(enabled=True)
    items = [_Article(str(i), f"Story {i}", timestamp=float(i)) for i in range(5)]
    assert _ids(host._apply_duplicate_title_filter(items)) == ["0", "1", "2", "3", "4"]


def test_equal_timestamps_break_the_tie_stably():
    host = _Host(enabled=True)
    first = [_Article("aaa", "Same", timestamp=7.0), _Article("zzz", "Same", timestamp=7.0)]
    # Same group, reversed input: the same row must win both times, or the
    # article would appear to move between rebuilds.
    second = list(reversed(first))
    assert _ids(host._apply_duplicate_title_filter(first)) == ["zzz"]
    assert _ids(host._apply_duplicate_title_filter(second)) == ["zzz"]


def test_read_state_does_not_decide_the_survivor():
    host = _Host(enabled=True)
    items = [
        _Article("unread_old", "Same", timestamp=10.0, is_read=False),
        _Article("read_new", "Same", timestamp=20.0, is_read=True),
    ]
    # Preferring the unread copy would swap the kept row the moment the user
    # reads it, resurfacing the article (issues #35 and #106).
    assert _ids(host._apply_duplicate_title_filter(items)) == ["read_new"]


def test_missing_or_broken_timestamp_is_treated_as_zero():
    host = _Host(enabled=True)

    class _NoStamp:
        id = "bad"
        title = "Same"
        timestamp = None
        is_read = False

    items = [_NoStamp(), _Article("good", "Same", timestamp=1.0)]
    assert _ids(host._apply_duplicate_title_filter(items)) == ["good"]


def test_empty_and_single_item_lists():
    host = _Host(enabled=True)
    assert host._apply_duplicate_title_filter([]) == []
    assert host._apply_duplicate_title_filter(None) == []
    single = [_Article("only", "Same")]
    assert _ids(host._apply_duplicate_title_filter(single)) == ["only"]


def test_filter_is_wired_into_sort_for_display():
    # Guard the wiring, not just the filter: every assignment to
    # current_articles goes through _sort_articles_for_display.
    src = mainframe.MainFrame._sort_articles_for_display.__code__.co_names
    assert "_apply_duplicate_title_filter" in src


def test_default_config_ships_the_key_off():
    import core.config as config

    assert config.DEFAULT_CONFIG["collapse_duplicate_titles"] is False
