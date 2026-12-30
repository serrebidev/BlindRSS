# Copyright (c) serrebidev and contributors
# This file is part of BlindRSS
# SPDX-License-Identifier: MIT

import os
import sys
import time
import unittest
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from core import discovery
from core.discovery import is_ytdlp_supported


def setUpModule() -> None:
    # The import of core.discovery loads the extractors and compiles their URL
    # patterns in a thread. The tests need both.
    deadline = time.monotonic() + 60
    while discovery._ytdlp_url_patterns is None and time.monotonic() < deadline:
        time.sleep(0.05)


class YtDlpSupportDetectionTests(unittest.TestCase):
    def test_article_page_with_embeds_is_not_auto_supported(self) -> None:
        # 9to5mac pages commonly embed YouTube/audio players. We should not treat
        # arbitrary article URLs as playable media just because yt-dlp could
        # extract an embedded player after downloading the webpage.
        self.assertFalse(
            is_ytdlp_supported("https://9to5mac.com/2025/12/30/some-article/")
        )

    def test_publisher_articles_are_not_supported(self) -> None:
        # Some publishers have dedicated extractors (e.g. NYTimesArticle, CNN, BBC)
        # but standard news articles should not be treated as playable media.
        self.assertFalse(
            is_ytdlp_supported(
                "https://www.nytimes.com/2026/01/03/world/americas/maduro-last-interview-before-capture.html"
            )
        )
        self.assertFalse(
            is_ytdlp_supported("https://www.cnn.com/2026/01/03/world/example/index.html")
        )
        self.assertFalse(is_ytdlp_supported("https://www.bbc.com/news/world-00000000"))

    def test_publisher_video_pages_are_supported(self) -> None:
        self.assertTrue(
            is_ytdlp_supported(
                "https://www.nytimes.com/video/world/100000009000000/some-video.html"
            )
        )
        self.assertTrue(
            is_ytdlp_supported("https://www.cnn.com/videos/world/2026/01/03/example.cnn")
        )
        self.assertTrue(
            is_ytdlp_supported(
                "https://www.bbc.com/news/av/world-00000000/some-video"
            )
        )

    def test_voxmedia_articles_are_not_supported(self) -> None:
        # VoxMedia's extractor matches most publisher pages (including articles)
        # on sites like The Verge. Don't treat arbitrary articles as playable.
        self.assertFalse(
            is_ytdlp_supported(
                "https://www.theverge.com/tech/854082/lg-cloid-home-robot-fold-laundry-ces"
            )
        )

    def test_voxmedia_video_pages_are_supported(self) -> None:
        self.assertTrue(
            is_ytdlp_supported("https://www.theverge.com/videos/123456/some-video")
        )

    def test_youtube_is_supported(self) -> None:
        self.assertTrue(is_ytdlp_supported("https://www.youtube.com/watch?v=dQw4w9WgXcQ"))

    def test_random_site_is_not_supported(self) -> None:
        self.assertFalse(is_ytdlp_supported("https://example.com/some/path"))

    def test_non_http_scheme_is_not_supported(self) -> None:
        self.assertFalse(is_ytdlp_supported("ftp://example.com/video"))


class YtDlpUrlPatternTests(unittest.TestCase):
    """The pattern list only saves suitable() calls. It must not change an answer."""

    def test_only_an_extractor_whose_pattern_matches_is_asked(self) -> None:
        asked = []

        def extractor(key, valid_url):
            return SimpleNamespace(
                _VALID_URL=valid_url,
                suitable=lambda _url: not asked.append(key),
                ie_key=lambda: key,
            )

        extractors = [
            extractor("One", r"https://one\.example/"),
            extractor("Two", [r"https://2\.example/", r"https://two\.example/"]),
            extractor("EmbedOnly", False),
            extractor("Broken", "("),
        ]
        with (
            patch.object(discovery, "_ytdlp_extractors", extractors),
            patch.object(
                discovery,
                "_ytdlp_url_patterns",
                discovery._compile_ytdlp_url_patterns(extractors),
            ),
        ):
            supported = is_ytdlp_supported.__wrapped__
            self.assertTrue(supported("https://two.example/x"))
            self.assertEqual(asked, ["Two"])
            asked.clear()
            self.assertFalse(supported("https://three.example/x"))
            self.assertEqual(asked, [])

    def test_all_extractors_are_asked_while_the_patterns_are_compiled(self) -> None:
        extractors = [object(), object()]
        with (
            patch.object(discovery, "_ytdlp_extractors", extractors),
            patch.object(discovery, "_ytdlp_url_patterns", None),
        ):
            self.assertIs(discovery._ytdlp_extractors_for("https://example.com/"), extractors)

    def test_no_extractor_of_ytdlp_is_missed(self) -> None:
        self.assertGreater(len(discovery._ytdlp_url_patterns), 1000)
        for url in (
            "https://example.com/some/path",
            "https://www.theverge.com/videos/123456/some-video",
            "https://www.arte.tv/en/videos/088501-000-A/some-video/",
            # Extractors with a suitable() of their own.
            "https://www.youtube.com/watch?v=dQw4w9WgXcQ&list=PL1234567890",
            "https://www.bbc.co.uk/programmes/b00yng5w",
            "https://vimeo.com/channels/keypeele/75629013",
            "https://wykop.pl/link/6912923/some-link",
        ):
            with self.subTest(url=url):
                every = {e for e in discovery._ytdlp_extractors if e.suitable(url)}
                found = {e for e in discovery._ytdlp_extractors_for(url) if e.suitable(url)}
                self.assertEqual(found, every)


if __name__ == "__main__":
    unittest.main()
