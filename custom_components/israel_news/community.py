"""Public local news and synagogue programs. Only the fixed listing URLs are fetched."""

import asyncio
import calendar
from datetime import date, datetime, time, timedelta
from email.utils import parsedate_to_datetime
from html import unescape
import json
import re
from urllib.parse import urlsplit
from xml.etree import ElementTree
from zoneinfo import ZoneInfo

ET = ZoneInfo("America/New_York")
FL, NY = "South Florida", "Brooklyn"
BRS = "https://www.brsonline.org/event-list"
BOCA = "https://bocaratonjewishnews.com/feed/"
CROWN = "https://crownheights.info/category/crown-heights-news/feed/"
YWN = "https://www.theyeshivaworld.com/feed"
NYC = "https://www.theyeshivaworld.com/news/category/nyc/feed"
BORO = "https://www.boropark24.com/news/category/breaking"
BORO_IMAGE = "d2hznbomsf2d97.cloudfront.net"
SOURCES = {BRS: "Boca Raton Synagogue", BOCA: "Boca Raton Jewish News",
           CROWN: "CrownHeights.info", YWN: "Yeshiva World News",
           NYC: "Yeshiva World News", BORO: "Boro Park 24"}

_FL = re.compile(r"\b(boca(?: raton)?|west boca|palm beach|delray beach|boynton beach|"
                 r"deerfield beach|hollywood,? fl(?:orida)?|miami(?: beach)?|aventura|"
                 r"(?:fort|ft\.?) lauderdale|north miami beach|broward|south florida)\b", re.I)
_NY = re.compile(r"\b(brooklyn|boro(?:ugh)? park|flatbush|crown heights|midwood|"
                 r"bensonhurst|mill basin|bushwick|sheepshead bay|canarsie|"
                 r"williamsburg,? (?:brooklyn|ny))\b", re.I)
_COMMUNITY = re.compile(
    r"\b(yeshiv\w*|chabad|jewish|orthodox|frum|shul|synagogue|shabb(?:at|os)|"
    r"torah|shiur\w*|mikv[ae]\w*|eruv|chesed|bik[ku]r cholim|hatz[oa]l\w*|"
    r"jcc|beis|bais|beit|gemach|kosher|kashru[st]|kollel|minyan\w*|kinderlach|"
    r"friendship circle|yom tov|siyum\w*|chassid\w*|lubavitch\w*)\b", re.I)
_LOCAL_ORG = re.compile(r"\b(friendship circle|lubavitcher yeshiva|chjcc|"
                        r"bais rivkah|crown heights jewish community council)\b", re.I)
_SERVICE = re.compile(
    r"\b(program\w*|registr\w+|enroll\w*|expand\w*|expansion|opens?|opening|"
    r"classes|class|shiur\w*|study|learning|workshop\w*|services?|training|"
    r"sign[ -]?ups?|camp|scholarship\w*|apply|applications?|deadline|siyum\w*|"
    r"community (?:event|meeting|center|conversation)|volunteer\w*|assistance|"
    r"support group|hosts?|invites?|inviting|available|offers?|launch\w*|"
    r"distribution|free meals|food pantry|advisory|recall|closures?|cancel\w*|"
    r"changes?|suspend\w*|reopen\w*|relocat\w*|renovat\w*|summer|schedule\w*|"
    r"benefits?|tuition|childcare|vouchers?|school bus(?:es)?|minyanim)\b", re.I)
_EXCLUDE = re.compile(
    r"\b(ads?|advert\w*|sponsor\w*|paid (?:post|content)|communicated content|"
    r"fundrais\w*|fund[ -]raising|appeal|matching|campaign|phone bank|donat\w*|raffle|auction|"
    r"sale|deals?|discount|coupon|promot\w*|order now|restaurant|cafe|pizza|menu|"
    r"bakery|catering|recipe\w*|dinner|gala|real estate|condo|"
    r"arrest\w*|police|crash\w*|suspect\w*|attack\w*|shot|shooting|assault\w*|"
    r"crime|burglary|stabb\w*|robber\w*|stolen|scam|mugging|theft|"
    r"injur\w*|killed|murder\w*|obituary|passed away|levaya\w*|petira\w*|"
    r"wedding|engagement|maz[ae]l tov|photo gallery|photos|video|recap|"
    r"celebrated|welcomed|held yesterday|last (?:week|night)|election\w*)\b|"
    r"\b(?:https?://|www\.)|[\w.+-]+@[\w.-]+|\b\d{3}[-. ]\d{3}[-. ]\d{4}\b", re.I)
_DATE = re.compile(
    r"\b(jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|jun(?:e)?|jul(?:y)?|"
    r"aug(?:ust)?|sept?(?:ember)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)"
    r"\.?\s+(\d{1,2})(?:th|st|rd|nd)?\b(?:,?\s+(20\d\d)\b)?", re.I)
_CLOCK = re.compile(r"\b(1[0-2]|[1-9])(?::([0-5]\d))?\s*([ap])\.?m\b", re.I)


def _clean(raw):
    raw = re.sub(r"(?is)<(script|style)\b.*?</\1\s*>", " ", raw)
    return " ".join(unescape(re.sub(r"<[^>]*>", " ", raw)).split())


def _safe(link, host):
    if not isinstance(link, str) or not link.startswith(f"https://{host}/"):
        return ""
    if re.search(r'[\s<>"\\\x00-\x1f]', link):
        return ""
    return link if urlsplit(link).path != "/" else ""


def _result(src, title, summary, url, image, published, expires, region, priority):
    return {"title": title, "summary": summary, "source": SOURCES[src], "url": url,
            "image": image, "published": published.isoformat(), "expires": expires.isoformat(),
            "region": region, "category": "community", "priority": priority}


def _wix_events(value):
    if isinstance(value, dict):
        if "scheduling" in value and "slug" in value:
            yield value
        else:
            for child in value.values():
                yield from _wix_events(child)
    elif isinstance(value, list):
        for child in value:
            yield from _wix_events(child)


def _local(value):
    stamp = datetime.fromisoformat(value)
    if stamp.tzinfo is None:
        raise ValueError("Missing timezone")
    return stamp.astimezone(ET)


def _brs(data, now):
    script = re.search(r"""<script\b[^>]*\bid=["']wix-warmup-data["'][^>]*>(.*?)</script>""",
                       data.decode(), re.I | re.S)
    if not script:
        return
    for event in _wix_events(json.loads(script[1])):
        try:
            config = event["scheduling"]["config"]
            start = _local(config["startDate"])
            end = _local(config["endDate"])
            published = _local(event.get("publishedDate") or event["created"])
            if not (published <= now < start < end and start <= now + timedelta(days=10)):
                continue
            title = _clean(event["title"])
            venue = _clean(event["location"]["name"])
            if (event.get("status") != 0 or config.get("scheduleTbd") or
                    not _FL.search(venue) or not title or _EXCLUDE.search(title) or
                    not re.fullmatch(r"[a-zA-Z0-9_-]+", event["slug"])):
                continue
            link = "https://www.brsonline.org/event-details/" + event["slug"]
            image = _safe((event.get("mainImage") or {}).get("url"), "static.wixstatic.com")
            info = f"{start:%a, %b} {start.day} · {start.strftime('%I:%M %p').lstrip('0')} ET · {venue}"
            yield _result(BRS, title, info, link, image, published, start, FL,
                          5 if start - now < timedelta(days=3) else 4)
        except (KeyError, TypeError, ValueError, AttributeError):
            continue


def _expiry(text, published):
    # A headline can repeat the date without the time found in the description.
    match = _DATE.search(text)
    if match:
        month = list(calendar.month_abbr).index(match[1][:3].title())
        year = int(match[3] or published.year)
        if not match[3] and month == 1 and published.month == 12:
            year += 1
        day = date(year, month, int(match[2]))
        if (day - published.date()).days > 21:
            return None
        for mention in _DATE.finditer(text):
            if (match[1][:3].lower(), match[2]) != (mention[1][:3].lower(), mention[2]):
                continue
            clock = _CLOCK.search(text, mention.end(), mention.end() + 34)
            if clock:
                hour = int(clock[1]) % 12 + (12 if clock[3].lower() == "p" else 0)
                return datetime.combine(day, time(hour, int(clock[2] or 0)), ET)
        return datetime.combine(day + timedelta(days=1), time.min, ET)
    if re.search(r"\b(today|tonight|tomorrow|sunday|monday|tuesday|wednesday|"
                 r"thursday|friday|saturday|this shabb(?:os|at))\b", text, re.I):
        return datetime.combine(published.date() + timedelta(days=1), time.min, ET)
    return published + timedelta(days=3)


def _boro(data, now):
    """Parse only dated article previews. Ignore the rotating sidebar and comments."""
    html = data.decode()
    cards = re.split(r'<div\s+class="media post-block\b[^"]*">', html)[1:41]
    for card in cards:
        # The last listing may be followed by unrelated sidebar content.
        card = card[:6000]
        heading = re.search(r'<h3\b[^>]*>\s*<a\s+href="([^"]+)">(.{1,400}?)</a>\s*</h3>',
                            card, re.S)
        stamp = re.search(r'<li>([A-Za-z]{3} \d{1,2} \d{4})</li>\s*'
                          r'<li class="divider">\|</li>\s*<li>(\d{1,2}:\d{2} [AP]M)</li>', card)
        excerpt = re.search(r'</ul>\s*</div>\s*<p>(.{1,900}?)</p>', card, re.S)
        if not heading or not stamp or not excerpt:
            continue
        link = _safe(unescape(heading[1]), "www.boropark24.com")
        if not re.fullmatch(r"https://www\.boropark24\.com/news/[a-zA-Z0-9_-]+/?", link):
            continue
        try:
            published = datetime.strptime(f"{stamp[1]} {stamp[2]}", "%b %d %Y %I:%M %p").replace(tzinfo=ET)
            title = _clean(heading[2])
            desc = _clean(excerpt[1].split("<a", 1)[0])
            text = f"{title} {desc}"
            if not (title and desc and now - timedelta(days=4) <= published <= now
                    and _NY.search(text) and _SERVICE.search(text) and not _EXCLUDE.search(text)):
                continue
            if not (_COMMUNITY.search(text) or re.search(
                    r"\b(school bus|street closure|sanitation|alternate side parking|"
                    r"bus route|resurfacing|trash collection|water service)\b", text, re.I)):
                continue
            expires = _expiry(text, published)
            if not expires or not now < expires <= now + timedelta(days=11):
                continue
            img = re.search(r'<img\b[^>]*\bsrc="([^"]+)"', card[:heading.start()])
            image = _safe(unescape(img[1]), BORO_IMAGE) if img else ""
            if not image.startswith(f"https://{BORO_IMAGE}/news/"):
                image = ""
            desc = re.sub(r"\.{3,}$", "…", desc)
            yield _result(BORO, title, desc[:230], link, image, published, expires, NY, 4)
        except (TypeError, ValueError, OverflowError):
            continue


def _rss(src, data, now):
    # Reject alternate encodings and DTDs before handing public XML to the parser.
    if b"\x00" in data or b"<!DOCTYPE" in data.upper():
        return
    host = urlsplit(src).hostname
    for item in ElementTree.fromstring(data).findall("./channel/item")[:60]:
        try:
            link = _safe(item.findtext("link"), host)
            published = parsedate_to_datetime(item.findtext("pubDate", ""))
            if not link or not published.tzinfo or not now - timedelta(days=10) <= published <= now:
                continue
            published = published.astimezone(ET)
            title = _clean(item.findtext("title", ""))
            raw = item.findtext("description", "")
            desc = re.split(r"\s+The post |\s+Continue reading|\s+Read more", _clean(raw), maxsplit=1)[0]
            text = f"{title} {desc}"
            tags = " ".join(el.text or "" for el in item.findall("category"))
            if (not title or not desc or not _SERVICE.search(text) or
                    _EXCLUDE.search(text + " " + tags)):
                continue
            if _FL.search(text) and src in (BOCA, YWN):
                region = FL
            elif src == CROWN and (_NY.search(text) or _LOCAL_ORG.search(text)):
                region = NY
            elif src in (YWN, NYC) and _NY.search(text):
                region = NY
            elif (src == NYC and re.search(r"\b(NYC|New York City)\b", title)
                  and re.search(r"\b(yeshiv\w*|Jewish day schools?)\b", text, re.I)
                  and re.search(r"\b(benefits?|tuition|school bus(?:es)?|vouchers?|funding)\b", text, re.I)):
                # Citywide education policies can affect Brooklyn yeshiva families.
                region = NY
            else:
                continue
            if not _COMMUNITY.search(text) and not (src == CROWN and _LOCAL_ORG.search(text)):
                continue
            expires = _expiry(text, published)
            if not expires or expires <= now or expires > now + timedelta(days=11):
                continue
            image = re.search(r"""<img[^>]*\bsrc=["']([^"']+)""", raw, re.I)
            image = _safe(unescape(image[1]), host) if image else ""
            summary = desc if len(desc) <= 230 else desc[:227].rsplit(" ", 1)[0] + "…"
            if summary.endswith("…"):
                sentence = re.search(r"^(.{50,}?[.!?])\s+(?=[A-Z“])", summary)
                if sentence and not _DATE.search(summary[len(sentence[1]):]):
                    summary = sentence[1]
            priority = 5 if re.search(r"\b(recall|closure|deadline|cancelled|canceled|eruv)\b", text, re.I) else 4
            yield _result(src, title, summary, link, image, published, expires, region, priority)
        except (TypeError, ValueError, AttributeError, OverflowError):
            continue


async def fetch_community(fetch, now):
    """Return fresh items independently, with no network access beyond the supplied fetch."""
    now = now.astimezone(ET)

    async def read(src):
        try:
            data = await fetch(src)
            if not data or len(data) > 2_000_000:
                return []
            if src in (BORO, BRS):
                # Only ordinary HTML5 declarations are expected on listing pages.
                if re.search(br"<!ENTITY\b|<!DOCTYPE(?!\s+html\s*>)", data, re.I):
                    return []
                return await asyncio.to_thread(list, _boro(data, now) if src == BORO else _brs(data, now))
            return await asyncio.to_thread(list, _rss(src, data, now))
        except Exception:
            # An unavailable publisher must not remove other publishers' items.
            return []

    groups = await asyncio.gather(*(read(src) for src in SOURCES))
    unique = {}
    for group in groups:
        for item in group:
            unique.setdefault(item["url"], item)
    return list(unique.values())
