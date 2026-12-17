"""Public Boca notices. Fetch only fixed URLs; never follow links in feed items."""

import asyncio
from datetime import date, datetime, time, timedelta
from email.utils import parsedate_to_datetime
from html import unescape
import re
from urllib.parse import urlsplit
from xml.etree import ElementTree as ET

_CITY = "https://myboca.us"
_SWA = "https://www.swa.org"
_ROADS = _CITY + "/1398/Road-Closures"
_PICKUP = _CITY + "/1552/Holiday-Sanitation-Schedule"
_FEEDS = {
    _CITY + "/RSSFeed.aspx?CID=City-Notices-18&ModID=63": ("City Notices", 48),
    _CITY + "/RSSFeed.aspx?CID=Water-Notifications-6&ModID=63": ("Water Notifications", 48),
    _CITY + "/RSSFeed.aspx?CID=Weather-Emergency-Alerts-4&ModID=63": ("Weather Emergency Alerts", 24),
    _CITY + "/RSSFeed.aspx?CID=Sanitation-Schedule-Changes-9&ModID=63": ("Sanitation Schedule Changes", 168),
    _SWA + "/RSSFeed.aspx?ModID=63&CID=Holiday-Collection-10": ("Holiday Collection", 168),
    _SWA + "/RSSFeed.aspx?ModID=63&CID=General-Alerts-12": ("General Alerts", 72),
}
_IMPACT = re.compile(
    r"\b(?:clos(?:ed|ing|ures?)|detours?|outages?|interruptions?|disruptions?|"
    r"advisory|evacuat\w+|boil|flood\w*|warning|watch|suspend\w*|delays?|"
    r"reschedul\w+|service changes?|no (?:trash|waste|collection)|"
    r"(?:pickup|collection|sanitation) (?:schedule|changes?)|water main|low pressure)\b", re.I
)
_PROMO = re.compile(r"\b(?:tickets?|giveaway|sponsor\w*|join us|fundrais\w*|register now|promotion)\b", re.I)
_RANGE = re.compile(r"Proposed Start\s*/\s*End Date:\s*(\d{1,2}/\d{1,2}/\d{2,4})\s*[-–]\s*(\d{1,2}/\d{1,2}/\d{2,4})\b", re.I)
_DAY = timedelta(days=1)


def _text(value):
    plain = unescape(re.sub(r"<[^>]*>", " ", value))
    return " ".join(plain.replace("<", "").replace(">", "").split())


def _notice(title, summary, source, url, published, expires, priority):
    return dict(title=title[:130], summary=summary[:320], source=source, url=url,
                published=published.isoformat(), expires=expires.isoformat(), image="",
                region="Boca", category="boca", priority=priority)


def _alerts(url, raw, now):
    if "<!DOCTYPE" in raw.upper() or "<!ENTITY" in raw.upper():
        raise ValueError("Unexpected RSS declaration")
    channel = ET.fromstring(raw).find("channel")
    expected, lifetime = _FEEDS[url]
    if channel is None or not channel.findtext("title", "").endswith("Alert Center - " + expected):
        raise ValueError("Unexpected Boca alert feed")
    county = url.startswith(_SWA + "/")
    origin = _SWA if county else _CITY
    source = "Palm Beach County SWA" if county else "City of Boca Raton"
    result = []
    for item in channel.findall("item")[:30]:
        title = _text(item.findtext("title", ""))
        summary = _text(item.findtext("description", ""))
        text = title + " " + summary
        if not title or _PROMO.search(text) or not _IMPACT.search(text):
            continue
        try:
            published = parsedate_to_datetime(item.findtext("pubDate", ""))
            if not published.tzinfo:
                continue
            published = published.astimezone(now.tzinfo)
            link = urlsplit(item.findtext("link", "").strip())
        except (TypeError, ValueError, OverflowError):
            continue
        expires = published + timedelta(hours=lifetime)
        if not published <= now < expires:
            continue
        target = origin + "/AlertCenter.aspx"
        hosts = {"www.swa.org", "swa.org"} if county else {"myboca.us", "www.myboca.us"}
        if (link.scheme == "https" and link.netloc.lower() in hosts
                and re.fullmatch(r"/AlertCenter(?:\.aspx|/[\w/-]+)", link.path, re.I)):
            target = link._replace(netloc=urlsplit(origin).netloc).geturl()
        result.append(_notice(title, summary or expected, source, target,
                              published, expires, 4 if lifetime > 48 else 5))
    return result


def _date(text):
    month, day, year = map(int, text.split("/"))
    return date(year + 2000 if year < 100 else year, month, day)


def _roads(raw, now):
    if "Current and Upcoming Road Closures" not in raw:
        raise ValueError("Unexpected closure page")
    rows = []
    parts = re.split(r"<h[23]\b[^>]*>(.*?)</h[23]>", raw, flags=re.I | re.S)
    for heading, body in zip(parts[1::2], parts[2::2]):
        title = _text(heading)
        body = _text(body).split("Contact:")[0]
        dates = _RANGE.search(body)
        if not dates or not title or "Agency:" not in body:
            continue
        try:
            start, end = map(_date, dates.groups())
        except ValueError:
            continue
        # Only surface a newly active or soon-ending project with a concrete impact.
        if not start <= now.date() <= end or min(now.date() - start, end - now.date()) > 7 * _DAY:
            continue
        location = body.partition("Agency:")[0].strip(" .")
        impact = re.search(
            r"\b(?:full road closure|(?:northbound |southbound |eastbound |westbound )?"
            r"(?:shoulder and sidewalk|sidewalk|lane|road) closures?(?: with flaggers)?|"
            r"one lane closed intermittently|traffic shift)\b", body, re.I)
        if not impact:
            continue
        # Use the affected street segment instead of a numbered project property.
        segment = re.search(r"\bclosures? on ([^.]{4,100} between [^.]{4,100})", location, re.I)
        if segment:
            title, location = segment[1].split(" between ", 1)
            location = "Between " + location
        if re.match(r"\d+\s", title) or len(location) > 105:
            continue
        detail = "Watch for intermittent lane closures" if impact[0].lower().startswith("one lane") else impact[0].capitalize()
        hours = re.search(r"hours of operation will be from ([0-9:apm ]+ - [0-9:apm ]+)", body, re.I)
        if hours:
            detail += " during work hours " + hours[1].strip()
        summary = ". ".join(s for s in (location, detail, "Project window through " + end.strftime("%b %d")) if s) + "."
        rows.append(_notice(title, summary, "Boca Raton road work", _ROADS, start,
                            datetime.combine(end + _DAY, time.min, now.tzinfo), 3))
    return sorted(rows, key=lambda item: item["published"], reverse=True)[:3]


def _pickup(raw, now):
    if "Collection Day Changes" not in raw:
        raise ValueError("Unexpected sanitation calendar")
    for row in re.findall(r"<tr\b[^>]*>(.*?)</tr>", raw, re.I | re.S):
        cells = re.findall(r"<td\b[^>]*>(.*?)</td>", row, re.I | re.S)
        if len(cells) != 3:
            continue
        holiday, _, changes = map(_text, cells)
        year = re.search(r"\b20\d\d\b", holiday)
        if not year or not re.search(r"rescheduled to|no collection", changes, re.I):
            continue
        try:
            anchor = int(year[0])
            dates = [_date(f"{md}/{anchor - int(md.startswith('12/') and 'January' in holiday)}")
                     for md in re.findall(r"\b\d{1,2}/\d{1,2}\b", changes)]
        except ValueError:
            continue
        if not dates or max(dates) - min(dates) > 7 * _DAY:
            continue
        # Static calendars give service dates, not publication timestamps.
        # Use the start of the reminder window and expire after the last affected day.
        start = min(dates) - 7 * _DAY
        if start <= now.date() <= max(dates):
            return [_notice("City trash pickup changes", changes, "City of Boca Raton",
                            _PICKUP, start, datetime.combine(max(dates) + _DAY, time.min, now.tzinfo), 4)]
    return []


async def fetch_boca(fetch, now):
    """Read validated public sources independently. An empty feed is a success."""
    async def read(url):
        data = await fetch(url)
        if not data or len(data) > 1_000_000:
            raise ValueError("Invalid Boca response size")
        raw = data.decode("utf-8-sig")
        if url in _FEEDS:
            return _alerts(url, raw, now)
        raw = re.sub(r"<(script|style)\b[^>]*>.*?</\1>", " ", raw, flags=re.I | re.S)
        return (_roads if url == _ROADS else _pickup)(raw, now)

    replies = await asyncio.gather(*(read(url) for url in (*_FEEDS, _PICKUP, _ROADS)),
                                   return_exceptions=True)
    for reply in replies:
        if isinstance(reply, asyncio.CancelledError):
            raise reply
    valid = [reply for reply in replies if isinstance(reply, list)]
    if not valid:
        raise RuntimeError("All Boca notice sources were unavailable")
    unique = {(item["source"], item["title"]): item for items in valid for item in items}
    return sorted(unique.values(), key=lambda item: (item["priority"], item["published"]), reverse=True)
