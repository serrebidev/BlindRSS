# Copyright (c) serrebidev and contributors
# This file is part of BlindRSS
# SPDX-License-Identifier: MIT

"""Persistent RSS Log store (core.rss_log): bounds, coalescing, privacy.

Synthetic data only. This module imports only core.rss_log (stdlib), so it
stays in the headless CI workflow.
"""

import os
import sys
import threading
import time

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

import pytest  # noqa: E402

from core import rss_log  # noqa: E402


@pytest.fixture
def store(tmp_path):
    return rss_log.RssLog(str(tmp_path / "rss_log.json"))


def _entry(store, category="import", level="info", title="Feed", url="https://example.com/f",
           message="Imported.", when=None):
    assert store.record(category, level, title, url, message, when=when)
    return store.entries()


def test_record_load_round_trip_newest_first(store):
    now = time.time()
    _entry(store, title="Old", message="first", when=now - 60)
    _entry(store, title="New", message="second", when=now)
    entries = store.entries()
    assert [e["message"] for e in entries] == ["second", "first"]
    assert entries[0]["category"] == "import"
    assert entries[0]["level"] == "info"
    assert entries[0]["count"] == 1
    # A fresh store over the same file sees the same rows.
    assert rss_log.RssLog(store.path).entries() == entries


def test_missing_and_corrupt_file_are_empty_logs(store):
    assert store.entries() == []
    with open(store.path, "w", encoding="utf-8") as fh:
        fh.write("{not json at all")
    assert store.entries() == []
    # Recording after corruption recovers instead of raising.
    _entry(store, message="after corruption")
    assert len(store.entries()) == 1
    with open(store.path, "w", encoding="utf-8") as fh:
        fh.write('{"entries": {"nope": true}}')
    assert store.entries() == []


def test_bound_keeps_newest_500(store):
    now = time.time()
    batch = [{
        "category": "import", "level": "info", "title": f"F{i}",
        "url": f"https://example.com/{i}", "message": f"entry {i}", "ts": now + i,
    } for i in range(520)]
    store.record_batch(batch, now=now + 520)
    entries = store.entries(now=now + 520)
    assert len(entries) == 500
    assert entries[0]["message"] == "entry 519"
    assert entries[-1]["message"] == "entry 20"


def test_import_batch_failures_survive_the_cap(store):
    """Successes are written before failures+summary, so a huge import's
    failures are still there after pruning to 500."""
    now = time.time()
    batch = [{
        "category": "import", "level": "info", "title": f"F{i}",
        "url": f"https://example.com/{i}", "message": "Imported.", "ts": now,
    } for i in range(600)]
    batch += [{
        "category": "import", "level": "error", "title": "Broken",
        "url": "https://example.com/broken", "message": "nope", "ts": now,
    }]
    batch.append({
        "category": "import", "level": "info", "title": "", "url": "",
        "message": "Import complete: 600 imported, 1 failed", "ts": now,
    })
    store.record_batch(batch, now=now)
    entries = store.entries(now=now)
    assert len(entries) == 500
    assert entries[0]["message"].startswith("Import complete:")
    assert any(e["level"] == "error" and e["title"] == "Broken" for e in entries)


def test_thirty_day_prune_on_load_and_write(store):
    now = time.time()
    _entry(store, message="ancient", when=now - 31 * 86400)
    fresh = rss_log.RssLog(store.path)
    assert fresh.entries(now=now + 3600) == []  # pruned on load
    # Pruned on write too: the old row never comes back.
    fresh.record("import", "info", "T", "", "fresh", when=now + 3600)
    assert [e["message"] for e in fresh.entries(now=now + 3600)] == ["fresh"]


def test_repeated_errors_coalesce_with_count(store):
    now = time.time()
    for i in range(3):
        _entry(store, category="fetch", level="error", title="Dead",
               url="https://example.com/dead", message="HTTP 404", when=now + i)
    entries = store.entries(now=now + 3)
    assert len(entries) == 1
    assert entries[0]["count"] == 3
    assert entries[0]["ts"] == now + 2
    # Info repeats do not coalesce.
    _entry(store, title="A", message="Imported.", when=now + 10)
    _entry(store, title="A", message="Imported.", when=now + 11)
    infos = [e for e in store.entries(now=now + 11) if e["level"] == "info"]
    assert len(infos) == 2


def test_clear_removes_only_the_log(store):
    _entry(store)
    assert store.clear() is True
    assert store.entries() == []
    assert not os.path.exists(store.path)
    assert store.clear() is True  # clearing an absent log is fine


def test_filter_by_category(store):
    _entry(store, category="import", message="imp")
    _entry(store, category="fetch", level="error", message="fetchfail")
    assert len(store.entries()) == 2
    assert [e["message"] for e in store.entries(category="fetch")] == ["fetchfail"]
    assert store.entries(category="full-text") == []
    assert len(store.entries(category="all")) == 2


def test_format_entries_is_linear_text(store):
    now = time.time()
    _entry(store, category="fetch", level="error", title="Dead Feed",
           url="https://example.com/dead", message="HTTP 404", when=now)
    _entry(store, category="fetch", level="error", title="Dead Feed",
           url="https://example.com/dead", message="HTTP 404", when=now + 1)
    text = rss_log.format_entries(store.entries(now=now + 1))
    assert "Dead Feed" in text
    assert "https://example.com/dead" in text
    assert "HTTP 404" in text
    assert "Repeated: 2 times" in text
    assert "Feed error" in text


def test_sanitize_url_strips_secrets_keeps_ordinary_params():
    assert rss_log.sanitize_url(
        "https://user:hunter2@example.com/feed?token=sekret&feed=rss2&format=xml"
    ) == "https://example.com/feed?feed=rss2&format=xml"
    assert rss_log.sanitize_url(
        "https://example.com/f?X-Amz-Signature=abc&X-Goog-Credential=xyz"
        "&api_key=K&expires=999&sig=s&x=1#frag"
    ) == "https://example.com/f?x=1"
    assert rss_log.sanitize_url("https://example.com/f?access_token=a&b=2") == \
        "https://example.com/f?b=2"
    assert rss_log.sanitize_url("") == ""


def test_scrub_text_covers_exception_text():
    out = rss_log.scrub_text(
        "GET failed for https://u:pw@example.com/f?secret=s1&format=xml "
        "token=abc123 password: letmein Bearer eyJhbGciOiJIUzI1NiJ9.x"
    )
    for secret in ("pw@", "s1", "abc123", "letmein", "eyJhbGciOiJIUzI1NiJ9"):
        assert secret not in out, secret
    assert "format=xml" in out
    assert "[redacted]" in out


def test_secrets_never_reach_disk_or_export(store):
    _entry(
        store, category="import", level="error",
        title="Feed token=topsecret-title",
        url="https://user:pw-marker@example.com/f?token=query-marker"
            "&X-Amz-Signature=sig-marker&format=xml",
        message="failed https://user:pw-marker@example.com/f?api_key=key-marker "
                "password=pass-marker",
    )
    raw = open(store.path, encoding="utf-8").read()
    export = rss_log.format_entries(store.entries())
    for marker in ("pw-marker", "query-marker", "sig-marker", "key-marker",
                   "pass-marker", "topsecret-title"):
        assert marker not in raw, marker
        assert marker not in export, marker
    # Ordinary parameters survive.
    assert "format=xml" in raw


def test_field_lengths_are_capped(store):
    _entry(store, title="T" * 500, url="https://example.com/" + "a" * 2000,
           message="m" * 5000)
    entry = store.entries()[0]
    assert len(entry["title"]) <= rss_log.MAX_TITLE_LEN
    assert len(entry["url"]) <= rss_log.MAX_URL_LEN
    assert len(entry["message"]) <= rss_log.MAX_MESSAGE_LEN


def test_recording_never_raises_on_bad_path(tmp_path):
    bad = rss_log.RssLog(str(tmp_path))  # path is a directory
    assert bad.record("import", "error", "T", "https://x/f", "boom") is False
    assert bad.entries() == []


def test_thread_safety_smoke(store):
    errors = []

    def worker(worker_id):
        try:
            for i in range(25):
                store.record("fetch", "info", "T", "",
                             f"w{worker_id}-{i}", when=time.time())
        except Exception as exc:  # pragma: no cover - failure path
            errors.append(exc)

    threads = [threading.Thread(target=worker, args=(n,)) for n in range(8)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=30)
    assert errors == []
    assert len(store.entries()) == 200


def test_default_log_seam(tmp_path):
    log = rss_log.RssLog(str(tmp_path / "rss_log.json"))
    rss_log.set_default_log(log)
    try:
        assert rss_log.record_rss_log("import", "error", "T", "https://x/f", "boom")
        loaded = rss_log.load_rss_log()
        assert len(loaded) == 1 and loaded[0]["message"] == "boom"
        assert rss_log.clear_rss_log()
        assert rss_log.load_rss_log() == []
    finally:
        rss_log.set_default_log(None)


# ── Structured translatable messages (issue #174) ─────────────────────

_FAKE_PL = {
    rss_log.MSG_IMPORTED: "Zaimportowano.",
    rss_log.MSG_IMPORT_COMPLETE_TOTAL: (
        "Import zakonczony: {imported} zaimportowano, {failed} bledow "
        "z {total} kanalow w pliku OPML."
    ),
    rss_log.MSG_OPML_READ_ERROR: "Nie mozna odczytac pliku OPML: {reason}",
}


def _fake_translate(text):
    return _FAKE_PL.get(text, text)


def test_structured_message_round_trip_and_render_at_display(store):
    assert store.record_batch([{
        "category": "import", "level": "info", "title": "", "url": "",
        "message": "Import complete: 2 imported, 1 failed out of 3 feeds in the OPML file.",
        "msg_key": rss_log.MSG_IMPORT_COMPLETE_TOTAL,
        "msg_params": {"imported": 2, "failed": 1, "total": 3},
    }])
    (entry,) = store.entries()
    # Stored message stays the English rendering (fallback for old readers).
    assert entry["message"].startswith("Import complete: 2 imported")
    assert entry["msg_key"] == rss_log.MSG_IMPORT_COMPLETE_TOTAL
    assert entry["msg_params"] == {"imported": 2, "failed": 1, "total": 3}
    # Rendering follows the language active when shown, not when recorded.
    assert rss_log.render_message(entry, translate=_fake_translate) == (
        "Import zakonczony: 2 zaimportowano, 1 bledow z 3 kanalow w pliku OPML."
    )
    assert rss_log.render_message(entry, translate=lambda t: t) == entry["message"]


def test_structured_params_are_scrubbed_and_unknown_keys_dropped(store):
    assert store.record_batch([{
        "category": "import", "level": "error", "title": "", "url": "",
        "message": "Could not read the OPML file: token=abc123",
        "msg_key": rss_log.MSG_OPML_READ_ERROR,
        "msg_params": {"reason": "token=abc123"},
    }, {
        "category": "import", "level": "info", "title": "", "url": "",
        "message": "anything", "msg_key": "{evil} arbitrary format",
        "msg_params": {"evil": "x"},
    }])
    entries = store.entries()
    structured = next(e for e in entries if e.get("msg_key"))
    assert "abc123" not in str(structured["msg_params"])
    assert rss_log.render_message(structured, translate=_fake_translate).startswith(
        "Nie mozna odczytac pliku OPML: "
    )
    plain = next(e for e in entries if not e.get("msg_key"))
    assert "msg_params" not in plain
    assert rss_log.render_message(plain, translate=_fake_translate) == "anything"


def test_plain_old_entries_render_as_stored(store):
    _entry(store, message="Imported.")
    (entry,) = store.entries()
    assert "msg_key" not in entry
    assert rss_log.render_message(entry, translate=_fake_translate) == "Imported."
