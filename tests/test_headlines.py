"""Offline RSS, photo metadata and isolation checks with synthetic items."""
import _loader

import asyncio
from datetime import datetime, timedelta
from email.utils import format_datetime
import unittest
from zoneinfo import ZoneInfo

from headlines import ISRAEL_FEED, YWN_FEED, fetch_headlines


NOW = datetime(2025, 6, 15, 8, tzinfo=ZoneInfo("America/New_York"))
JPOST = "https://www.jpost.com/israel-news/"
YWN = "https://www.theyeshivaworld.com/news/"


def rss(*items):
    return ("<rss><channel>" + "".join(items) + "</channel></rss>").encode()


def item(title, url, extra="", when=NOW, desc="An update."):
    return (f"<item><title>{title}</title><link>{url}</link>"
            f"<pubDate>{format_datetime(when)}</pubDate>"
            f"<description><![CDATA[{desc}]]></description>{extra}</item>")


def ywn(title, tag="Pinned Top"):
    return item(title, YWN + title + ".html", f"<category>{tag}</category>")


class HeadlinesTests(unittest.IsolatedAsyncioTestCase):
    async def collect(self, feeds):
        self.calls = []

        async def fetch(url):
            self.calls.append(url)
            reply = feeds[url]
            if isinstance(reply, BaseException):
                raise reply
            return reply

        return await fetch_headlines(fetch, NOW)

    async def test_two_sources_and_image_sources(self):
        photo = "https://images.jpost.com/image/upload/c_fill,h_2000,w_3000/photo"
        stories = await self.collect({
            ISRAEL_FEED: rss(item("Test &amp; update", JPOST + "story",
                                  desc=f"<img src='{photo}'><br/>A &amp; B.")),
            YWN_FEED: rss(ywn("Breaking", "Headlines &amp; Breaking News"),
                          ywn("Lead", "Pinned Top II")),
            YWN + "Lead.html": b'<head><meta content="https://www.theyeshivaworld.com/'
                               b'wp-content/uploads/lead.jpg" property="og:image"></head>',
            YWN + "Breaking.html": TimeoutError(),
        })
        self.assertEqual([s["category"] for s in stories], ["israel", "ywn", "ywn"])
        israel, lead, other = stories
        self.assertEqual(israel["summary"], "A & B.")
        self.assertEqual(israel["title"], "Test & update")
        self.assertEqual(israel["image"], photo.replace("2000,w_3000", "480,w_720"))
        self.assertEqual(datetime.fromisoformat(israel["published"]), NOW)
        self.assertEqual(lead["title"], "Lead")
        self.assertGreater(lead["priority"], other["priority"])
        self.assertEqual(lead["image"], "https://cdn1.theyeshivaworld.com/wp-content/uploads/lead.jpg")
        self.assertEqual(other["image"], "")
        self.assertNotIn(israel["url"], self.calls)

    async def test_untrusted_or_promotional_items_cannot_trigger_photo_fetches(self):
        tag = "<category>Pinned Top</category>"
        result = await self.collect({
            ISRAEL_FEED: rss(item("Partner", JPOST + "special", "<Sponsored>True</Sponsored>")),
            YWN_FEED: rss(
                ywn("Fundraising"), ywn("Sponsored"), ywn("Donate"), ywn("Other", "LIVE BLOG"),
                item("Spoofed", "https://www.theyeshivaworld.com.bad.example/news/story", tag),
                item("Incorrect", "https://www.theyeshivaworld.com@bad.example/news/story", tag),
                item("Mixed protocol", "http://www.theyeshivaworld.com/news/story", tag),
                item("Appeal", YWN + "offer", tag, desc="Please give to our matching campaign."),
            ),
        })
        self.assertEqual(result, [])
        self.assertCountEqual(self.calls, [ISRAEL_FEED, YWN_FEED])

    async def test_outages_invalid_xml_and_unsafe_images_are_isolated(self):
        for bad in (OSError(), b"not xml", b"<!DOCTYPE rss><rss/>", b"x" * 524289):
            with self.subTest(failure=type(bad)):
                rows = await self.collect({
                    ISRAEL_FEED: bad, YWN_FEED: rss(ywn("News")),
                    YWN + "News.html": b'<meta property="og:image" content="https://bad.example/pic">',
                })
                self.assertEqual([(s["title"], s["image"]) for s in rows], [("News", "")])

    async def test_deduplication_freshness_and_bad_dates(self):
        stories = await self.collect({
            YWN_FEED: TimeoutError(),
            ISRAEL_FEED: rss(
                item("News", JPOST + "one?campaign=one"),
                item("Duplicate link", JPOST + "one?campaign=two"),
                item("NEWS", JPOST + "two"),
                item("Old", JPOST + "old", when=NOW - timedelta(days=3)),
                item("Future", JPOST + "future", when=NOW + timedelta(hours=3)),
                item("Bad date", JPOST + "bad").replace(format_datetime(NOW), "invalid"),
            ),
        })
        self.assertEqual([s["url"] for s in stories], [JPOST + "one"])

    async def test_bounded_photo_lookups_and_supplied_images(self):
        featured = item("Photo", YWN + "pic", "<category>Pinned Top III</category>"
                        '<enclosure url="https://cdn1.theyeshivaworld.com/pic.jpg" type="image/jpeg"/>')
        rows = await self.collect({
            ISRAEL_FEED: rss(), YWN_FEED: rss(featured, *(ywn(str(i)) for i in range(70))),
        })
        self.assertEqual(len(rows), 5)
        self.assertEqual(len(self.calls), 6)
        self.assertNotIn(YWN + "pic", self.calls)
        self.assertTrue(rows[0]["image"])

    async def test_cancellation_propagates(self):
        with self.assertRaises(asyncio.CancelledError):
            await self.collect({ISRAEL_FEED: asyncio.CancelledError(), YWN_FEED: rss()})
