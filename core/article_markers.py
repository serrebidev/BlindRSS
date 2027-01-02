# Copyright (c) serrebidev and contributors
# This file is part of BlindRSS
# SPDX-License-Identifier: MIT

"""Translate the article reader's structure markers, at display time only.

``core.utils`` linearizes tables, headings, quotes and images into short marker
lines ("Heading level 2: Why", "Row 1: ...", "End of quote."). Those markers
stay English everywhere inside the program, because the extractor recognizes
them by pattern when it merges and de-duplicates article text. Translating them
at the source would break that recognition.

So the cached article text keeps the English markers, and :func:`localize_markers`
is the very last step before text reaches the reader control or the clipboard.
It is idempotent: running it on text that is already translated (the reader is
sometimes rebuilt from what it currently shows) changes nothing.
"""

import logging
import re

from core.i18n import _, ngettext

log = logging.getLogger(__name__)

_TABLE_RE = re.compile(r"Table with (\d+) rows? and (\d+) columns?(?:: (.*))?\.")
_ROW_RE = re.compile(r"Row (\d+): (.*)")
_HEADING_RE = re.compile(r"Heading level ([1-6]): (.*)")
# Alt text may itself hold one level of square brackets.
_IMAGE_RE = re.compile(r"\[Image(?:: ((?:[^\[\]\n]|\[[^\[\]\n]*\])*))?\]")
# Cheap test first: most articles hold no marker, and transcripts can be huge.
_HINTS = ("Table with ", "Heading level ", "End of quote.", "[Image")
_TABLE_END = "End of table."
_QUOTE_START = "Quote:"
_QUOTE_END = "End of quote."


def _table_line(match) -> str:
    row_count, column_count = int(match.group(1)), int(match.group(2))
    rows = ngettext("{count} row", "{count} rows", row_count).format(count=row_count)
    columns = ngettext("{count} column", "{count} columns", column_count).format(
        count=column_count
    )
    caption = match.group(3)
    if caption:
        return _("Table with {rows} and {columns}: {caption}.").format(
            rows=rows, columns=columns, caption=caption
        )
    return _("Table with {rows} and {columns}.").format(rows=rows, columns=columns)


def _image_text(match) -> str:
    alt = match.group(1)
    return _("[Image: {alt}]").format(alt=alt) if alt else _("[Image]")


def _localize(text: str) -> str:
    lines = text.split("\n")
    # A lone "Quote:" or "Row 5: ..." can be the author's own words. Translate
    # them only as part of a structure the program itself wrote.
    quote_ends = sum(1 for line in lines if line.strip() == _QUOTE_END)
    in_table = False
    table_seen = False
    out = []
    for line in lines:
        bare = line.strip()
        new = None
        if in_table and bare:
            match = _ROW_RE.fullmatch(bare)
            if match:
                new = _("Row {number}: {cells}").format(
                    number=match.group(1), cells=match.group(2)
                )
            else:
                in_table = False
        if new is None and bare:
            table = _TABLE_RE.fullmatch(bare)
            heading = None if table else _HEADING_RE.fullmatch(bare)
            if table:
                new = _table_line(table)
                in_table = table_seen = True
            elif heading:
                new = _("Heading level {level}: {text}").format(
                    level=heading.group(1), text=heading.group(2)
                )
            elif bare == _TABLE_END and table_seen:
                new = _("End of table.")
            elif bare == _QUOTE_START and quote_ends > 0:
                new = _("Quote:")
            elif bare == _QUOTE_END:
                new = _("End of quote.")
                quote_ends -= 1
        out.append(line if new is None else line.replace(bare, new, 1))
    result = "\n".join(out)
    if "[Image" in result:
        result = _IMAGE_RE.sub(_image_text, result)
    return result


def localize_markers(text) -> str:
    """``text`` with its English structure markers in the interface language."""
    value = str(text or "")
    if not any(hint in value for hint in _HINTS):
        return value
    try:
        return _localize(value)
    except Exception:
        # A catalog with a damaged placeholder must not cost the user the article.
        log.debug("Could not translate the article structure markers", exc_info=True)
        return value
