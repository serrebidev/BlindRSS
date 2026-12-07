"""Regression: Android Authority preferred-source promo (tracking issue #60).

Rust fixed the same saved page in v0.1.138 (commit c98d6cc). Both the promo
heading and the promo body must leave every reader path, while the story
paragraphs on both sides, the chart image inside the promo container, and an
ordinary Google Search mention must survive.
"""
from pathlib import Path

from core import utils
from core.article_extractor import _extract_text_any, _postprocess_extracted_text
from core.article_html import clean_article_html

URL = "https://www.androidauthority.com/oneplus-bootloader-unlocking-restriction-coloros-16-3587810/"
HTML = (Path(__file__).parent / "fixtures" / "android_authority_promo.html").read_text(encoding="utf-8")


def _assert_clean(body: str) -> None:
    assert "want to miss the best" not in body
    assert "latest exclusive reports" not in body
    assert "OnePlus is placing additional restrictions" in body
    assert "Google Search is unrelated" in body


def test_plain_extractor_drops_promo():
    _assert_clean(utils.html_to_text(HTML))


def test_plain_extractor_keeps_chart_alt_when_images_on():
    assert "OnePlus comparison chart" in utils.html_to_text(HTML, include_images=True)


def test_rich_view_drops_promo_heading_and_body():
    out = clean_article_html(HTML, URL, use_traf_prune=False)
    _assert_clean(out)
    assert "comparison.png" in out  # nearby media preserved


def test_full_text_extraction_drops_promo():
    _assert_clean(_postprocess_extracted_text(_extract_text_any(HTML, URL), URL))


def test_proxy_plain_text_drops_promo_lines():
    text = (
        "OnePlus is placing additional restrictions.\n\n"
        "Don\u2019t want to miss the best from Android Authority?\n"
        "- Set us as a preferred\u00a0source in Google Search to support us and make sure "
        "you never miss our latest exclusive reports, expert analysis, and much more.\n\n"
        "Google Search is unrelated."
    )
    _assert_clean(utils.strip_android_authority_promo_text(text, URL))


def test_promo_text_strip_is_host_scoped():
    text = "Don\u2019t want to miss the best from Android Authority?"
    assert utils.strip_android_authority_promo_text(text, "https://example.com/story") == text


def test_lone_heading_without_body_is_kept():
    # The HTML strip requires both halves (Rust parity): quoting just the
    # heading on another page is prose, not the promo.
    html = "<p>Don\u2019t want to miss the best from Android Authority?</p>"
    assert "want to miss the best" in utils.html_to_text(html)
