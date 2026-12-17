"""Integration-independent selection, safety, failure and age regression tests."""
import asyncio
from datetime import datetime, timedelta
from unittest import IsolatedAsyncioTestCase
from unittest.mock import AsyncMock, Mock, patch

import _loader
from test_brief_package import daily as d
from test_brief_package.const import uses_brief, CONF_GROK_API_KEY, CONF_DAILY

NOW = datetime(2026, 12, 17, 10, 0, tzinfo=d.ET)


def item(key, title, region=None, when=NOW, priority=4):
    return dict(category=key, title=title, source="Test feed", url=f"https://example.test/{title}",
                summary="One update.", region=region or key, priority=priority, image="",
                published=when.isoformat())


class DailyTests(IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.brief = d.DailyBrief()
        self.head = self.enterContext(patch.object(d.headlines, "fetch_headlines"))
        self.city = self.enterContext(patch.object(d.boca, "fetch_boca"))
        self.frum = self.enterContext(patch.object(d.community, "fetch_community"))
        self.fetch = AsyncMock(return_value=b"")
        self.fetch.errors = set()
        self.head.return_value = [item(g, g + str(i)) for g in ["israel", "ywn"] for i in range(5)]
        self.city.return_value = [item("boca", "Road"), item("boca", "Trash")]
        self.frum.return_value = [item("community", "Shiur", d.community.FL),
                                  item("community", "Events", d.community.NY)]

    async def test_coverage_and_repeat_filter(self):
        self.head.return_value.insert(0, item("israel", "Non-kosher ice cream launch"))
        self.head.return_value.insert(1, item("israel", "Shiur"))
        result = await self.brief.update(self.fetch, NOW)
        self.assertEqual(result["status"], "ready")
        stories = result["stories"]
        self.assertEqual(len(stories), 8)
        self.assertEqual(len({s["title"] for s in stories}), 8)
        self.assertEqual(tuple(s["category"] for s in stories[:4]), d.GROUPS)
        self.assertFalse(any("ice cream" in s["title"] for s in stories))
        self.assertTrue(all("url" not in s for s in stories))

    async def test_region_diversity_same_source_page(self):
        self.city.return_value[0]["url"] = self.city.return_value[1]["url"]
        result = await self.brief.update(self.fetch, NOW)
        stories = result["stories"]
        self.assertEqual(len({s["region"] for s in stories if s["category"] == "community"}), 2)
        self.assertEqual(len({s["id"] for s in stories if s["category"] == "boca"}), 2)

    async def test_partial_and_stale_expire(self):
        self.city.return_value[0]["expires"] = (NOW + timedelta(minutes=5)).isoformat()
        await self.brief.update(self.fetch, NOW)
        self.city.side_effect = TimeoutError()
        t = NOW + timedelta(minutes=30)
        result = await self.brief.update(self.fetch, t)
        self.assertEqual(result["status"], "partial")
        self.assertEqual(result["cached_groups"], ["boca"])
        self.assertNotIn("Road", [s["title"] for s in result["stories"]])
        self.head.return_value = self.frum.return_value = []
        result = await self.brief.update(self.fetch, t + timedelta(minutes=30))
        self.assertEqual(result["status"], "stale")
        self.assertEqual(result["last_updated"], t.isoformat())
        result = await self.brief.update(self.fetch, t + timedelta(hours=2))
        self.assertEqual((result["status"], result["last_updated"], result["stories"]), ("error", "", []))

    async def test_no_html_and_off_domain_image(self):
        s = item("israel", "<b>Story</b> https://example.org")
        s["image"] = "https://images.jpost.com@other.example/bad"
        result = d.normalize(s, NOW)
        self.assertEqual(result["image"], "")
        self.assertNotIn("https", result["title"])
        self.assertNotIn("<", result["title"])

    async def test_public_requests_fail_closed(self):
        session = Mock()
        read = d.PublicReader(session)
        for url in ("http://myboca.us", "https://example.org", "https://localhost",
                    "https://crownheights.info/anything", "https://www.theyeshivaworld.com/news/../abc"):
            with self.assertRaises(ValueError):
                await read(url)
        session.get.assert_not_called()
        ctx = session.get.return_value
        ctx.__aenter__ = AsyncMock(return_value=Mock(status=302))
        ctx.__aexit__ = AsyncMock(return_value=False)
        with self.assertRaises(OSError):
            await read(d.headlines.YWN_FEED)
        self.assertFalse(session.get.call_args.kwargs["allow_redirects"])
        self.assertEqual(set(session.get.call_args.kwargs["headers"]), {"User-Agent"})

    def test_mode(self):
        self.assertTrue(uses_brief({}))
        self.assertTrue(uses_brief({CONF_DAILY: True, CONF_GROK_API_KEY: "unused"}))
        self.assertFalse(uses_brief({CONF_GROK_API_KEY: "legacy"}))

    async def test_cancellation(self):
        self.head.side_effect = asyncio.CancelledError
        with self.assertRaises(asyncio.CancelledError):
            await self.brief.update(self.fetch, NOW)
