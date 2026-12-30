# Copyright (c) serrebidev and contributors
# This file is part of BlindRSS
# SPDX-License-Identifier: MIT

import sqlite3
from types import SimpleNamespace

from core import db
from gui import mainframe


class _Config:
    def __init__(self, show_image_alt=False):
        self.show_image_alt = show_image_alt

    def get(self, key, default=None):
        if key == "show_image_alt":
            return self.show_image_alt
        return default


class _Host:
    _images_enabled_global = mainframe.MainFrame._images_enabled_global
    _show_images_for_feed = mainframe.MainFrame._show_images_for_feed
    _warm_show_images = mainframe.MainFrame._warm_show_images
    on_set_feed_images = mainframe.MainFrame.on_set_feed_images

    def __init__(self):
        self.config_manager = _Config()
        self._feed_show_images_cache = {}
        self.current_articles = []
        self.list_ctrl = SimpleNamespace(GetFirstSelected=lambda: -1)


def test_feed_image_override_is_cached_across_article_navigation(monkeypatch):
    calls = []
    monkeypatch.setattr(
        db,
        "get_feed_show_images",
        lambda feed_id: calls.append(feed_id) or True,
    )
    host = _Host()

    assert host._show_images_for_feed("feed-1") is True
    assert host._show_images_for_feed("feed-1") is True
    assert calls == ["feed-1"]


def test_inherited_feed_image_setting_stays_dynamic_without_requery(monkeypatch):
    calls = []
    monkeypatch.setattr(
        db,
        "get_feed_show_images",
        lambda feed_id: calls.append(feed_id) or None,
    )
    host = _Host()

    assert host._show_images_for_feed("feed-1") is False
    host.config_manager.show_image_alt = True
    assert host._show_images_for_feed("feed-1") is True
    assert calls == ["feed-1"]


def test_loader_reads_the_image_overrides_of_a_page_at_once(monkeypatch, tmp_path):
    monkeypatch.setattr(db, "DB_FILE", str(tmp_path / "rss.db"))
    db.init_db()
    conn = db.get_connection()
    conn.executemany(
        "INSERT INTO feeds (id, url, title) VALUES (?, ?, 'F')",
        [("feed-1", "https://example.com/1"), ("feed-2", "https://example.com/2")],
    )
    conn.commit()
    conn.close()
    db.set_feed_show_images("feed-1", True)
    opened = []
    get_connection = db.get_connection
    monkeypatch.setattr(db, "get_connection", lambda: opened.append(1) or get_connection())
    host = _Host()
    page = [SimpleNamespace(feed_id=f) for f in ("feed-1", "feed-2", "feed-of-a-server", "feed-1")]

    host._warm_show_images(page)
    host._warm_show_images(page)
    assert [host._show_images_for_feed(a.feed_id) for a in page] == [True, False, False, True]
    assert len(opened) == 1


def test_a_failed_read_of_the_image_overrides_is_not_remembered(monkeypatch):
    def locked():
        raise sqlite3.OperationalError("database is locked")

    monkeypatch.setattr(db, "get_all_feed_show_images", locked)
    host = _Host()

    host._warm_show_images([SimpleNamespace(feed_id="feed-1")])
    assert host._feed_show_images_cache == {}


def test_setting_feed_image_override_refreshes_cached_value(monkeypatch):
    writes = []
    monkeypatch.setattr(
        db,
        "set_feed_show_images",
        lambda feed_id, value: writes.append((feed_id, value)) or True,
    )
    host = _Host()
    host._feed_show_images_cache["feed-1"] = False

    host.on_set_feed_images("feed-1", True)

    assert writes == [("feed-1", True)]
    assert host._feed_show_images_cache["feed-1"] is True
