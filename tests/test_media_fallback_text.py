# Copyright (c) serrebidev and contributors
# This file is part of BlindRSS
# SPDX-License-Identifier: MIT

"""<video>/<audio> fallback content never reaches reader text."""

import os
import sys
import unittest

REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if REPO_ROOT not in sys.path:
    sys.path.insert(0, REPO_ROOT)

from core.utils import html_to_text  # noqa: E402

MP4 = "https://www.windowslatest.com/wp-content/uploads/2026/09/Code-in-the-new-Copilot-app.mp4"


class MediaFallbackTextTests(unittest.TestCase):
    def test_wordpress_video_fallback_link_is_dropped(self):
        # Windows Latest report (2026-11-30): WordPress [video] shortcodes put
        # a bare <a href=x.mp4>x.mp4</a> fallback inside <video>.
        html = (
            "<p>Microsoft says the new app lets everyone build their own solutions.</p>"
            '<div style="width: 696px;" class="wp-video">'
            '<video class="wp-video-shortcode" preload="metadata" controls="controls">'
            f'<source type="video/mp4" src="{MP4}?_=2" /><a href="{MP4}">{MP4}</a></video></div>'
            "<p>Being able to read and write individual lines of code, that era is behind us.</p>"
            '<audio controls><source src="https://example.com/a.mp3">'
            '<a href="https://example.com/a.mp3">https://example.com/a.mp3</a></audio>'
            "<p>Closing paragraph.</p>"
        )
        text = html_to_text(html)
        self.assertNotIn(".mp4", text)
        self.assertNotIn(".mp3", text)
        self.assertIn("build their own solutions.", text)
        self.assertIn("that era is behind us.", text)
        self.assertIn("Closing paragraph.", text)


if __name__ == "__main__":
    unittest.main()
