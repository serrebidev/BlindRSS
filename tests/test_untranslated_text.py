# Copyright (c) serrebidev and contributors
# This file is part of BlindRSS
# SPDX-License-Identifier: MIT

"""Text that used to stay English under every interface language."""
import gettext
import re
from pathlib import Path

import pytest

from core import article_html, forum_sources, github_source
from core import groups_io, i18n, smart_folders, utils, youtube_fulltext
from core.article_markers import localize_markers

MARKED = """Heading level 2: Why it matters
Row 5: the author's own words.
Table with 3 rows and 2 columns: Year {2025}.
Row 1: Year: 2025; Flaws: 140.
Row 2: Year: 2024; Flaws: 90.
Row 3: Year: 2023; Flaws: 70.
End of table.
Quote:
Wise words {x}.
End of quote.
Before [Image: A cat [sleeping]] after [Image]."""


class _MarkedCatalog(gettext.NullTranslations):
    """Wraps every translation in brackets, keeping placeholders usable."""

    def gettext(self, message):
        return f"«{message}»"

    def ngettext(self, singular, plural, n):
        return f"«{singular if n == 1 else plural}»"

    def info(self):
        return {"language": "uk"}


@pytest.fixture
def marked(monkeypatch):
    monkeypatch.setattr(i18n, "_translation", _MarkedCatalog())
    monkeypatch.setattr(i18n, "_active_language", "uk")


def _unmarked(text):
    return text.replace("«", "").replace("»", "")


def test_markers_are_untouched_without_a_catalog(monkeypatch):
    monkeypatch.setattr(i18n, "_translation", gettext.NullTranslations())
    assert localize_markers(MARKED) == MARKED


def test_every_marker_is_translated_and_nothing_else(marked):
    lines = localize_markers(MARKED).split("\n")
    assert _unmarked("\n".join(lines)) == MARKED
    assert lines[0] == "«Heading level 2: Why it matters»"
    assert lines[1] == "Row 5: the author's own words."
    assert lines[2] == "«Table with «3 rows» and «2 columns»: Year {2025}.»"
    assert lines[3] == "«Row 1: Year: 2025; Flaws: 140.»"
    assert lines[6:10] == ["«End of table.»", "«Quote:»", "Wise words {x}.", "«End of quote.»"]
    assert lines[10] == "Before «[Image: A cat [sleeping]]» after «[Image]»."


def test_a_lone_quote_line_is_the_authors_own(marked):
    assert localize_markers("Quote:\nsomething [Image]") == "Quote:\nsomething «[Image]»"


def test_translating_twice_changes_nothing(monkeypatch):
    class Catalog(gettext.NullTranslations):
        table = {
            "Heading level {level}: {text}": "Заголовок рівня {level}: {text}",
            "Table with {rows} and {columns}: {caption}.": "Таблиця: {rows}, {columns}: {caption}.",
            "Row {number}: {cells}": "Рядок {number}: {cells}",
            "End of table.": "Кінець таблиці.",
            "Quote:": "Цитата:",
            "End of quote.": "Кінець цитати.",
            "[Image: {alt}]": "[Зображення: {alt}]",
            "[Image]": "[Зображення]",
        }

        def gettext(self, message):
            return self.table.get(message, message)

    monkeypatch.setattr(i18n, "_translation", Catalog())
    once = localize_markers(MARKED)
    assert "Заголовок рівня 2: Why it matters" in once and "Рядок 3:" in once
    assert localize_markers(once) == once


def test_a_damaged_translation_keeps_the_article_readable(monkeypatch):
    class Catalog(gettext.NullTranslations):
        def gettext(self, message):
            return message.replace("{", "{oops_")

    monkeypatch.setattr(i18n, "_translation", Catalog())
    assert localize_markers(MARKED) == MARKED


def test_generated_markers_are_the_ones_translated(marked):
    """Guards the pair: whoever rewords a marker must update article_markers."""
    text = utils.html_to_text(
        "<h2>Why</h2><table><caption>Flaws</caption><tr><th>Year</th><th>Count</th></tr>"
        "<tr><td>2025</td><td>140</td></tr></table><blockquote>Wise</blockquote>"
        "<p><img alt='A cat'></p>",
        include_images=True,
        structure={"headings": True, "tables": True, "quotes": True},
    )
    assert "«" not in text  # the extractor must keep seeing English markers
    shown = localize_markers(text)
    for expected in (
        "«Heading level 2: Why»", "«Row 1: Year: 2025; Count: 140.»", "«End of table.»",
        "«Quote:»", "«End of quote.»", "«[Image: A cat]»",
    ):
        assert expected in shown
    assert "«Table with «1 row» and «2 columns»: Flaws.»" in shown


def test_forum_headings_are_translated_and_tagged_with_their_language(marked):
    posts = [
        {"id": "1", "number": 1, "author": "Ann", "body": "<p>First</p>"},
        {"id": "2", "number": 2, "author": "", "body": "<p>Second</p>", "reply_to": "1"},
    ]
    page = forum_sources._render_thread_document(
        "Thread", posts, "https://example.com/t/1", source_label="Example", css_prefix="x",
        incomplete=True,
    )
    assert '<h2 lang="uk">«#1 Posted by Ann»</h2>' in page
    assert "«#2 Message by «Unknown author»» — «Reply to #1»" in page
    assert "«This thread could not be loaded in full; some messages may be missing.»" in page


def test_english_forum_markup_carries_no_language_tag():
    page = groups_io._render_document(
        "Topic", [{"msg_num": 7, "name": "Ann", "body": "<p>Hi</p>"}], "https://groups.io/g/x/topic/1"
    )
    assert "<h2>#1 Message by Ann — Message #7</h2>" in page


def test_language_tag_survives_the_rich_reader_cleaner(marked):
    page = groups_io._render_document(
        "Topic",
        [{"msg_num": 7, "name": "Ann", "body": "<p>A reasonably long message body.</p>"}],
        "https://groups.io/g/x/topic/1",
    )
    cleaned = article_html.clean_article_html(page, "https://groups.io/g/x/topic/1")
    assert '<h2 lang="uk">«#1 Message by Ann» — «Message #7»</h2>' in cleaned


def test_rich_reader_still_finds_translated_youtube_sections(marked):
    fields = youtube_fulltext.article_fields_from_info(
        {"title": "Clip", "description": "About", "comments": [{"id": "1", "author": "Ann", "text": "Nice"}]},
        "https://www.youtube.com/watch?v=abcdefghijk",
    )
    rendered = article_html._structured_youtube_text_html(fields["text"])
    headings = re.findall(r"<h2>(.*?)</h2>", rendered)
    assert headings == ["«Description»", "«Chapters»", "«Subtitles»", "«Comments»"]
    assert "«Comment by Ann:»" in rendered
    assert youtube_fulltext.is_section_heading("«Subtitles (en)»")
    assert not youtube_fulltext.is_section_heading("«Subtitles ()»")


def test_github_bullets_escape_values_but_keep_links(marked):
    target = github_source.GitHubTarget("issue", "o", "r", "1")
    bullets = github_source._issue_summary_bullets({"labels": [{"name": "<b>{x}"}]}, target)
    assert bullets[0] == "«Labels: &lt;b&gt;{x}»"
    assert bullets[-1] == '«Repository: <a href="https://github.com/o/r">o/r</a>»'


def test_rule_summary_names_the_field_in_the_interface_language(marked):
    rule = {"match": "all", "conditions": [{"field": "title", "op": "contains", "value": "AI"}]}
    assert smart_folders.describe_rule(rule) == '««title» «contains» "AI"»'


def test_every_shipped_language_is_listed_under_its_own_name():
    shipped = {path.parent.parent.name for path in Path("locale").glob("*/LC_MESSAGES/blindrss.po")}
    assert shipped <= set(i18n.LANGUAGE_AUTONYMS)


def test_language_label():
    assert i18n.language_label("de", "German") == "Deutsch, German (de)"
    assert i18n.language_label("en", "English") == "English (en)"
    assert i18n.language_label("uk", "українська") == "Українська (uk)"
    assert i18n.language_label("xx", "") == "xx"
