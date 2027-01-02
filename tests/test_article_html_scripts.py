# Copyright (c) serrebidev and contributors
# This file is part of BlindRSS
# SPDX-License-Identifier: MIT

"""The rich reader must not treat text in a non-Latin script as empty."""
import pytest

from core import article_html

URL = "https://news.example/story"


@pytest.mark.parametrize(
    "paragraphs",
    [
        ["Сьогодні в місті відкрили нову бібліотеку для незрячих читачів.", "Вхід вільний.", "Вона працює щодня."],
        ["Σήμερα άνοιξε μια νέα βιβλιοθήκη για τυφλούς αναγνώστες.", "Η είσοδος είναι ελεύθερη."],
        ["افتتحت اليوم مكتبة جديدة للقراء المكفوفين في المدينة.", "الدخول مجاني."],
        ["आज शहर में दृष्टिहीन पाठकों के लिए नया पुस्तकालय खुला।", "प्रवेश निःशुल्क है।"],
        ["今天，这座城市为盲人读者开设了一家新图书馆。", "免费入场。"],
    ],
    ids=["cyrillic", "greek", "arabic", "devanagari", "cjk"],
)
def test_paragraphs_without_latin_letters_are_kept(paragraphs):
    page = "<html><body><article><h1>1</h1>%s</article></body></html>" % "".join(
        f"<p>{text}</p>" for text in paragraphs
    )
    cleaned = article_html.clean_article_html(page, URL)
    assert [text for text in paragraphs if text not in cleaned] == []


def test_symbol_only_separators_are_still_dropped():
    page = (
        "<html><body><article><p>Вхід вільний для всіх охочих.</p><div>•</div><p>* * *</p><p>___</p>"
        "<p>Бібліотека працює щодня.</p></article></body></html>"
    )
    cleaned = article_html.clean_article_html(page, URL)
    assert "•" not in cleaned and "* * *" not in cleaned and "___" not in cleaned
    assert "Бібліотека працює щодня." in cleaned


def test_inline_links_do_not_break_matching_in_unspaced_scripts():
    filler = "".join(f"<p>{text * 4}</p>" for text in (
        "今天，这座城市为盲人读者开设了一家新图书馆，", "馆内收藏了大量盲文书籍和有声读物，", "读者可以把书带回家阅读一个月，",
    ))
    linked = "图书馆馆长在<a href='/a'>社交平台</a>发文，感谢所有支持这个项目的市民和志愿者。"
    page = f"<html><body><article><h1>新图书馆</h1>{filler}<p>{linked}</p>{filler}</article></body></html>"
    cleaned = article_html.clean_article_html(page, URL)
    assert "感谢所有支持这个项目的市民和志愿者" in cleaned
    assert article_html._norm("馆长在 社交平台 发文") == article_html._norm("馆长在社交平台发文")
    assert article_html._norm("New library, open today") == "new library open today"


def test_matching_ignores_composition_and_case():
    assert article_html._norm("Їжак, ЙОД!") == article_html._norm("їжак йод") == "їжак йод"
    assert article_html._norm(" — • — ") == ""
