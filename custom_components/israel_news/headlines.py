"""Read public Israel and YWN headlines. All HTTPS access is caller supplied."""

import asyncio
from datetime import UTC, timedelta
from email.utils import parsedate_to_datetime
from html.parser import HTMLParser
import re
from urllib.parse import urlsplit
from xml.etree import ElementTree as ET


ISRAEL_FEED = "https://www.jpost.com/rss/rssfeedsisraelnews.aspx"
YWN_FEED = "https://www.theyeshivaworld.com/news/category/headlines-breaking-stories/feed"
_SOURCES = {
    "israel": (ISRAEL_FEED, "The Jerusalem Post", "Israel", "images.jpost.com"),
    "ywn": (YWN_FEED, "Yeshiva World News", "Yeshiva World News", "www.theyeshivaworld.com"),
}
_MAX_ITEMS = 5
_AD = re.compile(
    r"\b(?:advertis(?:ement|ing)|advertorial|sponsored|paid (?:post|content|promotion)|"
    r"promotional|partner content|brand studio|press release|promo code|coupon|"
    r"register (?:now|today)|sign up (?:now|today)|shop now|buy now|discount|"
    r"enter to win|limited.time offer|free trial|raffle|fund.?rais\w*|donate|donations? needed|"
    r"matching campaign|urgent appeal|help (?:raise|support|save)|please (?:give|help)|"
    r"chesed.?fund|charidy|gofundme|dryveup|rayze|givechak|kupat ha.ir)\b",
    re.I,
)
_PIN = re.compile(r"pinned top(?: (?:[ivx]+|[1-9]))?", re.I)


class _Snippet(HTMLParser):
    """Read feed text or the lead photo without rendering article HTML."""

    def __init__(self, html):
        super().__init__()
        self.text = []
        self.image = ""
        self.og = ""
        self.hidden = False
        self.feed(html)
        self.close()

    def handle_starttag(self, tag, attrs):
        data = dict(attrs)
        if tag in {"script", "style"}:
            self.hidden = True
        elif tag in {"br", "p", "div"}:
            self.text.append(" ")
        elif tag == "img" and not self.image:
            self.image = data.get("src") or ""
        elif tag == "meta" and (data.get("property") or "").lower() == "og:image":
            self.og = self.og or data.get("content") or ""

    def handle_endtag(self, tag):
        if tag in {"script", "style"}:
            self.hidden = False

    def handle_data(self, value):
        if not self.hidden:
            self.text.append(value)

    def plain(self):
        return " ".join("".join(self.text).split())


def _safe_url(value, host, prefix="/"):
    """Restrict even the article links used for the optional photo lookup."""
    if not value or len(value) > 2048 or "\\" in value or any(c.isspace() for c in value):
        return ""
    try:
        url = urlsplit(value)
    except ValueError:
        return ""
    if (url.scheme != "https" or url.netloc != host or not url.path.startswith(prefix)
            or not value.isprintable() or ".." in url.path.split("/")):
        return ""
    return url._replace(fragment="").geturl()


def _photo(value, host):
    if host == "images.jpost.com":
        url = _safe_url(value, host)
        # Retain the feed photo and aspect ratio without requesting print resolution.
        def scaled(match):
            height, width = map(int, match.groups())
            if width <= 720:
                return match.group()
            return f"h_{max(1, round(720 * height / width))},w_720/"

        return re.sub(r"h_([0-9]{1,5}),w_([0-9]{1,5})/", scaled, url, count=1)
    # Publisher redirects upload URLs to this CDN. Keep both hosts explicit.
    cdn = "cdn1.theyeshivaworld.com"
    url = _safe_url(value, host) or _safe_url(value, cdn)
    if url and urlsplit(url).path.startswith("/wp-content/uploads/"):
        return urlsplit(url)._replace(netloc=cdn).geturl()
    return url


def _summary(text):
    text = re.sub(r"\s*\[(?:…|\.\.\.)\]$", "", text).strip()
    if len(text) <= 240:
        return text
    sentence = re.search(r"^.{50,237}?[.!?](?=\s)", text)
    if sentence:
        return sentence.group()
    return text[:237].rsplit(" ", 1)[0].rstrip(",;:") + "…"


def _item(item, category, now):
    feed, source, region, photo_host = _SOURCES[category]
    is_ywn = category == "ywn"
    url = _safe_url((item.findtext("link") or "").strip(), urlsplit(feed).hostname,
                    "/news/" if is_ywn else "/israel-news/")
    if not url:
        return None
    url = url.split("?", 1)[0]
    published = parsedate_to_datetime(item.findtext("pubDate") or "")
    if published.tzinfo is None:
        return None
    published = published.astimezone(UTC)
    if not -timedelta(minutes=10) <= now - published <= timedelta(hours=48):
        return None
    title = _Snippet((item.findtext("title") or "")[:1024]).plain()
    raw = (item.findtext("description") or "")[:8192]
    desc = _Snippet(raw)
    text = desc.plain()
    tags = [(tag.text or "").strip() for tag in item.findall("category")]
    author = item.findtext("{*}creator") or item.findtext("Author") or ""
    sponsored = (item.findtext("Sponsored") or "").strip().lower()
    if (not title or len(title) > 350 or sponsored not in {"", "false", "no", "n", "0"}
            or _AD.search(" ".join([title, text, raw, author, url, *tags]))
            or re.match(r"^(?:\[ad\]|ad:|sponsor:)", title, re.I)):
        return None
    if not is_ywn and re.search(
        r"\b(?:goalkeeper|referee|soccer|football|basketball|red card|premier league|"
        r"celebrity|horoscope|recipe|restaurant|movie review|matchday|sports roundup)\b",
        title, re.I
    ):
        return None
    pinned = any(_PIN.fullmatch(tag) for tag in tags)
    if is_ywn and not pinned and "Headlines & Breaking News" not in tags:
        return None
    rank = 5 if pinned else 4 if not is_ywn or "Featured" in tags else 3
    if not is_ywn and re.search(
        r"\b(?:Knesset|cabinet|prime minister|security|hostages?|ceasefire|diploma\w*|"
        r"airport|Florida|Jerusalem|Tel Aviv|transport|innovation|health|hospital)\b",
        title, re.I
    ):
        rank = 5
    image = _photo(desc.image, photo_host)
    if not image:
        for node in item:
            if node.tag.split("}")[-1] in {"thumbnail", "content", "enclosure"}:
                if node.get("type") and not node.get("type").startswith("image/"):
                    continue
                image = _photo(node.get("url"), photo_host)
                if image:
                    break
    return {
        "title": title, "summary": _summary(text), "source": source,
        "url": url, "image": image, "published": published.isoformat(),
        "category": category, "region": region,
        "priority": rank,
    }


def _stories(data, category, now):
    if not isinstance(data, bytes) or len(data) > 524288:
        return []
    xml = data.decode("utf-8-sig")
    if re.search(r"<!\s*(?:DOCTYPE|ENTITY)", xml, re.I):
        return []
    root = ET.fromstring(xml)
    articles = []
    for item in root.findall("channel/item")[:40]:
        try:
            article = _item(item, category, now)
        except (TypeError, ValueError, OverflowError, AssertionError):
            continue
        if article:
            articles.append(article)
    articles.sort(key=lambda x: (x["priority"], x["published"]), reverse=True)
    selected, urls, titles = [], set(), set()
    for article in articles:
        title = article["title"].casefold()
        if title in titles or article["url"] in urls:
            continue
        selected.append(article)
        urls.add(article["url"])
        titles.add(title)
        if len(selected) == _MAX_ITEMS:
            break
    if category == "israel" and selected:
        selected[0]["priority"] = 5
    return selected


async def _lead(fetch, article):
    try:
        html = await asyncio.wait_for(fetch(article["url"]), timeout=8)
        head = html[:65536].decode("utf-8", "replace").partition("</head>")[0]
        article["image"] = _photo(_Snippet(head).og, "www.theyeshivaworld.com")
    except Exception:
        # Keep the headline even if its photo metadata is missing or blocked.
        return


async def _source(fetch, category, now):
    try:
        data = await asyncio.wait_for(fetch(_SOURCES[category][0]), timeout=12)
        stories = await asyncio.to_thread(_stories, data, category, now)
    except Exception:
        # Caller-supplied fetchers can raise different transport exceptions.
        return []
    if category == "ywn":
        await asyncio.gather(*(_lead(fetch, story) for story in stories if not story["image"]))
    return stories


async def fetch_headlines(fetch, now):
    """Return up to five stories per source. All dates are evaluated as instants."""
    if now.tzinfo is None or now.utcoffset() is None:
        raise ValueError("Supply a timezone-aware publication cutoff.")
    now = now.astimezone(UTC)
    israel, ywn = await asyncio.gather(*(_source(fetch, category, now) for category in _SOURCES))
    return israel + ywn
