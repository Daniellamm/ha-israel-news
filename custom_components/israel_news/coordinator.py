"""Coordinator for public Daily Brief and legacy Grok feeds."""
from __future__ import annotations

import logging
import re
from datetime import datetime, timedelta
from typing import Any

import aiohttp

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator

from .daily import DailyBrief, PERIOD, PublicReader
from .const import (
    uses_brief,
    CONF_GROK_API_KEY,
    DATA_ARTICLE,
    DATA_LAST_ERROR,
    DATA_LAST_UPDATED,
    DATA_NEXT_FETCH,
    DATA_SOURCES,
    DATA_STATUS,
    DATA_TOPIC,
    DATA_X_INTEL,
    DEFAULT_ARTICLE_LENGTH,
    DEFAULT_TOPIC,
    DEFAULT_UPDATE_INTERVAL_HOURS,
    DEFAULT_X_HANDLES,
    DEFAULT_X_SECTION_LENGTH,
    DOMAIN,
    GROK_API_URL,
    GROK_LIVE_SEARCH_MODEL,
    OPT_ARTICLE_LENGTH,
    OPT_NEWS_TOPIC,
    OPT_UPDATE_INTERVAL_HOURS,
    OPT_X_HANDLES,
    OPT_X_SECTION_LENGTH,
    STATUS_ERROR,
    STATUS_IDLE,
    STATUS_PROCESSING,
    STATUS_READY,
)

_LOGGER = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Prompt templates
# ---------------------------------------------------------------------------

# Delimiter used to split the combined response into news + intel sections.
_INTEL_DELIMITER = "---INTEL_FEED---"

COMBINED_PROMPT_TEMPLATE = """\
You are a real-time news and intelligence monitor covering {topic}.

Write two sections separated by {delimiter} on its own line.

SECTION 1 — NEWS (~{news_length} chars)

Search for each topic (past 24 hours, prioritize last 2–4 hours):
1. **Iran & US/Iran** — nuclear program, strikes/threats, missiles, IRGC, proxies \
(Hezbollah, Houthis, militias), US sanctions, negotiations, military posture.
2. **Gaza, Lebanon, West Bank** — airstrikes, ground ops, ceasefire talks, hostages, \
Hezbollah cross-border, IDF raids, settler activity.
3. **Israel domestic/diplomatic** — government decisions, US-Israel, normalization.

Label unconfirmed stories with "Unconfirmed:". Use reputable sources only.
Format: bold headline **{topic} — Breaking {time}**, end with *Sources: …*

{delimiter}

SECTION 2 — X INTEL (~{x_length} chars)

Search X for recent posts from: {handles_at}
Cover any regional topic. Local time: {local_time} (use 12hr format for tweet times).
Format: headline **🔍 Intel Feed** — {handles_at}, 5–8 bullets with handle and time, \
end with *X Sources: {handles_at}*"""

NEWS_ONLY_PROMPT_TEMPLATE = """\
You are a real-time news monitor covering {topic}.

Search for each topic (past 24 hours, prioritize last 2–4 hours):
1. **Iran & US/Iran** — nuclear program, strikes/threats, missiles, IRGC, proxies \
(Hezbollah, Houthis, militias), US sanctions, negotiations, military posture.
2. **Gaza, Lebanon, West Bank** — airstrikes, ground ops, ceasefire talks, hostages, \
Hezbollah cross-border, IDF raids, settler activity.
3. **Israel domestic/diplomatic** — government decisions, US-Israel, normalization.

Write ~{length} chars. Label unconfirmed stories with "Unconfirmed:". Use reputable sources.
Format: bold headline **{topic} — Breaking {time}**, end with *Sources: …*
No preamble. Write only the article."""


def _fmt_time_12h(dt: datetime) -> str:
    """Format a datetime as e.g. 'Apr 7, 2026 9:34 AM' (no leading zero)."""
    return dt.strftime("%b %-d, %Y %-I:%M %p")


def _fmt_hhmm_12h(dt: datetime) -> str:
    """Format just the time portion as e.g. '9:34 AM'."""
    return dt.strftime("%-I:%M %p")


def _build_combined_prompt(
    topic: str, news_length: int, handles: list[str],
    x_length: int, now_local: datetime,
) -> str:
    handles_at = ", ".join(f"@{h.lstrip('@')}" for h in handles)
    tz_name = now_local.strftime("%Z") or "local"
    return COMBINED_PROMPT_TEMPLATE.format(
        topic=topic,
        news_length=news_length,
        x_length=x_length,
        handles_at=handles_at,
        time=_fmt_time_12h(now_local),
        local_time=f"{_fmt_time_12h(now_local)} {tz_name}",
        delimiter=_INTEL_DELIMITER,
    )


def _build_news_only_prompt(topic: str, length: int, now_local: datetime) -> str:
    return NEWS_ONLY_PROMPT_TEMPLATE.format(
        topic=topic,
        length=length,
        time=_fmt_time_12h(now_local),
    )


def _parse_handles(raw: str) -> list[str]:
    """Split a comma-separated handles string, strip @, remove blanks."""
    return [h.strip().lstrip("@") for h in raw.split(",") if h.strip()]


def _strip_section_headers(text: str) -> str:
    """Remove SECTION header lines from the response."""
    text = re.sub(r"^===\s*SECTION\s+\d+.*?===\s*$", "", text, flags=re.MULTILINE)
    text = re.sub(r"^SECTION\s+\d+\s*[—–-].*$", "", text, flags=re.MULTILINE)
    return text.strip()


def _split_combined_response(text: str) -> tuple[str, str]:
    """Split a combined response into (news_text, x_intel_text)."""
    if _INTEL_DELIMITER in text:
        news, intel = text.split(_INTEL_DELIMITER, 1)
        return _strip_section_headers(news), _strip_section_headers(intel)
    return _strip_section_headers(text), ""


def _extract_sources(article: str) -> list[str]:
    """Parse the *Sources: ...* line at the end of the article into a list."""
    match = re.search(r"\*Sources?:\s*(.+?)\*", article, re.IGNORECASE)
    if not match:
        return []
    return [s.strip() for s in re.split(r",\s*", match.group(1)) if s.strip()]


# ---------------------------------------------------------------------------
# Grok API client
# ---------------------------------------------------------------------------

class GrokApiError(Exception):
    """Raised when the Grok API returns an unexpected error."""


class GrokAuthError(GrokApiError):
    """Raised when the API key is invalid or unauthorised (HTTP 401)."""


class GrokNoCreditsError(GrokApiError):
    """Raised when the account has no credits or licenses (HTTP 403)."""


async def call_grok_api(
    session: aiohttp.ClientSession,
    api_key: str,
    model: str,
    prompt: str,
    tools: list[dict] | None = None,
) -> str:
    """Call the xAI Responses API and return the text of the last output message."""
    headers = {
        "Content-Type": "application/json",
        "Authorization": f"Bearer {api_key}",
    }
    payload: dict[str, Any] = {"model": model, "input": prompt}
    if tools:
        payload["tools"] = tools

    try:
        async with session.post(
            GROK_API_URL,
            headers=headers,
            json=payload,
            raise_for_status=False,
            timeout=aiohttp.ClientTimeout(total=180),
        ) as resp:
            if resp.status == 401:
                raise GrokAuthError("Invalid or unauthorised Grok API key (HTTP 401)")
            if resp.status == 403:
                raise GrokNoCreditsError("Grok request declined (HTTP 403).")
            if resp.status != 200:
                raise GrokApiError(f"Grok API returned HTTP {resp.status}")
            data: dict[str, Any] = await resp.json(content_type=None)
    except (aiohttp.ClientError, TimeoutError) as err:
        raise GrokApiError("Network error reaching Grok API") from err

    try:
        output = data.get("output") or []
        for item in reversed(output):
            if item.get("type") == "message":
                for block in item.get("content", []):
                    if block.get("type") in ("output_text", "text"):
                        return block["text"]
        if "text" in data:
            return data["text"]
        raise GrokApiError("Unexpected Grok API response structure")
    except (KeyError, IndexError, TypeError) as err:
        raise GrokApiError(f"Could not parse Grok API response: {err}") from err


# ---------------------------------------------------------------------------
# Coordinator
# ---------------------------------------------------------------------------

class IsraelNewsCoordinator(DataUpdateCoordinator):
    """Fetches and stores the latest Israel news + X intel from the Grok API."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        self.entry = entry
        self.brief = DailyBrief() if uses_brief(entry.data) else None
        interval_hours = entry.options.get(
            OPT_UPDATE_INTERVAL_HOURS, DEFAULT_UPDATE_INTERVAL_HOURS
        )
        super().__init__(
            hass,
            _LOGGER,
            name=DOMAIN,
            config_entry=entry,
            update_interval=PERIOD if self.brief else timedelta(hours=interval_hours),
        )

        self.data: dict[str, Any] = {
            DATA_ARTICLE: "",
            DATA_SOURCES: [],
            DATA_X_INTEL: "",
            DATA_LAST_UPDATED: "",
            DATA_NEXT_FETCH: "",
            DATA_STATUS: STATUS_IDLE,
            DATA_LAST_ERROR: "",
            DATA_TOPIC: entry.options.get(OPT_NEWS_TOPIC, DEFAULT_TOPIC),
        }

    async def _async_update_data(self) -> dict[str, Any]:
        """Keep all credential access on the separate legacy path."""
        if self.brief:
            from homeassistant.helpers.aiohttp_client import async_get_clientsession

            reader = PublicReader(async_get_clientsession(self.hass))
            return await self.brief.update(reader, datetime.now().astimezone())
        if uses_brief(self.entry.data):
            return self.data
        api_key: str = self.entry.data[CONF_GROK_API_KEY]
        topic: str = self.entry.options.get(OPT_NEWS_TOPIC, DEFAULT_TOPIC)
        length: int = int(
            self.entry.options.get(OPT_ARTICLE_LENGTH, DEFAULT_ARTICLE_LENGTH)
        )
        interval_hours: int = int(
            self.entry.options.get(OPT_UPDATE_INTERVAL_HOURS, DEFAULT_UPDATE_INTERVAL_HOURS)
        )
        x_handles_raw: str = self.entry.options.get(OPT_X_HANDLES, DEFAULT_X_HANDLES)
        x_length: int = int(
            self.entry.options.get(OPT_X_SECTION_LENGTH, DEFAULT_X_SECTION_LENGTH)
        )
        handles: list[str] = _parse_handles(x_handles_raw)

        _LOGGER.debug(
            "Fetching %s news from Grok (model=%s, length=%d, x_handles=%s)",
            topic, GROK_LIVE_SEARCH_MODEL, length, handles,
        )

        self.data = {**self.data, DATA_STATUS: STATUS_PROCESSING, DATA_TOPIC: topic}

        from homeassistant.util import dt as dt_util
        from homeassistant.helpers.aiohttp_client import async_get_clientsession

        now_local = dt_util.now()
        session = async_get_clientsession(self.hass)

        # Build prompt — combined (news + X intel) or news-only
        if handles:
            prompt = _build_combined_prompt(
                topic, length, handles, x_length, now_local,
            )
        else:
            prompt = _build_news_only_prompt(topic, length, now_local)

        # Live search tools — web_search for news, X sources for intel.
        # Requires grok-4 family (GROK_LIVE_SEARCH_MODEL).
        search_tools: list[dict[str, Any]] = [{"type": "web_search"}]
        if handles:
            search_tools.append({
                "type": "web_search",
                "search_parameters": {
                    "sources": [
                        {"type": "x", "x_handles": handles}
                    ],
                    "count": 30,
                },
            })

        try:
            raw_text = await call_grok_api(
                session, api_key, GROK_LIVE_SEARCH_MODEL, prompt,
                tools=search_tools,
            )
        except GrokAuthError as err:
            _LOGGER.error("Grok authentication failed: %s", err)
            return {**self.data, DATA_STATUS: STATUS_ERROR, DATA_LAST_ERROR: str(err)}
        except GrokApiError as err:
            _LOGGER.warning("Grok API error: %s", err)
            return {**self.data, DATA_STATUS: STATUS_ERROR, DATA_LAST_ERROR: str(err)}

        news_text, x_text = _split_combined_response(raw_text)
        sources = _extract_sources(news_text)
        next_local = now_local + timedelta(hours=interval_hours)
        tz_abbr = now_local.strftime("%Z") or "local"

        # Build the combined article: main news + intel feed + timestamp footer
        parts = [news_text]
        if x_text:
            parts.append(f"\n\n---\n\n{x_text}")
        parts.append(
            f"\n\n---\n*Fetched: {_fmt_time_12h(now_local)} {tz_abbr} · "
            f"Next update: {_fmt_hhmm_12h(next_local)} {tz_abbr}*"
        )
        combined = "".join(parts)

        _LOGGER.info(
            "Israel news updated: %d chars news, %d chars intel, sources: %s",
            len(news_text),
            len(x_text),
            ", ".join(sources) if sources else "none extracted",
        )

        return {
            DATA_ARTICLE: combined,
            DATA_SOURCES: sources,
            DATA_X_INTEL: x_text,
            DATA_LAST_UPDATED: now_local.isoformat(timespec="seconds"),
            DATA_NEXT_FETCH: next_local.isoformat(timespec="seconds"),
            DATA_STATUS: STATUS_READY,
            DATA_LAST_ERROR: "",
            DATA_TOPIC: topic,
        }
