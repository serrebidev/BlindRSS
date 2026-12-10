# Copyright (c) serrebidev and contributors
# This file is part of BlindRSS
# SPDX-License-Identifier: MIT

"""Full-text recovery safety (BlindRSS#63 parity with iOS).

Third-party recovery services (Jina, Smry, Wayback, Google's Sky proxy) may
only ever see a public article address: no credentials, fragment, private
query, or intranet host. One deadline bounds a whole full-text load, and both
AWS WAF challenge forms are gates while a real story carrying the WAF SDK is
not. Offline: every request goes through a monkeypatched safe_requests_get.
"""

import types

import pytest

import core.article_extractor as ae
import core.utils as utils


ARTICLE_HTML = (
    "<html><head><title>Story</title></head><body><article>"
    "<p>" + ("Council members approved the new library budget on Tuesday evening. " * 30) + "</p>"
    "</article></body></html>"
)

AWS_WAF_JS_CHALLENGE = (
    "<html><head><script src=\"https://a0.awsstatic.com/s_code/js/3.0/awswaf.js\"></script>"
    "<script>window.awsWafCookieDomainList = [];AwsWafIntegration.saveReferrer();"
    "AwsWafIntegration.getToken().then(function(t){document.cookie='aws-waf-token='+t;});"
    + ("var pad = 'xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx';" * 3000)
    + "</script></head><body><div id=\"challenge-container\"></div>"
    "<noscript>JavaScript is disabled</noscript></body></html>"
)

AWS_WAF_CAPTCHA = (
    "<html><head><script src=\"https://b.captcha.awswaf.com/b/captcha.js\"></script>"
    "<script>window.gokuProps = {\"key\":\"abc\",\"iv\":\"def\"};</script></head>"
    "<body><div id=\"captcha-container\"></div></body></html>"
)


def _resp(status_code, text):
    return types.SimpleNamespace(status_code=status_code, text=text, encoding="utf-8", url="")


@pytest.mark.parametrize(
    "url, expected",
    [
        ("https://user:secret@example.com/story?utm_source=rss#comments", "https://example.com/story"),
        ("https://Example.COM./story", "https://example.com/story"),
        ("https://example.com:8443/story?fbclid=1&utm_medium=feed", "https://example.com:8443/story"),
        ("https://example.com", "https://example.com/"),
    ],
)
def test_recovery_url_strips_credentials_tracking_query_and_fragment(url, expected):
    assert ae._recovery_url(url) == expected


@pytest.mark.parametrize(
    "url",
    [
        "https://example.com/story?token=abc123",  # possibly a signed/session URL
        "https://example.com/view.php?id=42",  # would be a different page once stripped
        "http://localhost/story",
        "http://app.localhost/story",
        "https://printer.local/story",
        "https://wiki.corp/story",
        "https://nas.home.arpa/story",
        "https://intranet/story",  # single-label name
        "http://127.0.0.1/story",
        "http://127.1/story",  # non-canonical address spelling
        "http://0x7f.0.0.1/story",
        "http://10.0.0.5/story",
        "http://192.168.1.10/story",
        "http://169.254.169.254/latest/meta-data",
        "http://[::1]/story",
        "http://[fe80::1]/story",
        "ftp://example.com/story",
        "file:///etc/passwd",
        "https://example.com:notaport/story",
    ],
)
def test_recovery_url_refuses_private_or_tokenized_addresses(url):
    assert ae._recovery_url(url) is None


def test_gate_recovery_sends_only_the_sanitized_address(monkeypatch):
    calls = []

    def fake_get(url, **kwargs):
        calls.append(url)
        if "smry.ai" in url:
            return _resp(200, 'event: article\ndata: {"article": {"title": "T", "content": "<p>'
                         + ("Recovered body text. " * 40) + '</p>"}}\n\n')
        return _resp(403, "Forbidden")

    monkeypatch.setattr(utils, "safe_requests_get", fake_get)
    res = ae._fetch_page("https://reader:hunter2@example.com/story?utm_source=rss#top")
    assert "Recovered body text" in (res.html or "")
    third_party = [c for c in calls if "jina.ai" in c or "smry.ai" in c or "archive.org" in c]
    assert third_party
    for call in third_party:
        assert "hunter2" not in call and "reader" not in call
        assert "utm_source" not in call and "top" not in call.split("example.com", 1)[-1]


@pytest.mark.parametrize(
    "url",
    ["http://192.168.1.20/wiki/page", "https://example.com/story?session=SECRET", "http://intranet/doc"],
)
def test_private_or_tokenized_pages_never_reach_third_parties(monkeypatch, url):
    calls = []

    def fake_get(target, **kwargs):
        calls.append(target)
        return _resp(403, "Forbidden")

    monkeypatch.setattr(utils, "safe_requests_get", fake_get)
    monkeypatch.setattr(ae, "_download_via_browser", lambda *a, **k: None)
    res = ae._fetch_page(url)
    assert res.html is None
    assert not any(h in c for c in calls for h in ("jina.ai", "smry.ai", "archive.org", "translate.goog"))


def test_aws_waf_challenge_forms_are_gates():
    assert ae._looks_like_bot_interstitial(AWS_WAF_JS_CHALLENGE) is True
    assert ae._looks_like_bot_interstitial(AWS_WAF_CAPTCHA) is True


def test_article_carrying_the_aws_waf_sdk_is_not_a_gate():
    page = ARTICLE_HTML.replace(
        "<body>", "<body><script src=\"https://b.captcha.awswaf.com/b/captcha.js\"></script>"
        "<script>AwsWafIntegration.getToken();</script>"
    )
    assert ae._looks_like_bot_interstitial(page) is False
    assert ae._looks_like_bot_interstitial(
        "<article><p>Amazon announced new AWS WAF rules on Tuesday for customers.</p></article>"
    ) is False


def test_aws_waf_challenge_served_200_runs_the_fallback_chain(monkeypatch):
    def fake_get(url, **kwargs):
        if kwargs.get("impersonate"):
            return _resp(200, ARTICLE_HTML)
        return _resp(200, AWS_WAF_CAPTCHA)

    monkeypatch.setattr(utils, "safe_requests_get", fake_get)
    res = ae._fetch_page("https://example.com/story")
    assert "library budget" in (res.html or "")


def test_expired_deadline_skips_remaining_fallbacks(monkeypatch):
    calls = []

    def fake_get(url, **kwargs):
        calls.append(url)
        return _resp(404, "not found")

    monkeypatch.setattr(utils, "safe_requests_get", fake_get)
    monkeypatch.setattr(ae, "_FULLTEXT_DEADLINE_S", -1.0)
    res = ae.with_fulltext_deadline(ae._fetch_page)("https://example.com/story")
    assert res.html is None
    assert calls == ["https://example.com/story"]


def test_request_timeouts_shrink_to_the_remaining_budget(monkeypatch):
    seen = []

    def fake_get(url, **kwargs):
        seen.append(kwargs.get("timeout"))
        return _resp(200, ARTICLE_HTML)

    monkeypatch.setattr(utils, "safe_requests_get", fake_get)
    monkeypatch.setattr(ae, "_FULLTEXT_DEADLINE_S", 5.0)
    ae.with_fulltext_deadline(ae._fetch_page)("https://example.com/story", timeout=20)
    assert seen and seen[0] <= 5.0
    assert ae._deadline_remaining() is None  # cleared after the load
    assert ae._bounded_timeout(20) == 20.0


def test_direct_jina_smry_wayback_calls_sanitize_themselves(monkeypatch):
    """Helpers are the last line of defense: a direct caller passing the raw
    link (credentials, token query, fragment) must still not leak it."""
    calls = []

    def fake_get(url, **kwargs):
        calls.append(url)
        if "archive.org/wayback/available" in url:
            return _resp(200, '{"archived_snapshots": {"closest": {"available": true, '
                              '"url": "https://web.archive.org/web/20260101000000/https://example.com/story"}}}')
        return _resp(200, ARTICLE_HTML)

    monkeypatch.setattr(utils, "safe_requests_get", fake_get)
    raw = "https://reader:hunter2@example.com/story?utm_source=rss#frag"
    ae._download_via_jina(raw, 20)
    ae._download_via_smry(raw, 20)
    ae._download_via_wayback(raw, 20)
    assert calls, "expected the helpers to call out with a cleaned address"
    for call in calls:
        assert "hunter2" not in call and "reader:@" not in call
        assert "utm_source" not in call and "frag" not in call


def test_recovery_helpers_refuse_private_and_tokenized_without_any_request(monkeypatch):
    calls = []
    monkeypatch.setattr(utils, "safe_requests_get", lambda url, **kw: calls.append(url) or None)
    for raw in ("http://192.168.1.20/wiki", "https://example.com/s?session=SECRET", "http://localhost/x"):
        assert ae._download_via_jina(raw, 20) is None
        assert ae._download_via_smry(raw, 20) is None
        assert ae._download_via_wayback(raw, 20) is None
        assert ae._download_sky_via_google_translate(raw, 20) is None
    assert calls == []


def test_jina_google_news_keeps_only_the_article_path(monkeypatch):
    calls = []

    def fake_get(url, **kwargs):
        calls.append(url)
        return _resp(200, "Title: T\n\nMarkdown Content:\nbody")

    monkeypatch.setattr(utils, "safe_requests_get", fake_get)
    token = "AbCdEfGh1234_ij-KlMnOpQr"
    raw = f"https://user:pw@news.google.com/rss/articles/{token}?ocid=SECRET&hl=en#frag"
    assert ae._download_via_jina(raw, 20) == "body"
    assert calls == [f"https://r.jina.ai/http://news.google.com/rss/articles/{token}"]


def test_sky_translate_proxy_drops_the_original_query(monkeypatch):
    calls = []

    def fake_get(url, **kwargs):
        calls.append(url)
        return _resp(200, ARTICLE_HTML)

    monkeypatch.setattr(utils, "safe_requests_get", fake_get)
    ae._download_sky_via_google_translate(
        "https://user:pw@news.sky.com/story-123?utm_source=rss#frag", 20
    )
    assert calls and "pw" not in calls[0] and "utm_source" not in calls[0] and "frag" not in calls[0]
    assert "_x_tr_sl=auto" in calls[0]


def test_sky_podcast_proxy_drops_the_original_query(monkeypatch):
    from core import sky

    calls = []

    def fake_get(url, **kwargs):
        calls.append(url)
        return _resp(403, "blocked") if len(calls) == 1 else _resp(200, ARTICLE_HTML)

    monkeypatch.setattr(utils, "safe_requests_get", fake_get)
    sky._fetch_article_html("https://news.sky.com/story?token=SECRET", 20)
    assert len(calls) == 2
    assert "SECRET" not in calls[1] and "_x_tr_sl=auto" in calls[1]


def test_pagination_stops_at_the_deadline_but_keeps_pages_read(monkeypatch):
    pages = {
        "https://example.com/a": ARTICLE_HTML.replace("</body>", '<a rel="next" href="/b">Next page</a></body>'),
        "https://example.com/b": ARTICLE_HTML.replace("library budget", "second page")
        .replace("</body>", '<a rel="next" href="/c">Next page</a></body>'),
    }
    fetched = []

    def fake_fetch(url, timeout=20, encoding_override=""):
        fetched.append(url)
        ae._deadline_state.at = 0.0  # budget used up while reading page 1
        return ae._FetchResult(html=pages.get(url))

    monkeypatch.setattr(ae, "_fetch_page", fake_fetch)
    art = ae.extract_full_article("https://example.com/a", max_pages=6)
    assert fetched == ["https://example.com/a"]
    assert art is not None and "library budget" in art.text
