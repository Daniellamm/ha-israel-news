"""Offline checks for public notices and date windows."""
import _loader

from datetime import datetime
import unittest
from zoneinfo import ZoneInfo

import boca


_NOW = datetime(2026, 12, 17, 10, tzinfo=ZoneInfo("America/New_York"))
_FEED = next(iter(boca._FEEDS))
_CHANNEL = "<rss><channel><title>Boca Raton, FL - Alert Center - City Notices</title>{}</channel></rss>"


def alert(name, day=17, link="https://www.myboca.us/AlertCenter.aspx?CID=18"):
    return (f"<item><title>{name}</title><link>{link}</link>"
            f"<pubDate>{day} Dec 2026 09:00:00 -0500</pubDate></item>")


class TestBoca(unittest.IsolatedAsyncioTestCase):
    async def read(self, samples, now=_NOW):
        async def fetch(url):
            if url not in samples:
                raise TimeoutError
            return samples[url].encode()
        return await boca.fetch_boca(fetch, now)

    async def test_rss_mixed(self):
        items = "".join([
            alert("Full road closure"), alert("Full road closure"),
            alert("Free giveaway during road closure"),
            alert("Water main outage", 8), alert("Evacuation", 18),
            alert("Water main break", link="https://example.org/AlertCenter.aspx"),
            alert("Meet your new representatives"),
        ])
        rows = await self.read({_FEED: _CHANNEL.format(items)})
        self.assertEqual([row["title"] for row in rows], ["Full road closure", "Water main break"])
        self.assertEqual(rows[0]["url"], "https://myboca.us/AlertCenter.aspx?CID=18")
        self.assertEqual(rows[1]["url"], "https://myboca.us/AlertCenter.aspx")
        self.assertTrue(all(r["category"] == "boca" and r["region"] == "Boca" for r in rows))

    async def test_empty_channel_and_failure(self):
        self.assertEqual(await self.read({_FEED: _CHANNEL.format("")}), [])
        for samples in [{}, {_FEED: "<html>maintenance</html>"},
                        {_FEED: "<!DOCTYPE rss>" + _CHANNEL.format("")}]:
            with self.assertRaises(RuntimeError):
                await self.read(samples)

    async def test_roads(self):
        html = "<h1>Current and Upcoming Road Closures</h1>"
        for name, stop in [("NW 2nd Ave", "12/18/26"), ("Expired", "12/16/26"), ("Indefinite", "TBD")]:
            html += (f"<h2>{name}</h2>From Yamato Road to Hidden Valley Blvd"
                     f"<p>Agency: City Proposed Start / End Date: 12/7/26 - {stop}</p>"
                     "Lane closures with flaggers. Contact: omitted")
        rows = await self.read({boca._ROADS: html})
        self.assertEqual([row["title"] for row in rows], ["NW 2nd Ave"])
        self.assertIn("Lane closures with flaggers", rows[0]["summary"])
        self.assertNotIn("Contact", rows[0]["summary"])
        self.assertEqual(rows[0]["expires"], "2026-12-19T00:00:00-05:00")

    async def test_pickup_rollover(self):
        html = ("<tr><td>New Year's Day January 1, 2027</td><td>Friday</td>"
                '<td data-th="Collection Day Changes">Friday, 1/1 rescheduled to Thursday, 12/31;'
                "&nbsp;Thursday, 12/31 rescheduled to Wednesday, 12/30</td></tr>")
        self.assertEqual(await self.read({boca._PICKUP: html}), [])
        rows = await self.read({boca._PICKUP: html}, _NOW.replace(day=28))
        self.assertEqual(rows[0]["published"], "2026-12-23")
        self.assertEqual(rows[0]["expires"], "2027-01-02T00:00:00-05:00")
