# Copyright (c) serrebidev and contributors
# This file is part of BlindRSS
# SPDX-License-Identifier: MIT

"""Notifying about an article title at most once.

Notifications go out per feed during a refresh, so two subscriptions carrying
the same story each announced it, and the per-refresh guard (`notified`) is
rebuilt every run, so a re-reported entry was announced again later. With
`notify_new_articles_once` on, the record is keyed by normalized title, seeded
from a persisted history and written back, capped at NOTIFIED_HISTORY_LIMIT.
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import gui.mainframe as mainframe
from gui.mainframe import NotifiedArticles


class _FakeConfig:
    """ConfigManager stand-in that counts writes, as set() persists at once."""

    def __init__(self, values=None):
        self.values = dict(values or {})
        self.writes = 0

    def get(self, key, default=None):
        return self.values.get(key, default)

    def set(self, key, value):
        self.values[key] = value
        self.writes += 1


class _Host:
    _notify_new_articles_once = mainframe.MainFrame._notify_new_articles_once
    _new_notified_articles = mainframe.MainFrame._new_notified_articles
    _persist_notified_articles = mainframe.MainFrame._persist_notified_articles

    def __init__(self, values=None):
        self.config_manager = _FakeConfig(values)


class _Article:
    """Article object, as _load_recent_notification_items iterates those."""

    def __init__(self, article_id, title):
        self.id = article_id
        self.title = title


def _history(host):
    return host.config_manager.get("notified_article_fingerprints", [])


# --- the case this exists for ----------------------------------------------


def test_same_title_from_two_feeds_is_announced_once():
    notified = NotifiedArticles(by_title=True)
    from_feed_a = {"id": "feed-a:1", "title": "New braille display announced"}
    from_feed_b = {"id": "feed-b:9", "title": "New braille display announced"}
    assert from_feed_a not in notified
    notified.add(from_feed_a)
    # Different feed, different id, same story.
    assert from_feed_b in notified


def test_titles_match_despite_case_and_whitespace():
    notified = NotifiedArticles(by_title=True)
    notified.add({"id": "a", "title": "  New   Braille Display "})
    assert {"id": "b", "title": "new braille display"} in notified


def test_different_titles_are_independent():
    notified = NotifiedArticles(by_title=True)
    notified.add({"id": "a", "title": "First story"})
    assert {"id": "b", "title": "Second story"} not in notified


def test_article_objects_and_dicts_fingerprint_alike():
    # The two notification paths iterate different shapes.
    notified = NotifiedArticles(by_title=True)
    as_dict = {"id": "a", "title": "Shared headline"}
    as_object = _Article("b", "Shared headline")
    assert notified.fingerprint(as_dict) == notified.fingerprint(as_object)


def test_untitled_articles_fall_back_to_the_id():
    notified = NotifiedArticles(by_title=True)
    notified.add({"id": "x1", "title": ""})
    # Same id: still the same article.
    assert {"id": "x1", "title": ""} in notified
    # Different id and no title: must not be silenced by the first one.
    assert {"id": "x2", "title": ""} not in notified


def test_an_item_with_neither_title_nor_id_is_never_silenced():
    notified = NotifiedArticles(by_title=True)
    blank = {"id": "", "title": ""}
    notified.add(blank)
    assert blank not in notified
    assert len(notified) == 0


# --- the off state must not change behaviour -------------------------------


def test_off_keys_by_id_not_title():
    # The option off must behave exactly like the id-keyed per-refresh set it
    # replaced: two feeds carrying one story still notify once each.
    notified = NotifiedArticles()
    notified.add({"id": "feed-a:1", "title": "New braille display announced"})
    assert {"id": "feed-b:9", "title": "New braille display announced"} not in notified


def test_off_still_dedupes_the_same_id():
    notified = NotifiedArticles()
    notified.add({"id": "feed-a:1", "title": "Story"})
    assert {"id": "feed-a:1", "title": "Story"} in notified


def test_off_ignores_the_title_entirely():
    notified = NotifiedArticles()
    notified.add({"id": "same", "title": "One title"})
    # Same id, different title: still the same article by id.
    assert {"id": "same", "title": "Totally different title"} in notified


def test_the_frame_builds_an_id_keyed_record_when_off():
    host = _Host()
    notified = host._new_notified_articles()
    assert notified.by_title is False
    assert notified.persistent is False


def test_the_frame_builds_a_title_keyed_record_when_on():
    host = _Host({"notify_new_articles_once": True})
    notified = host._new_notified_articles()
    assert notified.by_title is True
    assert notified.persistent is True


def test_resolved_id_overrides_the_items_own_id():
    # _load_recent_notification_items resolves the id through
    # _article_cache_id before fingerprinting.
    notified = NotifiedArticles()
    notified.add({"id": "", "title": ""}, article_id="cache-id-7")
    assert notified.fingerprint({"id": "", "title": ""}, "cache-id-7") != ""
    assert notified.has_fingerprint(notified.fingerprint({}, "cache-id-7"))


# --- the record ------------------------------------------------------------


def test_fingerprints_are_hashed_not_verbatim():
    notified = NotifiedArticles(persistent=True, by_title=True)
    notified.add({"id": "a", "title": "A very distinctive headline"})
    pending = notified.take_pending()
    assert pending and all("distinctive" not in fp for fp in pending)
    assert all(len(fp) == 16 for fp in pending)


def test_take_pending_empties_the_batch():
    notified = NotifiedArticles(persistent=True)
    notified.add({"id": "a", "title": "Story"})
    assert notified.take_pending() != []
    assert notified.take_pending() == []


def test_nothing_is_pending_when_not_persistent():
    notified = NotifiedArticles(persistent=False)
    notified.add({"id": "a", "title": "Story"})
    assert notified.take_pending() == []


def test_seeded_fingerprints_are_already_known():
    fp = NotifiedArticles(by_title=True).fingerprint({"id": "a", "title": "Story"})
    notified = NotifiedArticles(seed=[fp], persistent=True, by_title=True)
    assert {"id": "zzz", "title": "Story"} in notified
    notified.add({"id": "a", "title": "Story"})
    assert notified.take_pending() == []


# --- wiring on the frame ----------------------------------------------------


def test_disabled_keeps_the_guard_per_refresh():
    host = _Host()
    first = host._new_notified_articles()
    first.add({"id": "a", "title": "Story"})
    host._persist_notified_articles(first)
    assert host.config_manager.writes == 0
    assert {"id": "a", "title": "Story"} not in host._new_notified_articles()


def test_enabled_remembers_across_refreshes():
    host = _Host({"notify_new_articles_once": True})
    first = host._new_notified_articles()
    first.add({"id": "a", "title": "Story"})
    host._persist_notified_articles(first)
    # Next refresh, other feed, same story.
    assert {"id": "other-feed:7", "title": "Story"} in host._new_notified_articles()


def test_enabled_writes_config_once_per_batch():
    host = _Host({"notify_new_articles_once": True})
    notified = host._new_notified_articles()
    for n in range(3):
        notified.add({"id": str(n), "title": f"Story {n}"})
    host._persist_notified_articles(notified)
    assert host.config_manager.writes == 1


def test_persisting_an_empty_batch_writes_nothing():
    host = _Host({"notify_new_articles_once": True})
    host._persist_notified_articles(host._new_notified_articles())
    assert host.config_manager.writes == 0


def test_history_is_capped_and_pruned_oldest_first():
    limit = mainframe.NOTIFIED_HISTORY_LIMIT
    old = [f"{i:016x}" for i in range(limit)]
    host = _Host(
        {"notify_new_articles_once": True, "notified_article_fingerprints": list(old)}
    )
    newcomer = {"id": "new", "title": "Brand new story"}
    notified = host._new_notified_articles()
    notified.add(newcomer)
    host._persist_notified_articles(notified)

    history = _history(host)
    assert len(history) == limit
    assert history[-1] == NotifiedArticles(by_title=True).fingerprint(newcomer)
    assert old[0] not in history
    assert old[-1] in history


def test_existing_history_is_not_duplicated():
    fp = NotifiedArticles(by_title=True).fingerprint({"id": "a", "title": "Story"})
    host = _Host(
        {"notify_new_articles_once": True, "notified_article_fingerprints": [fp]}
    )
    notified = host._new_notified_articles()
    notified.add({"id": "a", "title": "Story"})
    host._persist_notified_articles(notified)
    assert _history(host).count(fp) == 1


def test_corrupt_history_does_not_break_a_refresh():
    expected = [NotifiedArticles(by_title=True).fingerprint({"id": "a", "title": "Story"})]
    for junk in ("not-a-list", 42, {"a": 1}, None):
        host = _Host(
            {"notify_new_articles_once": True, "notified_article_fingerprints": junk}
        )
        notified = host._new_notified_articles()
        notified.add({"id": "a", "title": "Story"})
        host._persist_notified_articles(notified)
        assert _history(host) == expected


def test_persist_tolerates_a_plain_set():
    # Defensive: a caller still passing the old set must not raise.
    host = _Host({"notify_new_articles_once": True})
    host._persist_notified_articles(set())
    assert host.config_manager.writes == 0


def test_default_config_ships_the_option_off():
    import core.config as config

    assert config.DEFAULT_CONFIG["notify_new_articles_once"] is False
    assert config.DEFAULT_CONFIG["notified_article_fingerprints"] == []


def test_refresh_threads_use_the_record_not_a_bare_set():
    import inspect

    checked = 0
    for name in ("_refresh_single_feed_thread", "_refresh_feeds_thread", "_run_refresh"):
        fn = getattr(mainframe.MainFrame, name, None)
        if fn is None:
            continue
        src = inspect.getsource(fn)
        if "notified" not in src:
            continue
        assert "notified = set()" not in src
        assert "_new_notified_articles()" in src
        checked += 1
    assert checked, "no refresh thread builds the notified-article record"
