"""Offline fixtures for public community listings."""
import _loader

import json
from datetime import datetime, timedelta, timezone
from email.utils import format_datetime
from unittest import IsolatedAsyncioTestCase
from xml.sax.saxutils import escape

from community import BOCA, BORO, BORO_IMAGE, BRS, CROWN, ET, FL, NY, NYC, SOURCES, YWN, fetch_community


NOW = datetime(2032, 12, 30, 11, 0, tzinfo=ET)


def story(title="Boca Raton Synagogue opens registration for family learning",
          body="A series of classes for local families.", link="https://bocaratonjewishnews.com/news/",
          stamp=NOW, tags="Local"):
    return (f"<item><title>{escape(title)}</title><description>{escape(body)}</description>"
            f"<link>{escape(link)}</link><category>{tags}</category>"
            f"<pubDate>{format_datetime(stamp)}</pubDate></item>")


def rss(*items):
    return ("<rss><channel>" + "".join(items) + "</channel></rss>").encode()


def event(start, slug="class", title="Family Torah study", status=0):
    utc = start.astimezone(timezone.utc)
    return {"scheduling": {"config": {"startDate": utc.isoformat(),
                                    "endDate": (utc + timedelta(hours=1)).isoformat()}},
            "publishedDate": (NOW - timedelta(days=90)).isoformat(), "title": title,
            "slug": slug, "status": status, "location": {"name": "Boca Raton Synagogue"},
            "mainImage": {"url": "https://static.wixstatic.com/media/program.jpg"}}


def wix(*items):
    blob = json.dumps({"platform": {"upcoming": list(items)}})
    return f'<script type="application/json" id="wix-warmup-data">{blob}</script>'.encode()


def listing(title="Boro Park school bus changes", stamp=NOW, link="bus-service",
            image=BORO_IMAGE):
    return f"""<div class="media post-block m-b-xs-30">
        <a href="#"><img src="https://{image}/news/bus.jpg?width=280&amp;height=158" /></a>
        <h3 class="axil-post-title"><a
         href="https://www.boropark24.com/news/{link}">{title}</a></h3>
        <div class="post-metas"><ul><li>{stamp:%b %d %Y}</li>
        <li class="divider">|</li><li>{stamp:%I:%M %p}</li></ul></div>
        <p>Families will get new schedules.... <a href="#">read more</a></p></div>""".encode()


class TestCommunity(IsolatedAsyncioTestCase):
    async def collect(self, fixtures):
        calls = []

        async def fake_fetch(url):
            calls.append(url)
            if url not in fixtures:
                raise TimeoutError()
            return fixtures[url]

        result = await fetch_community(fake_fetch, NOW)
        self.assertCountEqual(calls, SOURCES)
        return result

    async def test_future_programs_local_time_and_errors(self):
        start = NOW + timedelta(days=2, hours=8)
        data = wix(event(start), event(start), event(NOW), event(NOW - timedelta(hours=2)),
                   event(start, "cancelled", status=3), event(start, "../bad"),
                   event(start, "donate", title="Fundraising gala"), event(start + timedelta(days=19)))
        row, = await self.collect({BRS: data, BOCA: b"<broken>", CROWN: b""})
        self.assertIn("7:00 PM ET", row["summary"])
        self.assertEqual(datetime.fromisoformat(row["expires"]), start)
        self.assertEqual(row["image"], "https://static.wixstatic.com/media/program.jpg")
        self.assertEqual(row["region"], FL)
        self.assertEqual(row["category"], "community")

    async def test_recent_brooklyn_local_only(self):
        local = story("New skills program opens at Lubavitcher Yeshiva",
                      "Enrollment is available.", "https://crownheights.info/news/class")
        ny = story("Flatbush eruv service changes", "Local shuls shared a notice.",
                   "https://www.theyeshivaworld.com/news/local")
        unrelated = story("Chicago yeshiva opens new location", "Registration begins.",
                          "https://www.theyeshivaworld.com/news/other")
        rows = await self.collect({CROWN: rss(local), YWN: rss(unrelated, ny)})
        self.assertEqual([row["region"] for row in rows], [NY, NY])
        self.assertEqual(rows[1]["priority"], 5)

    async def test_seasonal_dates_and_wrong_sources(self):
        data = rss(story(body="Study begins on Jan. 1, 2033 at 7:30 p.m."),
                   story(body="Starts Dec. 30 at 9 AM.", link="https://bocaratonjewishnews.com/old"),
                   story(stamp=NOW - timedelta(days=8), link="https://bocaratonjewishnews.com/stale"),
                   story(link="https://bocaratonjewishnews.com.evil.test/bad"),
                   story(link="https://bocaratonjewishnews.com@evil.test/bad"),
                   story(stamp=NOW + timedelta(hours=1), link="https://bocaratonjewishnews.com/future"))
        row, = await self.collect({BOCA: data})
        self.assertEqual(row["expires"], "2033-01-01T19:30:00-05:00")
        self.assertEqual(row["source"], SOURCES[BOCA])

    async def test_filters(self):
        rows = await self.collect({BOCA: rss(*[story(t) for t in (
            "Kosher restaurant opens in Boca", "Boca Yeshiva fundraising dinner",
            "NYPD investigation after Flatbush yeshiva crash", "Election in Miami",
            "Boca supermarket opens new location", "Yeshiva opens school in Denver",
            "Chabad Boca annual campaign", "Jewish school in Miami donor raffle",
        )], story(tags="Sponsored Content"))})
        self.assertEqual(rows, [])

    async def test_malformed_dates_dedup_and_images(self):
        valid = story(body='<img src="https://other.test/a.png">Classes begin in Boca.')
        data = rss("<item/>", story(body="Starts February 31."), valid, valid)
        row, = await self.collect({BOCA: data})
        self.assertEqual(row["summary"], "Classes begin in Boca.")
        self.assertEqual(row["image"], "")

    async def test_date_repeated_in_title_and_detail(self):
        row, = await self.collect({BOCA: rss(story(
            title="Boca synagogue hosts a public family class Jan. 1",
            body='<img src="https://bocaratonjewishnews.com/photo.jpg">'
                 'Families are invited to join the session on January 1 at 4 p.m.'
        ))})
        self.assertEqual(row["expires"], "2033-01-01T16:00:00-05:00")
        self.assertEqual(row["image"], "https://bocaratonjewishnews.com/photo.jpg")

    async def test_unrelated_location_and_old_time(self):
        rows = await self.collect({CROWN: rss(
            story("Chicago Jewish school opens registration", link="https://crownheights.info/example"),
            story("Tonight in Crown Heights, a youth program at Chabad",
                  link="https://crownheights.info/expired", stamp=NOW - timedelta(days=1)))})
        self.assertEqual(rows, [])

    async def test_all_unavailable(self):
        self.assertEqual(await self.collect({BRS: b"no events", BOCA: b"<!DOCTYPE rss><rss/>"}), [])

    async def test_boro_requires_dated_local_actionable_item(self):
        data = (b"<!DOCTYPE html>" + listing(stamp=NOW - timedelta(days=15), link="expired")
                + listing(stamp=NOW + timedelta(hours=1), link="future")
                + listing(title="National education summit opens", link="national")
                + listing(title="Boro Park restaurant opening", link="commercial")
                + listing(link="external?redirect=anywhere") + listing())
        row, = await self.collect({BORO: data})
        self.assertEqual(row["published"], NOW.isoformat())
        self.assertEqual(row["region"], NY)
        self.assertEqual(row["image"], f"https://{BORO_IMAGE}/news/bus.jpg?width=280&height=158")
        self.assertNotIn("read more", row["summary"])

    async def test_nyc_services_and_duplicate_story(self):
        brooklyn = story("Flatbush synagogue opens new program",
                         link="https://www.theyeshivaworld.com/news/local")
        eligible = story("NYC school benefits change for yeshiva students",
                         link="https://www.theyeshivaworld.com/news/city")
        other = story("NYC gala for Jewish education opens",
                      link="https://www.theyeshivaworld.com/news/other")
        rows = await self.collect({NYC: rss(brooklyn, eligible, other), YWN: rss(brooklyn)})
        self.assertEqual(len(rows), 2)
        self.assertTrue(all(r["region"] == NY for r in rows))

    async def test_external_image_and_doc_types(self):
        row, = await self.collect({BORO: listing(image="untrusted.test")})
        self.assertFalse(row["image"])
        dtd = '<!DOCTYPE rss [<!ENTITY sample "text">]>'
        self.assertEqual(await self.collect({
            BOCA: dtd.encode() + rss(story()), CROWN: dtd.encode("utf-16"),
            BORO: dtd.encode() + listing(), BRS: dtd.encode() + wix(event(NOW + timedelta(days=1))),
        }), [])
