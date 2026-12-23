# Copyright (c) serrebidev and contributors
# This file is part of BlindRSS
# SPDX-License-Identifier: MIT

"""Miniflux category management (issue #86).

On Miniflux every feed must have a category, so "Uncategorized" is a real,
server-managed category rather than the virtual "no category" bucket other
providers use. It must therefore be deletable/renamable, and delete_category
must report the server's actual outcome instead of a phantom success.
"""

import os
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from providers.base import RSSProvider
from providers.miniflux import MinifluxProvider


def _provider() -> MinifluxProvider:
    return MinifluxProvider(
        {"providers": {"miniflux": {"url": "https://example.com", "api_key": "t"}}}
    )


class MinifluxUncategorizedTests(unittest.TestCase):
    def test_uncategorized_is_a_real_category_on_miniflux(self):
        self.assertTrue(_provider().uncategorized_is_real_category())

    def test_uncategorized_is_virtual_by_default(self):
        # The base contract: every other provider treats it as the protected
        # "no category" sentinel.
        self.assertFalse(RSSProvider.uncategorized_is_real_category(object()))

    def test_delete_category_reports_server_refusal(self):
        """Miniflux refuses to delete a category that still has feeds (HTTP 400).
        delete_category used to return True regardless, so BlindRSS reported a
        phantom success and left the category in place."""
        provider = _provider()

        def fake_req(method, endpoint, json=None, params=None):
            if method == "GET" and endpoint == "/v1/categories":
                return [{"id": 12, "title": "Uncategorized"}]
            if method == "DELETE":
                # 400 -> _req returns None and records the failure.
                provider._last_request_info = {"ok": False, "status_code": 400}
                return None
            return None

        with patch.object(provider, "_req", side_effect=fake_req):
            self.assertFalse(provider.delete_category("Uncategorized"))

    def test_delete_category_succeeds_on_204(self):
        provider = _provider()

        def fake_req(method, endpoint, json=None, params=None):
            if method == "GET" and endpoint == "/v1/categories":
                return [{"id": 12, "title": "Uncategorized"}]
            if method == "DELETE":
                # 204 No Content -> _req returns None but records success.
                provider._last_request_info = {"ok": True, "status_code": 204}
                return None
            return None

        with patch.object(provider, "_req", side_effect=fake_req):
            self.assertTrue(provider.delete_category("Uncategorized"))

    def test_delete_category_unknown_title_is_false(self):
        provider = _provider()

        def fake_req(method, endpoint, json=None, params=None):
            if method == "GET" and endpoint == "/v1/categories":
                return [{"id": 2, "title": "News"}]
            return None

        with patch.object(provider, "_req", side_effect=fake_req):
            self.assertFalse(provider.delete_category("Nope"))


def _stateful_provider(categories, feeds, *, fail_put=False, put_noop=False):
    """Provider backed by a stateful fake _req; returns (provider, calls, state)."""
    provider = _provider()
    state = {
        "categories": [dict(c) for c in categories],
        "feeds": [
            {"id": f["id"], "title": f.get("title", ""), "category": dict(f["category"])}
            for f in feeds
        ],
        "next_id": 90,
    }
    calls = []

    def fake_req(method, endpoint, json=None, params=None):
        calls.append((method, endpoint, json))
        if method == "GET" and endpoint == "/v1/categories":
            provider._last_request_info = {"ok": True, "status_code": 200}
            return [dict(c) for c in state["categories"]]
        if method == "POST" and endpoint == "/v1/categories":
            state["next_id"] += 1
            created = {"id": state["next_id"], "title": json["title"]}
            state["categories"].append(created)
            provider._last_request_info = {"ok": True, "status_code": 201}
            return dict(created)
        if method == "GET" and endpoint == "/v1/feeds":
            provider._last_request_info = {"ok": True, "status_code": 200}
            return [
                {"id": f["id"], "title": f["title"], "category": dict(f["category"])}
                for f in state["feeds"]
            ]
        if method == "PUT" and endpoint.startswith("/v1/feeds/"):
            if fail_put:
                provider._last_request_info = {"ok": False, "status_code": 400}
                return None
            feed_id = int(endpoint.rsplit("/", 1)[1])
            provider._last_request_info = {"ok": True, "status_code": 200}
            for f in state["feeds"]:
                if f["id"] == feed_id:
                    if not put_noop:
                        title = next(
                            c["title"] for c in state["categories"]
                            if c["id"] == json["category_id"]
                        )
                        f["category"] = {"id": json["category_id"], "title": title}
                    return {"id": feed_id, "category": dict(f["category"])}
            return None
        if method == "DELETE" and endpoint.startswith("/v1/categories/"):
            cat_id = int(endpoint.rsplit("/", 1)[1])
            state["categories"] = [c for c in state["categories"] if c["id"] != cat_id]
            provider._last_request_info = {"ok": True, "status_code": 204}
            return None
        return None

    provider._req = fake_req
    return provider, calls, state


def _methods(calls):
    return [method for method, _endpoint, _json in calls]


class MinifluxDeleteCategoryMovesFeedsTests(unittest.TestCase):
    def test_nonempty_category_moves_feeds_then_deletes(self):
        provider, calls, state = _stateful_provider(
            [{"id": 1, "title": "Uncategorized"}, {"id": 2, "title": "News"}, {"id": 3, "title": "Other"}],
            [
                {"id": 101, "category": {"id": 2, "title": "News"}},
                {"id": 102, "category": {"id": 2, "title": "News"}},
                {"id": 103, "category": {"id": 3, "title": "Other"}},
            ],
        )
        self.assertTrue(provider.delete_category("News"))
        puts = [c for c in calls if c[0] == "PUT"]
        self.assertEqual(
            sorted(c[1] for c in puts), ["/v1/feeds/101", "/v1/feeds/102"]
        )
        self.assertTrue(all(c[2] == {"category_id": 1} for c in puts))
        deletes = [i for i, c in enumerate(calls) if c[0] == "DELETE"]
        self.assertEqual(len(deletes), 1)
        self.assertEqual(calls[deletes[0]][1], "/v1/categories/2")
        put_indexes = [i for i, c in enumerate(calls) if c[0] == "PUT"]
        self.assertTrue(all(i < deletes[0] for i in put_indexes))
        moved = {f["id"]: f["category"]["id"] for f in state["feeds"]}
        self.assertEqual(moved, {101: 1, 102: 1, 103: 3})

    def test_failing_move_returns_false_and_never_deletes(self):
        provider, calls, _state = _stateful_provider(
            [{"id": 1, "title": "Uncategorized"}, {"id": 2, "title": "News"}],
            [{"id": 101, "category": {"id": 2, "title": "News"}}],
            fail_put=True,
        )
        self.assertFalse(provider.delete_category("News"))
        self.assertIn("PUT", _methods(calls))
        self.assertNotIn("DELETE", _methods(calls))

    def test_feeds_still_present_on_recheck_returns_false_and_never_deletes(self):
        provider, calls, _state = _stateful_provider(
            [{"id": 1, "title": "Uncategorized"}, {"id": 2, "title": "News"}],
            [{"id": 101, "category": {"id": 2, "title": "News"}}],
            put_noop=True,
        )
        self.assertFalse(provider.delete_category("News"))
        self.assertNotIn("DELETE", _methods(calls))
        get_feeds = [c for c in calls if c[0] == "GET" and c[1] == "/v1/feeds"]
        self.assertEqual(len(get_feeds), 2)

    def test_deleting_uncategorized_deletes_directly_with_no_moves(self):
        provider, calls, _state = _stateful_provider(
            [{"id": 1, "title": "Uncategorized"}, {"id": 2, "title": "News"}],
            [{"id": 101, "category": {"id": 1, "title": "Uncategorized"}}],
        )
        self.assertTrue(provider.delete_category("Uncategorized"))
        self.assertNotIn("PUT", _methods(calls))
        self.assertFalse(any(c[1] == "/v1/feeds" for c in calls))
        deletes = [c for c in calls if c[0] == "DELETE"]
        self.assertEqual(deletes, [("DELETE", "/v1/categories/1", None)])

    def test_empty_category_deletes_with_no_moves(self):
        provider, calls, _state = _stateful_provider(
            [{"id": 1, "title": "Uncategorized"}, {"id": 2, "title": "News"}],
            [{"id": 101, "category": {"id": 1, "title": "Uncategorized"}}],
        )
        self.assertTrue(provider.delete_category("News"))
        self.assertNotIn("PUT", _methods(calls))
        self.assertIn(("DELETE", "/v1/categories/2", None), calls)

    def test_missing_uncategorized_is_created_before_moves(self):
        provider, calls, state = _stateful_provider(
            [{"id": 2, "title": "News"}],
            [{"id": 101, "category": {"id": 2, "title": "News"}}],
        )
        self.assertTrue(provider.delete_category("News"))
        posts = [c for c in calls if c[0] == "POST"]
        self.assertEqual(posts, [("POST", "/v1/categories", {"title": "Uncategorized"})])
        puts = [c for c in calls if c[0] == "PUT"]
        self.assertEqual(len(puts), 1)
        created_id = puts[0][2]["category_id"]
        self.assertIn({"id": created_id, "title": "Uncategorized"}, state["categories"])
        self.assertLess(calls.index(posts[0]), calls.index(puts[0]))


if __name__ == "__main__":
    unittest.main()
