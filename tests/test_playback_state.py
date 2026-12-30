# Copyright (c) serrebidev and contributors
# This file is part of BlindRSS
# SPDX-License-Identifier: MIT

import os
import sqlite3
import tempfile

import pytest

import core.db
from core import playback_state
from providers.local import LocalProvider


def test_playback_state_roundtrip_and_updates():
    with tempfile.TemporaryDirectory() as tmp:
        orig_db_file = core.db.DB_FILE
        core.db.DB_FILE = os.path.join(tmp, "rss.db")
        try:
            core.db.init_db()

            pid = "https://example.com/episode/1"
            assert playback_state.get_playback_state(pid) is None

            playback_state.upsert_playback_state(
                pid,
                12345,
                duration_ms=60000,
                title="Episode 1",
                completed=False,
            )
            st = playback_state.get_playback_state(pid)
            assert st is not None
            assert st.id == pid
            assert st.position_ms == 12345
            assert st.duration_ms == 60000
            assert st.completed is False
            assert st.seek_supported is None
            assert st.title == "Episode 1"

            # duration/title/seek_supported should not be overwritten by None.
            playback_state.upsert_playback_state(pid, 23456, duration_ms=None, title=None, completed=False, seek_supported=None)
            st2 = playback_state.get_playback_state(pid)
            assert st2 is not None
            assert st2.position_ms == 23456
            assert st2.duration_ms == 60000
            assert st2.title == "Episode 1"
            assert st2.seek_supported is None

            playback_state.set_seek_supported(pid, False)
            st3 = playback_state.get_playback_state(pid)
            assert st3 is not None
            assert st3.seek_supported is False

            playback_state.upsert_playback_state(pid, 0, duration_ms=60000, completed=True)
            st4 = playback_state.get_playback_state(pid)
            assert st4 is not None
            assert st4.completed is True
            assert st4.position_ms == 0
        finally:
            core.db.DB_FILE = orig_db_file


def test_get_all_playback_states_returns_every_row():
    with tempfile.TemporaryDirectory() as tmp:
        orig_db_file = core.db.DB_FILE
        core.db.DB_FILE = os.path.join(tmp, "rss.db")
        try:
            core.db.init_db()

            assert playback_state.get_all_playback_states() == {}

            playback_state.upsert_playback_state(
                "article:a1", 5000, duration_ms=60000, title="One"
            )
            playback_state.upsert_playback_state(
                "https://example.com/two.mp3", 0, duration_ms=120000, completed=True, title="Two"
            )

            states = playback_state.get_all_playback_states()
            assert set(states.keys()) == {"article:a1", "https://example.com/two.mp3"}
            assert states["article:a1"].position_ms == 5000
            assert states["article:a1"].duration_ms == 60000
            assert states["https://example.com/two.mp3"].completed is True
        finally:
            core.db.DB_FILE = orig_db_file


def test_get_all_playback_states_reads_the_table_again_only_after_a_write(monkeypatch, tmp_path):
    """The article list asks at every render, and opening the database is slow
    while feeds refresh."""
    monkeypatch.setattr(core.db, "DB_FILE", str(tmp_path / "rss.db"))
    core.db.init_db()
    playback_state.upsert_playback_state("article:a1", 5000)
    opened = []
    monkeypatch.setattr(
        playback_state, "get_connection", lambda: opened.append(1) or core.db.get_connection()
    )

    for _ in range(3):
        states = playback_state.get_all_playback_states()
        assert set(states) == {"article:a1"}
        states["article:playing-now"] = "the window adds live positions to its copy"
    assert len(opened) == 1

    playback_state.upsert_playback_state("article:a1", 9000)
    assert playback_state.get_all_playback_states()["article:a1"].position_ms == 9000
    playback_state.delete_playback_state("article:a1")
    assert playback_state.get_all_playback_states() == {}


def test_get_all_playback_states_reads_another_database_file(monkeypatch, tmp_path):
    monkeypatch.setattr(core.db, "DB_FILE", str(tmp_path / "rss.db"))
    core.db.init_db()
    playback_state.upsert_playback_state("article:a1", 5000)
    assert set(playback_state.get_all_playback_states()) == {"article:a1"}

    monkeypatch.setattr(core.db, "DB_FILE", str(tmp_path / "other.db"))
    core.db.init_db()
    assert playback_state.get_all_playback_states() == {}


@pytest.mark.parametrize(
    "delete",
    [
        lambda: LocalProvider({"providers": {"local": {}}}).remove_feed("feed-1"),
        lambda: core.db.cleanup_old_articles(30),
    ],
    ids=["feed removed", "retention"],
)
def test_get_all_playback_states_forgets_rows_deleted_with_their_articles(
    monkeypatch, tmp_path, delete
):
    # Local article ids come from the feed, so an episode that is added again
    # would show the time listened to before.
    monkeypatch.setattr(core.db, "DB_FILE", str(tmp_path / "rss.db"))
    core.db.init_db()
    conn = core.db.get_connection()
    conn.execute("INSERT INTO feeds (id, url, title) VALUES ('feed-1', 'https://example.com', 'F')")
    conn.execute(
        "INSERT INTO articles (id, feed_id, title, url, date) "
        "VALUES ('a1', 'feed-1', 'Episode', 'https://example.com/a1', '2020-01-01 00:00:00')"
    )
    conn.commit()
    conn.close()
    playback_state.upsert_playback_state("article:a1", 5000)
    assert set(playback_state.get_all_playback_states()) == {"article:a1"}

    delete()
    assert playback_state.get_playback_state("article:a1") is None
    assert playback_state.get_all_playback_states() == {}


def test_get_all_playback_states_does_not_remember_a_failed_read(monkeypatch, tmp_path):
    monkeypatch.setattr(core.db, "DB_FILE", str(tmp_path / "rss.db"))
    core.db.init_db()
    playback_state.upsert_playback_state("article:a1", 5000)

    class _LockedDatabase:
        def cursor(self):
            return self

        def execute(self, *_args):
            raise sqlite3.OperationalError("database is locked")

        def close(self):
            pass

    with monkeypatch.context() as locked:
        locked.setattr(playback_state, "get_connection", _LockedDatabase)
        assert playback_state.get_all_playback_states() == {}
    assert set(playback_state.get_all_playback_states()) == {"article:a1"}
