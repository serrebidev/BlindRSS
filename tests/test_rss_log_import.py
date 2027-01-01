# Copyright (c) serrebidev and contributors
# This file is part of BlindRSS
# SPDX-License-Identifier: MIT

"""RSS Log capture from OPML imports: local, base (hosted), Miniflux bulk.

Synthetic feeds and stub providers only; no network. This file imports the
full provider stack, so it stays out of the headless CI workflow (see
.github/workflows/python-tests.yml).
"""

import os
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

import pytest  # noqa: E402

import core.db as db_mod  # noqa: E402
from core import rss_log  # noqa: E402
from providers.base import RSSProvider  # noqa: E402
from providers.local import LocalProvider  # noqa: E402
from providers.miniflux import MinifluxProvider  # noqa: E402


@pytest.fixture(autouse=True)
def _isolated_log(tmp_path):
    log = rss_log.RssLog(str(tmp_path / "rss_log.json"))
    rss_log.set_default_log(log)
    yield log
    rss_log.set_default_log(None)


def _write_opml(tmp_path, body):
    path = tmp_path / "feeds.opml"
    path.write_text(
        f'<opml version="1.0"><body>{body}</body></opml>', encoding="utf-8"
    )
    return str(path)


# ── Base (hosted) provider ─────────────────────────────────────────────


class _StubProvider(RSSProvider):
    def __init__(self):
        super().__init__({})
        self.added = []

    def get_name(self):
        return "stub"

    def refresh(self, progress_cb=None, force=False, scheduled=False):
        return True

    def get_feeds(self):
        return []

    def get_articles(self, *args, **kwargs):
        return []

    def mark_read(self, *args, **kwargs):
        return True

    def mark_unread(self, *args, **kwargs):
        return True

    def add_feed(self, url, category=None):
        self.added.append(url)
        if "boom" in url:
            raise RuntimeError(
                f"provider exploded for {url} token=provider-marker"
            )
        return "bad" not in url

    def remove_feed(self, feed_id):
        return True

    def get_categories(self):
        return []

    def add_category(self, title, parent_title=None):
        return True

    def rename_category(self, old_title, new_title):
        return True

    def delete_category(self, title):
        return True


def test_base_import_isolates_failures_and_counts(tmp_path):
    provider = _StubProvider()
    path = _write_opml(tmp_path, """
        <outline text="Good" xmlUrl="https://example.com/good.xml"/>
        <outline text="Rejected" xmlUrl="https://example.com/bad.xml"/>
        <outline text="Exploding" xmlUrl="https://example.com/boom.xml"/>
        <outline text="Also Good" xmlUrl="https://example.com/good2.xml"/>
    """)
    assert provider.import_opml(path) is True
    assert provider.last_import_result == {
        "imported": 2, "failed": 2, "skipped": 0, "bulk": False, "feeds": 4,
    }
    # The exploding feed did not stop the import.
    assert len(provider.added) == 4

    entries = rss_log.load_rss_log(category="import")
    failures = [e for e in entries if e["level"] == "error"]
    assert {e["title"] for e in failures} == {"Rejected", "Exploding"}
    exploding = next(e for e in failures if e["title"] == "Exploding")
    assert "provider exploded" in exploding["message"]
    assert entries[0]["message"].startswith("Import complete: 2 imported, 2 failed")
    raw = open(rss_log.get_default_log().path, encoding="utf-8").read()
    assert "provider-marker" not in raw


def test_base_import_all_failing_returns_false(tmp_path):
    provider = _StubProvider()
    path = _write_opml(
        tmp_path, '<outline text="Bad" xmlUrl="https://example.com/bad.xml"/>'
    )
    assert provider.import_opml(path) is False
    assert provider.last_import_result["imported"] == 0
    assert provider.last_import_result["failed"] == 1


# ── Local provider ─────────────────────────────────────────────────────


@pytest.fixture
def local_provider(tmp_path, monkeypatch):
    monkeypatch.setattr(db_mod, "DB_FILE", str(tmp_path / "rss.db"))
    db_mod.init_db()
    return LocalProvider({})


def test_local_import_mixed_outcomes(tmp_path, local_provider):
    def fake_resolve(url, allow_network=False):
        if "broken" in url:
            raise RuntimeError(
                "cannot resolve https://user:resolve-marker@example.com/x"
                "?token=resolve-token"
            )
        return url

    local_provider._resolve_feed_url = fake_resolve
    path = _write_opml(tmp_path, """
        <outline text="Good One" xmlUrl="https://example.com/one.xml"/>
        <outline text="Broken" xmlUrl="https://example.com/broken.xml"/>
        <outline text="Good One Again" xmlUrl="https://example.com/one.xml"/>
        <outline text="Secret URL"
                 xmlUrl="https://user:url-marker@example.com/two.xml?token=url-token&amp;format=xml"/>
    """)
    assert local_provider.import_opml(path) is True
    assert local_provider.last_import_result == {
        "imported": 2, "failed": 1, "skipped": 1, "bulk": False,
    }
    titles = {f.title for f in local_provider.get_feeds()}
    assert titles == {"Good One", "Secret URL"}

    entries = rss_log.load_rss_log(category="import")
    by_title = {e["title"]: e for e in entries if e["title"]}
    assert by_title["Broken"]["level"] == "error"
    assert by_title["Broken"]["url"] == "https://example.com/broken.xml"
    assert by_title["Good One Again"]["message"] == "Already present; skipped."
    assert entries[0]["message"] == (
        "Import complete: 2 imported, 1 failed, 1 already present."
    )
    raw = open(rss_log.get_default_log().path, encoding="utf-8").read()
    for marker in ("resolve-marker", "resolve-token", "url-marker", "url-token"):
        assert marker not in raw, marker
    # The imported feed's DB row keeps its original URL (existing behavior);
    # only the log is sanitized, and its ordinary param survives there.
    assert "format=xml" in by_title["Secret URL"]["url"]


def test_local_import_whole_file_failure(tmp_path, local_provider):
    path = tmp_path / "empty.opml"
    path.write_text('<opml version="1.0"></opml>', encoding="utf-8")
    assert local_provider.import_opml(str(path)) is False
    assert local_provider.last_import_result["failed"] >= 1
    entries = rss_log.load_rss_log(category="import")
    assert any(e["level"] == "error" for e in entries)


def test_local_import_missing_file_records_failure(tmp_path, local_provider):
    assert local_provider.import_opml(str(tmp_path / "nope.opml")) is False
    entries = rss_log.load_rss_log(category="import")
    assert any(e["level"] == "error" for e in entries)


# ── Miniflux bulk ──────────────────────────────────────────────────────


def _miniflux_provider():
    return MinifluxProvider(
        {"providers": {"miniflux": {"url": "https://miniflux.example",
                                    "api_key": "token"}}}
    )


class _OkResponse:
    status_code = 201

    def raise_for_status(self):
        return None

    def json(self):
        return {"message": "Feeds imported successfully"}


def test_miniflux_bulk_accepted_is_honest(tmp_path, monkeypatch):
    provider = _miniflux_provider()
    monkeypatch.setattr(
        provider._session, "request",
        lambda method, url, **kw: _OkResponse(),
    )
    path = _write_opml(tmp_path, """
        <outline text="One" xmlUrl="https://example.com/1.xml"/>
        <outline text="Two" xmlUrl="https://example.com/2.xml"/>
    """)
    assert provider.import_opml(path) is True
    result = provider.last_import_result
    assert result["bulk"] is True
    assert result["bulk_accepted"] is True
    assert result["imported"] is None  # never fabricated per-feed counts
    assert result["feeds"] == 2
    entries = rss_log.load_rss_log(category="import")
    assert len(entries) == 1
    assert "does not report per-feed" in entries[0]["message"]
    assert entries[0]["level"] == "info"


def test_miniflux_bulk_rejected_is_honest(tmp_path, monkeypatch):
    provider = _miniflux_provider()

    def fake_req(method, path, **kwargs):
        provider._last_request_info = {"ok": False, "status_code": 500}
        return None

    monkeypatch.setattr(provider, "_req", fake_req)
    path = _write_opml(
        tmp_path, '<outline text="One" xmlUrl="https://example.com/1.xml"/>'
    )
    assert provider.import_opml(path) is False
    result = provider.last_import_result
    assert result["bulk_accepted"] is False
    assert result["status_code"] == 500
    entries = rss_log.load_rss_log(category="import")
    assert entries and entries[0]["level"] == "error"
    assert "rejected the bulk OPML import" in entries[0]["message"]


# ── Structured message keys (issue #174) ──────────────────────────────


def test_base_import_entries_carry_msg_keys(tmp_path):
    provider = _StubProvider()
    path = _write_opml(tmp_path, """
        <outline text="Good" xmlUrl="https://example.com/good.xml"/>
        <outline text="Rejected" xmlUrl="https://example.com/bad.xml"/>
    """)
    assert provider.import_opml(path) is True
    entries = rss_log.load_rss_log(category="import")
    summary = entries[0]
    assert summary["msg_key"] == rss_log.MSG_IMPORT_COMPLETE_TOTAL
    assert summary["msg_params"] == {"imported": 1, "failed": 1, "total": 2}
    imported = next(e for e in entries if e["title"] == "Good")
    assert imported["msg_key"] == rss_log.MSG_IMPORTED
    rejected = next(e for e in entries if e["title"] == "Rejected")
    # The stub returns False with no reason: the fallback sentence is a key.
    assert rejected["msg_key"] == rss_log.MSG_PROVIDER_REJECTED


def test_miniflux_bulk_entries_carry_msg_keys(tmp_path, monkeypatch):
    provider = _miniflux_provider()
    monkeypatch.setattr(
        provider._session, "request",
        lambda method, url, **kw: _OkResponse(),
    )
    path = _write_opml(tmp_path, """
        <outline text="One" xmlUrl="https://example.com/1.xml"/>
        <outline text="Two" xmlUrl="https://example.com/2.xml"/>
    """)
    assert provider.import_opml(path) is True
    entries = rss_log.load_rss_log(category="import")
    assert entries[0]["msg_key"] == rss_log.MSG_MINIFLUX_ACCEPTED
    assert entries[0]["msg_params"] == {"count": 2}
