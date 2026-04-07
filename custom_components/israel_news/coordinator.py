"""Coordinator for the Israel News integration — fetches news via the xAI Grok API."""
from __future__ import annotations

import json
import logging
import re
from datetime import datetime, timedelta
from typing import Any

import aiohttp

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .const import (
    CONF_GROK_API_KEY,
    CONF_GROK_MODEL,
    DATA_ARTICLE,
    DATA_LAST_ERROR,
    DATA_LAST_UPDATED,
    DATA_NEXT_FETCH,
    DATA_SOURCES,
    DATA_STATUS,
    DATA_TOPIC,
    DEFAULT_ARTICLE_LENGTH,
    DEFAULT_MODEL,
    DEFAULT_TOPIC,
    DEFAULT_UPDATE_INTERVAL_HOURS,
    DOMAIN,
    GROK_API_URL,
    OPT_ARTICLE_LENGTH,
    OPT_NEWS_TOPIC,
    OPT_UPDATE_INTERVAL_HOURS,
    STATUS_ERROR,
    STATUS_IDLE,
    STATUS_PROCESSING,
    STATUS_READY,
)

_LOGGER = logging.getLogger(__name__)

NEWS_PROMPT_TEMPLATE = """\
You are a real-time news monitor for people who closely follow news about {topic}.

Search for news about {topic} and structure your article as follows:
1. PRIORITY: Lead with anything that broke in the last 2–4 hours — active strikes, \
   breaking diplomatic moves, ongoing operations. These are the most urgent stories.
2. CONTEXT: Then include any significant events from the past 12–24 hours that someone \
   waking up in the morning would need to know — major developments that shaped the \
   current situation.

Cover all active fronts. For Israel this means: Iran (direct strikes, nuclear program, \
proxy activity), Hamas/Gaza, Hezbollah/Lebanon, the West Bank, and key diplomatic or \
domestic developments. Only omit a front if genuinely nothing notable happened there \
in the past 24 hours.

Only include stories with HIGH confidence of accuracy — reported by reputable sources (e.g. \
Reuters, AP, BBC, Times of Israel, Haaretz, Ynet, i24 News, Jerusalem Post, Axios). \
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


def _build_prompt(topic: str, length: int, now_local: datetime) -> str:
    return NEWS_PROMPT_TEMPLATE.format(
        topic=topic,
        length=length,
        time=now_local.strftime("%b %-d, %Y %H:%M"),
    )


def _extract_sources(article: str) -> list[str]:
    """Parse the *Sources: ...* line at the end of the article into a list."""
    match = re.search(r"\*Sources?:\s*(.+?)\*", article, re.IGNORECASE)
    if not match:
        return []
    raw = match.group(1)
    return [s.strip() for s in re.split(r",\s*", raw) if s.strip()]


class GrokApiError(Exception):
    """Raised when the Grok API returns an unexpected error."""


class GrokAuthError(GrokApiError):
    """Raised when the API key is invalid or unauthorised (HTTP 401)."""


class GrokNoCreditsError(GrokApiError):
    """Raised when the account has no credits or licenses (HTTP 403)."""


async def call_grok_api(session: aiohttp.ClientSession, api_key: str, model: str, prompt: str) -> str:
    """Call the xAI Responses API and return the text of the last output message."""
    headers = {
        "Content-Type": "application/json",
        "Authorization": f"Bearer {api_key}",
    }
    payload = {
        "model": model,
        "input": prompt,
    }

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

    # xAI Responses API: response body contains an "output" list of message objects.
    # Each message has a "content" list of content blocks; the text block has key "text".
    try:
        output = data.get("output") or []
        # Walk output in reverse to find the last assistant message with text
        for item in reversed(output):
            if item.get("type") == "message":
                for block in item.get("content", []):
                    if block.get("type") == "output_text" or block.get("type") == "text":
                        return block["text"]
        # Fallback: some models return a top-level "text" field
        if "text" in data:
            return data["text"]
        raise GrokApiError(f"Unexpected Grok API response structure: {json.dumps(data)[:300]}")
    except (KeyError, IndexError, TypeError) as err:
        raise GrokApiError(f"Could not parse Grok API response: {err}") from err


class IsraelNewsCoordinator(DataUpdateCoordinator):
    """Fetches and stores the latest Israel news article from the Grok API."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        self.entry = entry
        interval_hours = entry.options.get(OPT_UPDATE_INTERVAL_HOURS, DEFAULT_UPDATE_INTERVAL_HOURS)

        super().__init__(
            hass,
            _LOGGER,
            name=DOMAIN,
            update_interval=timedelta(hours=interval_hours),
        )

        # Initialise with idle state so sensors are available immediately
        self.data: dict[str, Any] = {
            DATA_ARTICLE: "",
            DATA_SOURCES: [],
            DATA_LAST_UPDATED: "",
            DATA_NEXT_FETCH: "",
            DATA_STATUS: STATUS_IDLE,
            DATA_LAST_ERROR: "",
            DATA_TOPIC: entry.options.get(OPT_NEWS_TOPIC, DEFAULT_TOPIC),
        }

    async def _async_update_data(self) -> dict[str, Any]:
        """Fetch latest news from Grok — called automatically by the coordinator."""
        api_key: str = self.entry.data[CONF_GROK_API_KEY]
        model: str = self.entry.data.get(CONF_GROK_MODEL, DEFAULT_MODEL)
        topic: str = self.entry.options.get(OPT_NEWS_TOPIC, DEFAULT_TOPIC)
        length: int = int(self.entry.options.get(OPT_ARTICLE_LENGTH, DEFAULT_ARTICLE_LENGTH))
        interval_hours: int = int(self.entry.options.get(OPT_UPDATE_INTERVAL_HOURS, DEFAULT_UPDATE_INTERVAL_HOURS))

        _LOGGER.debug("Fetching %s news from Grok (model=%s, length=%d)", topic, model, length)

        # Signal that we are actively fetching
        self.data = {**self.data, DATA_STATUS: STATUS_PROCESSING, DATA_TOPIC: topic}

        from homeassistant.util import dt as dt_util
        now_local = dt_util.now()  # timezone-aware, in HA's configured local timezone
        prompt = _build_prompt(topic, length, now_local)

        try:
            from homeassistant.helpers.aiohttp_client import async_get_clientsession
            session = async_get_clientsession(self.hass)
            article = await call_grok_api(session, api_key, model, prompt)
        except GrokAuthError as err:
            _LOGGER.error("Grok authentication failed: %s", err)
            return {
                **self.data,
                DATA_STATUS: STATUS_ERROR,
                DATA_LAST_ERROR: str(err),
            }
        except GrokApiError as err:
            _LOGGER.warning("Grok API error: %s", err)
            return {
                **self.data,
                DATA_STATUS: STATUS_ERROR,
                DATA_LAST_ERROR: str(err),
            }

        sources = _extract_sources(article)
        # Use HA local time for display; store ISO strings for attributes
        next_local = now_local + timedelta(hours=interval_hours)
        tz_abbr = now_local.strftime("%Z") or "local"
        now_str = now_local.isoformat(timespec="seconds")
        next_str = next_local.isoformat(timespec="seconds")

        # Append a small timestamp footer to the article for the dashboard card
        footer = (
            f"\n\n---\n*Fetched: {now_local.strftime('%b %-d, %Y %H:%M')} {tz_abbr} · "
            f"Next update: {next_local.strftime('%H:%M')} {tz_abbr}*"
        )
        article_with_footer = article + footer

        _LOGGER.info(
            "Israel news updated: %d chars, sources: %s",
            len(article),
            ", ".join(sources) if sources else "none extracted",
        )

        return {
            DATA_ARTICLE: article_with_footer,
            DATA_SOURCES: sources,
            DATA_LAST_UPDATED: now_str,
            DATA_NEXT_FETCH: next_str,
            DATA_STATUS: STATUS_READY,
            DATA_LAST_ERROR: "",
            DATA_TOPIC: topic,
        }
