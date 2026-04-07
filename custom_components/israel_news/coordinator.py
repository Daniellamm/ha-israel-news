"""Coordinator for the Israel News integration — fetches news via the xAI Grok API."""
from __future__ import annotations

import asyncio
import json
import logging
import re
from datetime import datetime, timedelta
from typing import Any

import aiohttp

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator

from .const import (
    CONF_GROK_API_KEY,
    CONF_GROK_MODEL,
    GROK_LIVE_SEARCH_MODEL,
    DATA_ARTICLE,
    DATA_LAST_ERROR,
    DATA_LAST_UPDATED,
    DATA_NEXT_FETCH,
    DATA_SOURCES,
    DATA_STATUS,
    DATA_TOPIC,
    DATA_X_INTEL,
    DEFAULT_ARTICLE_LENGTH,
    DEFAULT_MODEL,
    DEFAULT_TOPIC,
    DEFAULT_UPDATE_INTERVAL_HOURS,
    DEFAULT_X_HANDLES,
    DEFAULT_X_SECTION_LENGTH,
    DOMAIN,
    GROK_API_URL,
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

NEWS_PROMPT_TEMPLATE = """\
You are a real-time news monitor for people who closely follow news about {topic}.

Search separately for each of the following topics and include ALL of them that have \
news in the past 24 hours. Do NOT skip any topic just because it feels ongoing:

1. **IRAN** — Critical, always cover. Search specifically for: Iran nuclear program \
   updates, Iran-Israel direct strikes or threats, Iran ballistic missiles, Iran drone \
   attacks, IRGC activity, Iranian proxy activity (Hezbollah, Houthis, Iraqi militias), \
   Iranian leadership statements about Israel or the US. Iran always has news — find it.
2. **US / IRAN** — Search specifically for: US-Iran nuclear negotiations, US sanctions \
   on Iran, Trump administration Iran policy, US military posture toward Iran, US strikes \
   on Iranian proxies, any US-Iran back-channel diplomacy or threats. This is a major \
   ongoing story — always search for it separately.
3. **Gaza / Hamas** — airstrikes, ground operations, ceasefire talks, hostages, \
   humanitarian situation
4. **Lebanon / Hezbollah** — cross-border fire, IDF operations, diplomatic efforts
5. **West Bank** — IDF raids, settler activity, Palestinian Authority
6. **Israel domestic / diplomatic** — government decisions, US-Israel relations, \
   normalization talks

Structure the article as:
- PRIORITY: anything breaking in the last 2–4 hours (most urgent first)
- CONTEXT: significant events from the past 12–24 hours a reader needs to know

Only include stories with HIGH confidence of accuracy — reported by reputable sources (e.g. \
Reuters, AP, BBC, Times of Israel, Haaretz, Ynet, i24 News, Jerusalem Post, Axios, Al-Monitor). \
If a story is unconfirmed or only a rumor, label it clearly with "Unconfirmed:" \
at the start of that sentence.

Write a single news article in plain markdown, approximately {length} characters long.
Requirements:
- Start with a bold headline: **{topic} — Breaking {time}**
- Lead with the most urgent/recent story, then cover the broader 24-hour picture
- Be factual and concise — no editorial opinion, no unnecessary background history
- End with a *Sources:* line listing the news outlets cited \
(e.g. *Sources: Reuters, Times of Israel, Ynet*)
- Do NOT include any preamble, explanation, or text outside of the article itself

Write only the article now."""

X_INTEL_PROMPT_TEMPLATE = """\
Search X (Twitter) right now for the most recent posts from these accounts: {handles_at}

Fetch as many recent posts as possible — prioritize posts from the last 1–2 hours, \
then go back up to 24 hours if needed. Cover ANYTHING they have posted — Israel, Iran, \
Lebanon, Gaza, Syria, Jordan, Iraq, Saudi Arabia, Yemen/Houthis, regional geopolitics, \
military movements, diplomacy — any region or topic, no restrictions. \
Focus on unique on-the-ground observations and intel not already widely covered in \
mainstream media. If a post is speculation or opinion, note it as such. \
Skip plain retweets of mainstream news articles.

The current local time where this is being read is {local_time}. \
Convert all tweet times to this local timezone and use 12-hour format (e.g. 9:42 AM).

Write a plain markdown summary approximately {length} characters long.
Requirements:
- Start with a bold headline: **🔍 Intel Feed** — {handles_at}
- Bullet-point format — aim for 5–8 bullets covering the most recent posts
- Each bullet must include: the intel item, the source handle, and the tweet time \
  e.g. "- IDF convoy spotted near Metula (@Osint613, 9:42 AM)"
- Be concise and factual
- End with *X Sources: {handles_at}*
- Do NOT include any preamble, explanation, or text outside of the summary itself

Write only the summary now."""


def _fmt_time_12h(dt: datetime) -> str:
    """Format a datetime as e.g. 'Apr 7, 2026 9:34 AM' (no leading zero)."""
    return dt.strftime("%b %-d, %Y %-I:%M %p")


def _fmt_hhmm_12h(dt: datetime) -> str:
    """Format just the time portion as e.g. '9:34 AM'."""
    return dt.strftime("%-I:%M %p")


def _build_news_prompt(topic: str, length: int, now_local: datetime) -> str:
    return NEWS_PROMPT_TEMPLATE.format(
        topic=topic,
        length=length,
        time=_fmt_time_12h(now_local),
    )


def _build_x_prompt(handles: list[str], length: int, now_local: datetime) -> str:
    handles_at = ", ".join(f"@{h.lstrip('@')}" for h in handles)
    tz_name = now_local.strftime("%Z") or "local"
    return X_INTEL_PROMPT_TEMPLATE.format(
        handles_at=handles_at,
        length=length,
        local_time=f"{_fmt_time_12h(now_local)} {tz_name}",
    )


def _parse_handles(raw: str) -> list[str]:
    """Split a comma-separated handles string, strip @, remove blanks."""
    return [h.strip().lstrip("@") for h in raw.split(",") if h.strip()]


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
            timeout=aiohttp.ClientTimeout(total=60),
        ) as resp:
            if resp.status == 401:
                raise GrokAuthError("Invalid or unauthorised Grok API key (HTTP 401)")
            if resp.status == 403:
                text = await resp.text()
                raise GrokNoCreditsError(
                    f"Account has no credits or licenses. "
                    f"Purchase credits at https://console.x.ai/ — {text[:200]}"
                )
            if resp.status != 200:
                text = await resp.text()
                raise GrokApiError(f"Grok API returned HTTP {resp.status}: {text[:200]}")
            data: dict[str, Any] = await resp.json(content_type=None)
    except (aiohttp.ClientError, TimeoutError) as err:
        raise GrokApiError(f"Network error reaching Grok API: {err}") from err

    try:
        output = data.get("output") or []
        for item in reversed(output):
            if item.get("type") == "message":
                for block in item.get("content", []):
                    if block.get("type") in ("output_text", "text"):
                        return block["text"]
        if "text" in data:
            return data["text"]
        raise GrokApiError(
            f"Unexpected Grok API response structure: {json.dumps(data)[:300]}"
        )
    except (KeyError, IndexError, TypeError) as err:
        raise GrokApiError(f"Could not parse Grok API response: {err}") from err


# ---------------------------------------------------------------------------
# Coordinator
# ---------------------------------------------------------------------------

class IsraelNewsCoordinator(DataUpdateCoordinator):
    """Fetches and stores the latest Israel news + X intel from the Grok API."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        self.entry = entry
        interval_hours = entry.options.get(
            OPT_UPDATE_INTERVAL_HOURS, DEFAULT_UPDATE_INTERVAL_HOURS
        )
        super().__init__(
            hass,
            _LOGGER,
            name=DOMAIN,
            update_interval=timedelta(hours=interval_hours),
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
        """Fetch latest news + X intel from Grok — called by the coordinator."""
        api_key: str = self.entry.data[CONF_GROK_API_KEY]
        model: str = self.entry.data.get(CONF_GROK_MODEL, DEFAULT_MODEL)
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
            topic, model, length, handles,
        )

        self.data = {**self.data, DATA_STATUS: STATUS_PROCESSING, DATA_TOPIC: topic}

        from homeassistant.util import dt as dt_util
        from homeassistant.helpers.aiohttp_client import async_get_clientsession

        now_local = dt_util.now()
        session = async_get_clientsession(self.hass)

        news_prompt = _build_news_prompt(topic, length, now_local)
        x_prompt = _build_x_prompt(handles, x_length, now_local) if handles else None

        # Live X search tool — tells Grok to search X posts directly
        # rather than relying on training data.
        x_search_tools = [
            {
                "type": "web_search",
                "search_parameters": {
                    "sources": [
                        {
                            "type": "x",
                            "x_handles": handles,
                        }
                    ],
                    "count": 30,
                },
            }
        ] if handles else None

        # Fire both API calls in parallel — X intel uses grok-4 for live search tools
        async def _fetch_x_intel() -> str:
            if not x_prompt:
                return ""
            try:
                return await call_grok_api(
                    session, api_key, model, x_prompt, tools=x_search_tools
                )
            except GrokApiError as err:
                _LOGGER.warning(
                    "Live X search failed (%s), falling back without tools", err
                )
                return await call_grok_api(session, api_key, model, x_prompt)

        try:
            news_text, x_text = await asyncio.gather(
                call_grok_api(session, api_key, model, news_prompt),
                _fetch_x_intel(),
            )
        except GrokAuthError as err:
            _LOGGER.error("Grok authentication failed: %s", err)
            return {**self.data, DATA_STATUS: STATUS_ERROR, DATA_LAST_ERROR: str(err)}
        except GrokApiError as err:
            _LOGGER.warning("Grok API error: %s", err)
            return {**self.data, DATA_STATUS: STATUS_ERROR, DATA_LAST_ERROR: str(err)}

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
