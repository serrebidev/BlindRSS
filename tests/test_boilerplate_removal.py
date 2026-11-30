# Copyright (c) serrebidev and contributors
# This file is part of BlindRSS
# SPDX-License-Identifier: MIT

import unittest
import sys
import os
sys.path.append(os.getcwd())
from core import article_extractor

class TestBbcPublishedLine(unittest.TestCase):
    URL = "https://www.bbc.co.uk/news/articles/cwg7xp8kx4v5o"
    BODY = "- Published\nCryptocurrency giant Binance said on Thursday."

    def test_bare_line_completed_with_date(self):
        cleaned = article_extractor._postprocess_extracted_text(
            self.BODY, self.URL, "30 October 2026"
        )
        self.assertEqual(
            cleaned,
            "- Published 30 October 2026\nCryptocurrency giant Binance said on Thursday.",
        )

    def test_bare_line_dropped_without_date(self):
        cleaned = article_extractor._postprocess_extracted_text(self.BODY, self.URL)
        self.assertEqual(
            cleaned, "Cryptocurrency giant Binance said on Thursday."
        )

    def test_completed_line_untouched(self):
        text = "- Published 29 October 2026\nBody."
        cleaned = article_extractor._postprocess_extracted_text(text, self.URL)
        self.assertEqual(cleaned, text)

    def test_other_sites_untouched(self):
        cleaned = article_extractor._postprocess_extracted_text(
            self.BODY, "https://example.com/story", "30 October 2026"
        )
        self.assertEqual(cleaned, self.BODY)

    def test_published_date_label_sources(self):
        label = article_extractor._published_date_label
        self.assertEqual(
            label('<script>{"datePublished":"2026-10-30T00:37:59.699Z"}</script>'),
            "30 October 2026",
        )
        self.assertEqual(
            label('<meta property="article:published_time" content="2025-01-05T10:00:00Z">'),
            "5 January 2025",
        )
        self.assertEqual(label("<html><body>no dates</body></html>"), "")
        self.assertEqual(label(""), "")
        self.assertEqual(label('{"datePublished":"not a date"}'), "")


class TestBoilerplateRemoval(unittest.TestCase):
    def test_9to5mac(self):
        text = """
FTC: We use income earning auto affiliate links. More.
You’re reading 9to5Mac — experts who break news about Apple and its surrounding ecosystem, day after day. Be sure to check out our homepage for all the latest news, and follow 9to5Mac on Twitter, Facebook, and LinkedIn to stay in the loop. Don’t know where to start? Check out our exclusive stories, reviews, how-tos, and subscribe to our YouTube channelRyan got his start in journalism as an Editor at MacStories...
Real Content Here.
"""
        cleaned = article_extractor._postprocess_extracted_text(text, "https://9to5mac.com/some-article")
        self.assertNotIn("FTC: We use", cleaned)
        self.assertNotIn("You’re reading 9to5Mac", cleaned)
        self.assertNotIn("subscribe to our YouTube channel", cleaned)
        self.assertIn("Real Content Here", cleaned)
        # "Ryan got his start..." might remain as it was appended to the boilerplate in the user example without newline.
        # My regex handles "subscribe to our YouTube channel" which precedes "Ryan".

    def test_current_9to5_promos(self):
        mac = "Real article.\nWorth checking out on Amazon\n- AirTag\n- AirPods"
        google = "Real article.\nJoin 9to5Google Pro to get more from your favorite site\n- Discord"
        toys = "Real deal.\nYou’re reading 9to5Toys — experts digging up all the latest deals."
        self.assertEqual(
            article_extractor._postprocess_extracted_text(mac, "https://9to5mac.com/story"),
            "Real article.",
        )
        self.assertEqual(
            article_extractor._postprocess_extracted_text(google, "https://9to5google.com/story"),
            "Real article.",
        )
        self.assertEqual(
            article_extractor._postprocess_extracted_text(toys, "https://9to5toys.com/story"),
            "Real deal.",
        )

    def test_postmillennial_support_pitch_removed(self):
        text = "Real final paragraph.\nJoin and support independent free thinkers!\nWe’re independent."
        cleaned = article_extractor._postprocess_extracted_text(
            text, "https://thepostmillennial.com/story"
        )
        self.assertEqual(cleaned, "Real final paragraph.")

    def test_rebel_author_profile_dom_removed(self):
        html = """
        <html><body><article><p>Real article paragraph with enough readable content to extract.</p></article>
        <section class="posts-profile"><p>Reporter biography should not be in the article.</p></section>
        </body></html>
        """
        text = article_extractor._extract_site_specific_text(html, "https://www.rebelnews.com/story")
        self.assertIn("Real article paragraph", text)
        self.assertNotIn("Reporter biography", text)
        
    def test_globalnews(self):
        text = """
By Staff The Canadian Press
Posted December 31, 2025 5:28 pm
1 min read
If you get Global News from Instagram or Facebook - that will be changing. Find out how you can still connect with us.
Hide message barDescrease article font size
Increase article font size
Real Article Content.
"""
        cleaned = article_extractor._postprocess_extracted_text(text, "https://globalnews.ca/news/123")
        self.assertNotIn("By Staff", cleaned)
        self.assertNotIn("Posted December", cleaned)
        self.assertNotIn("1 min read", cleaned)
        self.assertNotIn("If you get Global News", cleaned)
        self.assertNotIn("Hide message bar", cleaned)
        self.assertIn("Real Article Content", cleaned)

    def test_aljazeera(self):
        text = """
Published On 6 Jan 20266 Jan 2026
Click here to share on social media
share2Save
Real Content.
"""
        cleaned = article_extractor._postprocess_extracted_text(text, "https://www.aljazeera.com/news")
        self.assertNotIn("Published On", cleaned)
        self.assertNotIn("Click here to share", cleaned)
        self.assertNotIn("share2Save", cleaned)
        self.assertIn("Real Content", cleaned)

    def test_aljazeera_recommended_stories_list_removed(self):
        # Al Jazeera embeds an inline "Recommended Stories" related-articles widget mid-article.
        text = (
            "First real paragraph before the widget.\n"
            "Recommended Stories\n"
            "list of 3 items- list 1 of 3‘False narrative’: Families challenge Trump’s visa suspension\n"
            "- list 2 of 3Pope Leo, Mamdani send pro-immigrant message\n"
            "- list 3 of 3At 250, America is still deciding who belongs\n"
            "Second real paragraph after the widget."
        )
        cleaned = article_extractor._postprocess_extracted_text(text, "https://www.aljazeera.com/news/x")
        self.assertIn("First real paragraph", cleaned)
        self.assertIn("Second real paragraph", cleaned)
        self.assertNotIn("list of 3 items", cleaned)
        self.assertNotIn("- list 1 of 3", cleaned)
        self.assertNotIn("Recommended Stories", cleaned)
        self.assertNotIn("America is still deciding who belongs", cleaned)

    def test_bbc(self):
        text = """
ShareSave
Ana Faguyon Capitol Hill
ShareSave
Real Content.
"""
        cleaned = article_extractor._postprocess_extracted_text(text, "https://www.bbc.com/news/articles/cgl8y4gx9lyo")
        self.assertNotIn("ShareSave", cleaned)
        self.assertIn("Real Content", cleaned)

    def test_canada(self):
        text = """
Advertisement 1
This advertisement has not loaded yet, but your article continues below.
Author of the article:
Randi MannPublished Jan 06, 2026 • 6 minute read
Join the conversation
Real Content.
Read More
African safari: Sleep under the stars...
Article content
Share this article in your social network
Trending
Latest National Stories
"""
        cleaned = article_extractor._postprocess_extracted_text(text, "https://o.canada.com/travel")
        self.assertNotIn("Advertisement 1", cleaned)
        self.assertNotIn("This advertisement has not loaded", cleaned)
        self.assertNotIn("Author of the article", cleaned)
        self.assertNotIn("Join the conversation", cleaned)
        self.assertNotIn("Read More", cleaned)
        self.assertNotIn("Trending", cleaned)
        self.assertIn("Real Content", cleaned)

    def test_castanet(self):
        text = """
- Child killed by three dogsNova Scotia - 10:07 am
- Urged to approve a pipelineCanada - 10:04 am
Real Content.
"""
        cleaned = article_extractor._postprocess_extracted_text(text, "http://www.castanet.net/rss/page-3.xml")
        self.assertNotIn("Child killed by three dogs", cleaned)
        self.assertIn("Real Content", cleaned)

    def test_bloomberg_page_chrome_removed(self):
        text = """
Australia Says Weighing All Options After Unjustified Tariffs - Bloomberg
===============
[Skip to content](http://www.bloomberg.com/news/articles/2026-02-22/australia-says-weighing-all-options-after-unjustified-tariffs#that-jump-content--default)
[Bloomberg the Company & Its Products The Company & its Products](https://www.bloomberg.com/company/)
US Edition
[](http://www.bloomberg.com/)
[Subscribe](https://www.bloomberg.com/subscriptions?in_source=nav-mobileweb)
[Technology](http://www.bloomberg.com/technology?source=eyebrow)
Australia Says Weighing All Options After Unjustified Tariffs
===============================================================
Gift this article
Add us on Google
[Contact us: Provide news feedback or report an error](https://www.bloomberg.com/help/question/submit-feedback-news-coverage/)
[Confidential tip? Send a tip to our reporters](https://www.bloomberg.com/tips/)
[Site feedback: Take our Survey](https://bmedia.iad1.qualtrics.com/jfe/form/xyz)
By [Angus Whitley](http://www.bloomberg.com/authors/AEaJLmK35vQ/angus-whitley)
February 22, 2026 at 4:18 AM UTC
Save
Translate
Australia's government said it will examine all options after tariffs were imposed.
Officials said they are working closely with their embassy in Washington.
[Before it's here, it's on the Bloomberg Terminal LEARN MORE](https://www.bloomberg.com/professional/solution/bloomberg-terminal-learn-more/)
### More From Bloomberg
[Home](https://www.bloomberg.com/)[BTV+](https://www.bloomberg.com/live)
[Terms of Service](http://www.bloomberg.com/news/articles/2026-02-22/australia-says-weighing-all-options-after-unjustified-tariffs)
2026 Bloomberg L.P. All Rights Reserved.
"""
        cleaned = article_extractor._postprocess_extracted_text(
            text,
            "https://www.bloomberg.com/news/articles/2026-02-22/australia-says-weighing-all-options-after-unjustified-tariffs",
        )
        self.assertIn("Australia's government said it will examine all options", cleaned)
        self.assertIn("Officials said they are working closely", cleaned)
        self.assertNotIn("Skip to content", cleaned)
        self.assertNotIn("Contact us: Provide news feedback", cleaned)
        self.assertNotIn("By [Angus Whitley]", cleaned)
        self.assertNotIn("Save", cleaned)
        self.assertNotIn("Translate", cleaned)
        self.assertNotIn("Before it's here, it's on the Bloomberg Terminal", cleaned)
        self.assertNotIn("More From Bloomberg", cleaned)
        self.assertNotIn("All Rights Reserved", cleaned)

    def test_bloomberg_takeaways_removed(self):
        text = """
Japan's Ruling Party Tax Chief Calls US Tariff Situation Messy - Bloomberg
===============================================================
By [Sakura Murakami](http://www.bloomberg.com/authors/AXPm08xOzlY/sakura-murakami)
February 22, 2026 at 5:56 AM UTC
Save
Translate
### **Takeaways** by Bloomberg AI[Subscribe](http://www.bloomberg.com/subscriptions)
A heavyweight of Japan's ruling Liberal Democratic Party called US tariffs a real mess.
Onodera said the policy response had become chaotic.
[Before it's here, it's on the Bloomberg Terminal LEARN MORE](https://www.bloomberg.com/professional/solution/bloomberg-terminal-learn-more/)
[Home](https://www.bloomberg.com/)[BTV+](https://www.bloomberg.com/live)
"""
        cleaned = article_extractor._postprocess_extracted_text(
            text,
            "https://www.bloomberg.com/news/articles/2026-02-22/japan-s-ruling-party-tax-chief-calls-us-tariff-situation-messy",
        )
        self.assertIn("A heavyweight of Japan's ruling Liberal Democratic Party", cleaned)
        self.assertIn("Onodera said the policy response", cleaned)
        self.assertNotIn("### **Takeaways** by Bloomberg AI", cleaned)
        self.assertNotIn("Save", cleaned)
        self.assertNotIn("Before it's here, it's on the Bloomberg Terminal", cleaned)

    def test_bloomberg_plain_author_and_updated_on_removed(self):
        text = """
NASA Delays Moon Mission to Fix Rocket, Rules Out March Launch - Bloomberg
===============================================================
Gift this article
Add us on Google
[Contact us: Provide news feedback or report an error](https://www.bloomberg.com/help/question/submit-feedback-news-coverage/)
[Confidential tip? Send a tip to our reporters](https://www.bloomberg.com/tips/)
[Site feedback: Take our Survey](https://bmedia.iad1.qualtrics.com/jfe/form/xyz)
By Bloomberg News
February 21, 2026 at 4:33 PM UTC
Updated on
February 21, 2026 at 5:05 PM UTC
Save
Translate
### **Takeaways** by Bloomberg AI[Subscribe](http://www.bloomberg.com/subscriptions)
NASA is preparing to remove the rocket from the launch pad.
The agency said the rollout back to the hangar is needed for repairs.
[Before it's here, it's on the Bloomberg Terminal LEARN MORE](https://www.bloomberg.com/professional/solution/bloomberg-terminal-learn-more/)
"""
        cleaned = article_extractor._postprocess_extracted_text(
            text,
            "https://www.bloomberg.com/news/articles/2026-02-21/nasa-likely-to-delay-moon-mission-after-newly-found-rocket-issue",
        )
        self.assertIn("NASA is preparing to remove the rocket", cleaned)
        self.assertIn("The agency said the rollout back to the hangar", cleaned)
        self.assertNotIn("By Bloomberg News", cleaned)
        self.assertNotIn("Updated on", cleaned)
        self.assertNotIn("Translate", cleaned)
        self.assertNotIn("Takeaways", cleaned)
        self.assertNotIn("Before it's here, it's on the Bloomberg Terminal", cleaned)

    def test_bloomberg_header_block_beyond_140_paragraphs(self):
        filler = "\n".join([f"Menu line {i}" for i in range(160)])
        text = f"""
Vietnam Says Trump Will Let Nation Access Restricted Technology - Bloomberg
===============================================================
{filler}
Gift this article
Add us on Google
[Contact us: Provide news feedback or report an error](https://www.bloomberg.com/help/question/submit-feedback-news-coverage/)
[Confidential tip? Send a tip to our reporters](https://www.bloomberg.com/tips/)
[Site feedback: Take our Survey](https://bmedia.iad1.qualtrics.com/jfe/form/xyz)
By [Nguyen Dieu Tu Uyen](http://www.bloomberg.com/authors/AOZaInH7DNQ/nguyen-dieu-tu-uyen)
February 21, 2026 at 4:31 AM UTC
Save
Translate
Main article paragraph one.
Main article paragraph two.
[Before it's here, it's on the Bloomberg Terminal LEARN MORE](https://www.bloomberg.com/professional/solution/bloomberg-terminal-learn-more/)
"""
        cleaned = article_extractor._postprocess_extracted_text(
            text,
            "https://www.bloomberg.com/news/articles/2026-02-21/vietnam-says-trump-will-let-nation-access-restricted-technology",
        )
        self.assertIn("Main article paragraph one.", cleaned)
        self.assertIn("Main article paragraph two.", cleaned)
        self.assertNotIn("Contact us: Provide news feedback", cleaned)
        self.assertNotIn("By [Nguyen Dieu Tu Uyen]", cleaned)
        self.assertNotIn("Translate", cleaned)
        self.assertNotIn("Before it's here, it's on the Bloomberg Terminal", cleaned)

    def test_leading_social_share_buttons_are_stripped(self):
        # fraservalleytoday.ca (and many CMSes) prefix the body with a row of
        # share buttons; a screen reader otherwise reads four junk labels before
        # the story, which reads as "full text didn't load".
        text = (
            "Share on Facebook\nShare on Bluesky\nShare on X\nCopy Link\n"
            "TORONTO — A’ja Wilson and Jackie Young combined for 50 points.\n"
            "The Tempo have now lost three straight games."
        )
        cleaned = article_extractor._postprocess_extracted_text(
            text, "https://fraservalleytoday.ca/2026/07/20/story/"
        )
        self.assertTrue(cleaned.startswith("TORONTO — A’ja Wilson"))
        self.assertNotIn("Share on Facebook", cleaned)
        self.assertNotIn("Copy Link", cleaned)
        self.assertIn("lost three straight games", cleaned)

    def test_social_share_strip_spares_real_prose(self):
        # A real sentence that merely opens with "Share"/"Facebook" must survive.
        keep = "Share your thoughts about the game in the comments below.\nSecond line."
        self.assertEqual(
            article_extractor._postprocess_extracted_text(keep, "https://example.com/x"),
            keep,
        )
        fb = "Facebook announced a policy change today affecting millions of users."
        self.assertEqual(
            article_extractor._postprocess_extracted_text(fb, "https://example.com/y"),
            fb,
        )

    def test_sky_news_related_sections_are_removed(self):
        text = (
            "The last paragraph of the article remains available.\n"
            "More from Sky News entertainment:\n"
            "Celebrity headline that belongs to a related-story widget\n"
            "More from Sky News:\n"
            "Another related-story headline"
        )
        cleaned = article_extractor._postprocess_extracted_text(
            text, "https://news.sky.com/story/example-13584148"
        )
        self.assertEqual(cleaned, "The last paragraph of the article remains available.")

    def test_sky_related_section_rule_does_not_apply_to_other_hosts(self):
        text = "Article body.\nMore from Sky News:\nA legitimate quoted heading."
        self.assertEqual(
            article_extractor._postprocess_extracted_text(text, "https://example.com/story"),
            text,
        )

    def test_sky_flattened_inline_widget_line_removed_mid_body(self):
        # Brandon's report, 2026-11-29: the inline widget flattens to
        # one line — label, colon, headlines run together — mid-body.
        # Only that line goes; the story continues after it. Ported
        # from BlindRSS-Rust v0.1.127 (cross-version parity rule).
        text = (
            "In a post on X, the spokesperson said the department had no record of the report.\n"
            "More from Sky News: Musk pledges SpaceX shares for every American child "
            "Stadium-sized crater left in asteroid after NASA test\n"
            "The Iranian Foreign Ministry did not immediately respond to a request for comment."
        )
        cleaned = article_extractor._postprocess_extracted_text(
            text,
            "https://news.sky.com/story/spacex-rejects-report-starlink-was-used-by-iran-against-us-forces-13618113",
        )
        self.assertNotIn("More from Sky News", cleaned)
        self.assertNotIn("Stadium-sized crater", cleaned)
        self.assertIn("no record of the report", cleaned)
        self.assertIn("Iranian Foreign Ministry", cleaned)
        # Sky-only: another host keeps its text.
        self.assertEqual(
            article_extractor._postprocess_extracted_text(text, "https://example.com/story"),
            text,
        )
        # A prose line that merely mentions the label mid-sentence stays.
        prose = "The presenter said there would be more from Sky News: coverage continues after the break."
        self.assertEqual(
            article_extractor._postprocess_extracted_text(prose, "https://news.sky.com/story/example-1"),
            prose,
        )

if __name__ == '__main__':
    unittest.main()
