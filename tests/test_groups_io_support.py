# Copyright (c) serrebidev and contributors
# This file is part of BlindRSS
# SPDX-License-Identifier: MIT

from core import groups_io, discovery


def test_groups_io_urls_and_feed_normalization():
    group = "https://nvda.groups.io/g/nvda"
    search = group + "/search?q=%23adminnotice&ct=1"
    assert groups_io.is_groups_io_url(group)
    assert groups_io.group_feed_url(group).endswith("/g/nvda/rss")
    assert groups_io.is_group_search_url(search)
    assert groups_io.search_query(search) == "#adminnotice"
    assert discovery.get_social_feed_url(search).endswith("/g/nvda/rss")
    assert groups_io.topic_parts("https://nvda.groups.io/g/nvda/topic/119450416")[2] == 119450416
    assert groups_io.message_parts("https://nvda.groups.io/g/nvda/message/131967")[2] == 131967


def test_api_topic_reads_data_pages(monkeypatch):
    monkeypatch.setattr(groups_io, "_api_key", lambda: "test-key")
    pages = iter([
        {"object": "list", "data": [{"msg_num": 1, "subject": "T", "body": "one"}], "topic": {"subject": "T"}, "next_page_token": "next"},
        {"object": "list", "data": [{"msg_num": 2, "subject": "T", "body": "two"}], "next_page_token": ""},
    ])
    class Response:
        status_code = 200
        def raise_for_status(self): pass
        def json(self): return next(pages)
    monkeypatch.setattr(groups_io.utils, "safe_requests_get", lambda *a, **k: Response())
    result = groups_io._api_topic(10)
    assert [m["msg_num"] for m in result["messages"]] == [1, 2]


def test_render_document_contains_every_message():
    html = groups_io._render_document("Topic", [{"msg_num": 1, "name": "A", "body": "<p>one</p>"}, {"msg_num": 2, "name": "B", "body": "<p>two</p>"}], "https://nvda.groups.io/g/nvda/topic/1")
    assert html.count("blindrss-groupsio-post") == 2
    assert "Message by A" in html and "Message by B" in html


NOTICE = "This thread could not be loaded in full; some messages may be missing."


def test_api_topic_later_page_failure_returns_collected_messages(monkeypatch):
    monkeypatch.setattr(groups_io, "_api_key", lambda: "test-key")
    calls = {"count": 0}

    class Response:
        status_code = 200

        def raise_for_status(self):
            if calls["count"] > 1:
                raise RuntimeError("later page failed")

        def json(self):
            return {
                "object": "list",
                "data": [{"msg_num": 1, "subject": "T", "body": "one"}],
                "next_page_token": "next",
            }

    def fake_get(*a, **k):
        calls["count"] += 1
        return Response()

    monkeypatch.setattr(groups_io.utils, "safe_requests_get", fake_get)
    result = groups_io._api_topic(10)
    assert result is not None
    assert [m["msg_num"] for m in result["messages"]] == [1]
    assert result.get("incomplete") is True

    document = groups_io._render_document(
        "T",
        result["messages"],
        "https://nvda.groups.io/g/nvda/topic/10",
        incomplete=bool(result.get("incomplete")),
    )
    assert "one" in document
    assert NOTICE in document


def test_groups_io_download_thread_passes_incomplete_flag(monkeypatch):
    topic = {
        "subject": "Partial topic",
        "incomplete": True,
        "messages": [{"msg_num": 1, "name": "A", "body": "<p>kept</p>"}],
    }
    monkeypatch.setattr(groups_io, "_api_topic", lambda *a, **k: topic)
    document = groups_io.download_thread_html(
        "https://nvda.groups.io/g/nvda/topic/119450416"
    )
    assert "kept" in document
    assert NOTICE in document


def test_groups_io_complete_topic_has_no_incomplete_notice(monkeypatch):
    monkeypatch.setattr(groups_io, "_api_key", lambda: "test-key")
    pages = iter([
        {"object": "list", "data": [{"msg_num": 1, "subject": "T", "body": "one"}], "next_page_token": ""},
    ])

    class Response:
        status_code = 200
        def raise_for_status(self): pass
        def json(self): return next(pages)

    monkeypatch.setattr(groups_io.utils, "safe_requests_get", lambda *a, **k: Response())
    result = groups_io._api_topic(10)
    assert result.get("incomplete") is not True
    document = groups_io._render_document(
        "T", result["messages"], "https://nvda.groups.io/g/nvda/topic/10",
        incomplete=bool(result.get("incomplete")),
    )
    assert NOTICE not in document
