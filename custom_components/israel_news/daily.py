"""Compose the read-only Daily Brief. Never pass credentials to public feeds."""
from __future__ import annotations

import asyncio
from datetime import UTC, datetime, time, timedelta
import hashlib
import re
from urllib.parse import urlsplit

from . import boca, community, headlines

ET = community.ET
PERIOD = timedelta(minutes=30)
MAX_AGE = timedelta(hours=2)
GROUPS = ("israel", "ywn", "boca", "community")
FEEDS = {*boca._FEEDS, boca._PICKUP, boca._ROADS, *community.SOURCES,
         headlines.ISRAEL_FEED, headlines.YWN_FEED}
IMAGES = {community.BORO_IMAGE, "images.jpost.com", "cdn1.theyeshivaworld.com", "www.theyeshivaworld.com",
          "static.wixstatic.com", "crownheights.info", "bocaratonjewishnews.com"}
BLOCK = re.compile(r"\b(?:ice cream|non[- ]kosher|restaurant openings?|paid content|"
                   r"advertorial|sponsored post|donate now|fundrais\w*|promo code)\b", re.I)


def safe_url(url, hosts):
    if (not isinstance(url, str) or not url.startswith("https://") or len(url) > 600
            or re.search(r'[\s\x00-\x1f\\<>"\x7f]', url)):
        return ""
    try:
        parts = urlsplit(url)
        return url if parts.netloc in hosts and parts.path.startswith("/") else ""
    except ValueError:
        return ""


def allowed_page(url):
    """Only fixed public feeds or specific publisher article paths can be fetched."""
    if url in FEEDS:
        return True
    if not safe_url(url, {"www.theyeshivaworld.com", "crownheights.info", "bocaratonjewishnews.com"}):
        return False
    parts = urlsplit(url)
    if parts.query or parts.fragment or ".." in parts.path or "%" in parts.path:
        return False
    patterns = {
        "www.theyeshivaworld.com": r"/news/[\w-]+/\d+/[\w.-]+/?",
        "crownheights.info": r"/crown-heights-news/\d+/[\w-]+/?",
        "bocaratonjewishnews.com": r"/(?:\d{4}/\d{2}/\d{2}/)?[\w-]+/?",
    }
    return bool(re.fullmatch(patterns[parts.netloc], parts.path))


class PublicReader:
    """Per-refresh transport with time, size, URL and concurrency limits."""

    def __init__(self, session):
        self.session = session
        self.limit = asyncio.Semaphore(6)
        self.errors = set()

    async def __call__(self, url):
        if not allowed_page(url):
            raise ValueError("Unexpected publication URL")
        try:
            async with self.limit, asyncio.timeout(10):
                async with self.session.get(
                    url, allow_redirects=False, raise_for_status=False,
                    headers={"User-Agent": "Mozilla/5.0 (compatible; HA-DailyBrief/1.1; +https://github.com/Daniellamm/ha-israel-news)"},
                ) as response:
                    if response.status != 200:
                        raise OSError("Publisher unavailable")
                    data = bytearray()
                    for_feed = url in FEEDS
                    async for chunk in response.content.iter_chunked(65536):
                        data.extend(chunk)
                        if not for_feed and (len(data) >= 131072 or b"</head>" in data):
                            break
                        if len(data) > 2_000_000:
                            raise ValueError("Feed too large")
                    if not data:
                        raise ValueError("Empty response")
                    return bytes(data)
        except Exception:
            if url in FEEDS:
                self.errors.add(urlsplit(url).hostname)
            raise


def _when(value):
    result = datetime.fromisoformat(value)
    if not result.tzinfo:
        if len(value) != 10:
            raise ValueError("Ambiguous date")
        return datetime.combine(result.date(), time.min, ET)
    return result.astimezone(ET)


def _text(value, limit):
    text = " ".join(str(value or "").split())
    text = re.sub(r"(?i)(?:https?://|www\.)\S+", "", text)
    text = re.sub(r"[<>\x00-\x1f\u202a-\u202e\u2066-\u2069]", "", text).strip()
    return text if len(text) <= limit else text[:limit-1].rsplit(" ", 1)[0] + "…"


def normalize(row, now):
    group = row["category"]
    published = _when(row["published"])
    expires = (_when(row["expires"]) if row.get("expires") else
               (published.astimezone(UTC) + timedelta(hours=48)).astimezone(ET))
    title = _text(row["title"], 170)
    summary = _text(row.get("summary"), 320)
    if (group not in GROUPS or not title or expires <= now or published > now + timedelta(minutes=10)
            or BLOCK.search(title + " " + summary)):
        return None
    source = _text(row["source"], 50)
    effective = published
    prefix = ""
    if source == community.SOURCES[community.BRS]:
        effective = expires
    elif row.get("url") == boca._ROADS:
        effective = expires - timedelta(seconds=1)
        prefix = "Thru "
    elif row.get("url") == boca._PICKUP:
        effective = published + timedelta(days=7)
        prefix = "From "
    date_label = prefix + effective.strftime("%b ") + str(effective.day)
    if group in ("israel", "ywn") and published.date() == now.date():
        date_label = published.strftime("%I:%M %p").lstrip("0")
    ident = hashlib.sha256((row["url"] + "\n" + title).encode()).hexdigest()[:16]
    return dict(id=ident, category=group, region=_text(row["region"], 28), title=title,
                summary=summary, source=source, published=published.isoformat(),
                expires=expires.isoformat(), date_label=date_label,
                image=safe_url(row.get("image"), IMAGES))


def select(items):
    """Reserve four topics up front and a second region before repeat coverage."""
    chosen = []
    seen = set()
    tokens = []

    def take(group, region=None):
        for item in items:
            if item["category"] != group or (region and item["region"] != region):
                continue
            words = set(re.findall(r"\w+", item["title"].casefold()))
            if (item["id"] in seen or any(words == prior or
                    len({w for w in words & prior if len(w) > 5}) >= 3 or
                    len(words & prior) >= 5 and len(words & prior) / len(words | prior) >= .68
                    for prior in tokens)):
                continue
            chosen.append(item)
            seen.add(item["id"])
            tokens.append(words)
            return True
        return False

    for group in GROUPS:
        take(group)
    present = {s["region"] for s in chosen}
    for region in (community.NY, community.FL):
        if region not in present:
            take("community", region)
    for group in ("boca", "ywn", "israel", "community") * 3:
        if len(chosen) >= 8:
            break
        if sum(s["category"] == group for s in chosen) < 3:
            take(group)
    return chosen


async def _art(fetch, item, url):
    try:
        data = await fetch(url)
        head = data[:131072].decode("utf-8", "replace").partition("</head>")[0]
        item["image"] = safe_url(headlines._Snippet(head).og, IMAGES)
    except Exception:
        pass  # Never hide a useful headline because of a missing photo.


class DailyBrief:
    """Keep the original success time of cached groups during partial outages."""

    def __init__(self):
        self.cache = {}

    async def update(self, fetch, now):
        now = now.astimezone(ET)
        results = await asyncio.gather(
            headlines.fetch_headlines(fetch, now), boca.fetch_boca(fetch, now),
            community.fetch_community(fetch, now), return_exceptions=True)
        by_group = {key: [] for key in GROUPS}
        urls = {}
        for result in results:
            if isinstance(result, asyncio.CancelledError):
                raise result
            if not isinstance(result, list):
                continue
            for row in result:
                try:
                    item = normalize(row, now)
                    if item:
                        by_group[item["category"]].append((int(row["priority"]), item))
                        urls[item["id"]] = row["url"]
                except (ValueError, KeyError, TypeError, OverflowError):
                    continue
        current, cached, available = [], [], []
        for group, pairs in by_group.items():
            if pairs:
                pairs.sort(key=lambda p: (-p[0], p[1]["expires"] if group == "community" else ""))
                values = [p[1] for p in pairs][:12]
                self.cache[group] = (now, values)
                current.append(group)
            elif group in self.cache:
                sync, old = self.cache[group]
                values = [item for item in old if _when(item["expires"]) > now
                          and now.astimezone(UTC) - sync.astimezone(UTC) < MAX_AGE]
                if not values:
                    del self.cache[group]
                    continue
                cached.append(group)
            else:
                continue
            available.extend(values)
        selected = select(available)
        await asyncio.gather(*(_art(fetch, item, urls[item["id"]]) for item in selected
                               if item["category"] == "community" and not item["image"]
                               and item["id"] in urls))
        failures = sorted(getattr(fetch, "errors", ()))
        if not current:
            status = "stale" if selected else "error"
        else:
            status = "ready" if len(current) == len(GROUPS) and not failures else "partial"
        updated = max((stamp for stamp, _ in self.cache.values()), default=None)
        return dict(daily_brief=True, stories=selected, status=status, cached_groups=cached,
                    missing_groups=[k for k in GROUPS if k not in current], failed_hosts=failures,
                    topic="Daily Brief", article="", sources=list(dict.fromkeys(s["source"] for s in selected)),
                    x_intel="", last_error="No current stories" if not current else "",
                    last_updated=updated.isoformat(timespec="seconds") if updated else "",
                    next_fetch=(now.astimezone(UTC) + PERIOD).astimezone(ET).isoformat(timespec="seconds"))
