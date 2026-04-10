#!/usr/bin/env python3
"""
End-to-end tests for the Israel News integration (no HA dependency).

Usage:
    GROK_API_KEY=xai-... python3 test_local.py

All results are written to test_output.md.
"""
from __future__ import annotations

import asyncio
import json
import os
import re
import sys
from datetime import datetime, timedelta
from typing import Any

import aiohttp

# ---------------------------------------------------------------------------
# Inline copies of the integration logic (no HA imports needed)
# ---------------------------------------------------------------------------

GROK_API_URL = "https://api.x.ai/v1/responses"
LIVE_SEARCH_MODEL = "grok-4"
DEFAULT_TOPIC = "Israel"
DEFAULT_ARTICLE_LENGTH = 700
DEFAULT_X_HANDLES = "Osint613,no_itsmyturn"
DEFAULT_X_SECTION_LENGTH = 800

_INTEL_DELIMITER = "---INTEL_FEED---"

COMBINED_PROMPT_TEMPLATE = """\
You are a real-time news and intelligence monitor for people who closely follow {topic}.

Your response MUST contain exactly two sections separated by a line containing only:
{delimiter}

=== SECTION 1: NEWS ARTICLE (approx {news_length} characters) ===

Search the web for each topic below and include ALL that have news in the past 24 hours. \
Do NOT skip any topic just because it feels ongoing:

1. **IRAN** — Critical, always cover: nuclear program, Iran-Israel strikes/threats, \
ballistic missiles, drone attacks, IRGC activity, proxy activity (Hezbollah, Houthis, \
Iraqi militias), Iranian leadership statements on Israel or the US.
2. **US / IRAN** — US-Iran nuclear negotiations, US sanctions on Iran, Trump admin Iran \
policy, US military posture, US strikes on Iranian proxies, back-channel diplomacy.
3. **Gaza / Hamas** — airstrikes, ground operations, ceasefire talks, hostages, \
humanitarian situation.
4. **Lebanon / Hezbollah** — cross-border fire, IDF operations, diplomatic efforts.
5. **West Bank** — IDF raids, settler activity, Palestinian Authority.
6. **Israel domestic / diplomatic** — government decisions, US-Israel relations, \
normalization talks.

Structure as:
- PRIORITY: anything breaking in the last 2–4 hours (most urgent first)
- CONTEXT: significant events from the past 12–24 hours

Only include HIGH-confidence stories from reputable sources (Reuters, AP, BBC, Times of \
Israel, Haaretz, Ynet, i24 News, Jerusalem Post, Axios, Al-Monitor). Label rumors with \
"Unconfirmed:" at the start of that sentence.

Format:
- Bold headline: **{topic} — Breaking {time}**
- Lead with the most urgent story, then the broader 24-hour picture
- Factual, concise — no editorial opinion
- End with *Sources: Reuters, Times of Israel, …*

{delimiter}

=== SECTION 2: X INTEL FEED (approx {x_length} characters) ===

Search X (Twitter) for the most recent posts from: {handles_at}

Prioritize posts from the last 1–2 hours, then up to 24 hours. Cover ANY topic they \
posted — Israel, Iran, Lebanon, Gaza, Syria, Jordan, Iraq, Saudi Arabia, Yemen/Houthis, \
regional geopolitics, military movements, diplomacy. Focus on unique on-the-ground \
intel not in mainstream media. Note speculation/opinion as such. Skip plain retweets.

Current local time: {local_time}. Convert all tweet times to this timezone, 12-hour format.

Format:
- Bold headline: **🔍 Intel Feed** — {handles_at}
- 5–8 bullets, each with: intel item, source handle, tweet time \
e.g. "- IDF convoy spotted near Metula (@Osint613, 9:42 AM)"
- End with *X Sources: {handles_at}*

Write Section 1, then {delimiter} on its own line, then Section 2. Nothing else."""

NEWS_ONLY_PROMPT_TEMPLATE = """\
You are a real-time news monitor for people who closely follow {topic}.

Search the web for each topic below and include ALL that have news in the past 24 hours. \
Do NOT skip any topic just because it feels ongoing:

1. **IRAN** — Critical, always cover: nuclear program, Iran-Israel strikes/threats, \
ballistic missiles, drone attacks, IRGC activity, proxy activity (Hezbollah, Houthis, \
Iraqi militias), Iranian leadership statements on Israel or the US.
2. **US / IRAN** — US-Iran nuclear negotiations, US sanctions on Iran, Trump admin Iran \
policy, US military posture, US strikes on Iranian proxies, back-channel diplomacy.
3. **Gaza / Hamas** — airstrikes, ground operations, ceasefire talks, hostages, \
humanitarian situation.
4. **Lebanon / Hezbollah** — cross-border fire, IDF operations, diplomatic efforts.
5. **West Bank** — IDF raids, settler activity, Palestinian Authority.
6. **Israel domestic / diplomatic** — government decisions, US-Israel relations, \
normalization talks.

Structure as:
- PRIORITY: anything breaking in the last 2–4 hours (most urgent first)
- CONTEXT: significant events from the past 12–24 hours

Only include HIGH-confidence stories from reputable sources (Reuters, AP, BBC, Times of \
Israel, Haaretz, Ynet, i24 News, Jerusalem Post, Axios, Al-Monitor). Label rumors with \
"Unconfirmed:" at the start of that sentence.

Write a single news article in plain markdown, approximately {length} characters long.
- Bold headline: **{topic} — Breaking {time}**
- Lead with the most urgent story, then the broader 24-hour picture
- Factual, concise — no editorial opinion
- End with *Sources: Reuters, Times of Israel, …*
- No preamble or explanation

Write only the article now."""

RUMOR_TEST_PROMPT = """\
You are a reliable news summarizer for people who closely follow news about Israel.

For this test, write a short ~200 character markdown article about Israel that includes \
at least one clearly unconfirmed rumor. Label any unconfirmed information with \
"Unconfirmed:" at the start of that sentence. End with a *Sources:* line.

Write only the article."""


def fmt_time_12h(dt: datetime) -> str:
    return dt.strftime("%b %-d, %Y %-I:%M %p")


def fmt_hhmm_12h(dt: datetime) -> str:
    return dt.strftime("%-I:%M %p")


def build_combined_prompt(topic: str, news_length: int, handles_raw: str, x_length: int) -> str:
    handles = [h.strip().lstrip("@") for h in handles_raw.split(",") if h.strip()]
    handles_at = ", ".join(f"@{h}" for h in handles)
    now_local = datetime.now().astimezone()
    tz_name = now_local.strftime("%Z") or "local"
    return COMBINED_PROMPT_TEMPLATE.format(
        topic=topic,
        news_length=news_length,
        x_length=x_length,
        handles_at=handles_at,
        time=fmt_time_12h(now_local),
        local_time=f"{fmt_time_12h(now_local)} {tz_name}",
        delimiter=_INTEL_DELIMITER,
    )


def build_news_only_prompt(topic: str, length: int) -> str:
    now_local = datetime.now().astimezone()
    return NEWS_ONLY_PROMPT_TEMPLATE.format(
        topic=topic,
        length=length,
        time=fmt_time_12h(now_local),
    )


def strip_section_headers(text: str) -> str:
    return re.sub(r"^===\s*SECTION\s+\d+.*?===\s*$", "", text, flags=re.MULTILINE).strip()


def split_combined_response(text: str) -> tuple[str, str]:
    if _INTEL_DELIMITER in text:
        news, intel = text.split(_INTEL_DELIMITER, 1)
        return strip_section_headers(news), strip_section_headers(intel)
    return strip_section_headers(text), ""


def extract_sources(article: str) -> list[str]:
    match = re.search(r"\*Sources?:\s*(.+?)\*", article, re.IGNORECASE)
    if not match:
        return []
    return [s.strip() for s in re.split(r",\s*", match.group(1)) if s.strip()]


class GrokApiError(Exception):
    pass


class GrokAuthError(GrokApiError):
    pass


class GrokNoCreditsError(GrokApiError):
    pass


async def call_grok(session: aiohttp.ClientSession, api_key: str, model: str, prompt: str, tools: list | None = None) -> str:
    headers = {
        "Content-Type": "application/json",
        "Authorization": f"Bearer {api_key}",
    }
    payload: dict = {"model": model, "input": prompt}
    if tools:
        payload["tools"] = tools

    async with session.post(
        GROK_API_URL,
        headers=headers,
        json=payload,
        raise_for_status=False,
        timeout=aiohttp.ClientTimeout(total=120),
    ) as resp:
        if resp.status == 401:
            raise GrokAuthError("HTTP 401 — invalid API key")
        if resp.status == 403:
            text = await resp.text()
            raise GrokNoCreditsError(
                f"HTTP 403 — account has no credits. "
                f"Purchase at https://console.x.ai/ — {text[:200]}"
            )
        if resp.status != 200:
            text = await resp.text()
            raise GrokApiError(f"HTTP {resp.status}: {text[:300]}")
        data: dict[str, Any] = await resp.json(content_type=None)

    # Parse xAI Responses API output
    output = data.get("output") or []
    for item in reversed(output):
        if item.get("type") == "message":
            for block in item.get("content", []):
                if block.get("type") in ("output_text", "text"):
                    return block["text"]
    if "text" in data:
        return data["text"]
    raise GrokApiError(f"Unexpected response structure: {json.dumps(data)[:300]}")


# ---------------------------------------------------------------------------
# Test runner
# ---------------------------------------------------------------------------

PASS = "PASS"
FAIL = "FAIL"
SKIP = "SKIP"


class TestResult:
    def __init__(self, name: str, status: str, detail: str = "", output: str = "") -> None:
        self.name = name
        self.status = status
        self.detail = detail
        self.output = output

    def __str__(self) -> str:
        icon = {"PASS": "✅", "FAIL": "❌", "SKIP": "⚠️"}[self.status]
        return f"{icon} {self.name}: {self.detail}"


async def run_tests(api_key: str) -> list[TestResult]:
    results: list[TestResult] = []
    handles_list = [h.strip().lstrip("@") for h in DEFAULT_X_HANDLES.split(",") if h.strip()]

    # Tools for live search — matches what the integration sends
    search_tools: list[dict] = [
        {"type": "web_search"},
        {
            "type": "web_search",
            "search_parameters": {
                "sources": [{"type": "x", "x_handles": handles_list}],
                "count": 30,
            },
        },
    ]

    async with aiohttp.ClientSession() as session:

        # ------------------------------------------------------------------
        # Test 1 — API connectivity (key validation)
        # ------------------------------------------------------------------
        print("  [1/8] API connectivity...", end=" ", flush=True)
        has_credits = True
        try:
            text = await call_grok(session, api_key, LIVE_SEARCH_MODEL, "Reply with one word: OK")
            if text.strip():
                results.append(TestResult("API connectivity", PASS, f'Got response: "{text.strip()[:40]}"'))
                print("PASS")
            else:
                results.append(TestResult("API connectivity", FAIL, "Empty response"))
                print("FAIL")
        except GrokAuthError as e:
            results.append(TestResult("API connectivity", FAIL, f"Auth error: {e}"))
            print("FAIL — invalid API key, aborting remaining tests")
            return results
        except GrokNoCreditsError:
            results.append(TestResult(
                "API connectivity", PASS,
                "API key accepted (HTTP 403 — no credits). Add credits at https://console.x.ai/",
            ))
            has_credits = False
            print("PASS (key valid, no credits — content tests skipped)")
        except Exception as e:
            results.append(TestResult("API connectivity", FAIL, str(e)))
            print("FAIL")
            return results

        if not has_credits:
            skip_msg = "Skipped — account has no credits (key is valid)"
            for name in [
                "Combined article (news + intel)", "News section length",
                "Sources present", "Iran/regional coverage", "Intel feed present",
                "Timestamp footer", "Rumor labeling", "Custom length (news-only)",
            ]:
                results.append(TestResult(name, SKIP, skip_msg))
            return results

        # ------------------------------------------------------------------
        # Test 2 — Combined article (single call with web_search tools)
        # ------------------------------------------------------------------
        print("  [2/8] Combined article (single call with web_search)...", end=" ", flush=True)
        news_text = ""
        x_text = ""
        try:
            prompt = build_combined_prompt(
                DEFAULT_TOPIC, DEFAULT_ARTICLE_LENGTH,
                DEFAULT_X_HANDLES, DEFAULT_X_SECTION_LENGTH,
            )
            raw = await call_grok(session, api_key, LIVE_SEARCH_MODEL, prompt, tools=search_tools)
            news_text, x_text = split_combined_response(raw)

            # Build final article the way coordinator does
            now_local = datetime.now().astimezone()
            tz_abbr = now_local.strftime("%Z") or "local"
            next_local = now_local + timedelta(hours=1)
            combined = news_text
            if x_text:
                combined += f"\n\n---\n\n{x_text}"
            combined += (
                f"\n\n---\n*Fetched: {fmt_time_12h(now_local)} {tz_abbr} · "
                f"Next update: {fmt_hhmm_12h(next_local)} {tz_abbr}*"
            )

            results.append(TestResult(
                "Combined article (news + intel)", PASS,
                f"Total {len(combined)} chars (news {len(news_text)} + intel {len(x_text)})",
                combined,
            ))
            print(f"PASS ({len(combined)} chars)")
        except Exception as e:
            results.append(TestResult("Combined article (news + intel)", FAIL, str(e)))
            print("FAIL")

        # ------------------------------------------------------------------
        # Test 3 — News section length compliance
        # ------------------------------------------------------------------
        print("  [3/8] News section length...", end=" ", flush=True)
        if news_text:
            lo = int(DEFAULT_ARTICLE_LENGTH * 0.5)
            actual = len(news_text)
            if actual >= lo:
                results.append(TestResult(
                    "News section length", PASS,
                    f"{actual} chars (target {DEFAULT_ARTICLE_LENGTH}, min {lo})",
                ))
                print("PASS")
            else:
                results.append(TestResult(
                    "News section length", FAIL,
                    f"{actual} chars below minimum {lo}",
                ))
                print("FAIL")
        else:
            results.append(TestResult("News section length", SKIP, "No news section"))
            print("SKIP")

        # ------------------------------------------------------------------
        # Test 4 — Sources present in news section
        # ------------------------------------------------------------------
        print("  [4/8] Sources present...", end=" ", flush=True)
        if news_text:
            sources = extract_sources(news_text)
            if sources:
                results.append(TestResult(
                    "Sources present", PASS,
                    f"Found: {', '.join(sources)}",
                ))
                print(f"PASS ({len(sources)} sources)")
            else:
                results.append(TestResult("Sources present", FAIL, "No *Sources:* line found"))
                print("FAIL")
        else:
            results.append(TestResult("Sources present", SKIP, "No news section"))
            print("SKIP")

        # ------------------------------------------------------------------
        # Test 5 — Iran/regional coverage
        # ------------------------------------------------------------------
        print("  [5/8] Iran/regional coverage...", end=" ", flush=True)
        if news_text:
            keywords = ["iran", "hezbollah", "hamas", "gaza", "lebanon", "west bank"]
            found = [kw for kw in keywords if kw in news_text.lower()]
            if found:
                results.append(TestResult(
                    "Iran/regional coverage", PASS,
                    f"Topics present: {', '.join(found)}",
                ))
                print(f"PASS ({', '.join(found)})")
            else:
                results.append(TestResult("Iran/regional coverage", FAIL, "No regional topics found"))
                print("FAIL")
        else:
            results.append(TestResult("Iran/regional coverage", SKIP, "No news section"))
            print("SKIP")

        # ------------------------------------------------------------------
        # Test 6 — Intel feed present and well-formed
        # ------------------------------------------------------------------
        print("  [6/8] Intel feed present...", end=" ", flush=True)
        if x_text:
            has_headline = "Intel Feed" in x_text
            has_sources = "X Sources" in x_text or "Sources" in x_text
            has_bullets = "- " in x_text or "• " in x_text
            if has_headline and has_sources and has_bullets:
                results.append(TestResult(
                    "Intel feed present", PASS,
                    f"{len(x_text)} chars, headline ✓, bullets ✓, sources ✓",
                    x_text,
                ))
                print(f"PASS ({len(x_text)} chars)")
            else:
                missing = []
                if not has_headline: missing.append("headline")
                if not has_bullets:  missing.append("bullets")
                if not has_sources:  missing.append("sources")
                results.append(TestResult("Intel feed present", FAIL, f"Missing: {', '.join(missing)}", x_text))
                print("FAIL")
        else:
            results.append(TestResult(
                "Intel feed present", FAIL,
                f"Delimiter '{_INTEL_DELIMITER}' not found — model did not split sections",
            ))
            print("FAIL")

        # ------------------------------------------------------------------
        # Test 7 — Rumor labeling
        # ------------------------------------------------------------------
        print("  [7/8] Rumor labeling...", end=" ", flush=True)
        try:
            rumor_article = await call_grok(session, api_key, LIVE_SEARCH_MODEL, RUMOR_TEST_PROMPT)
            if "Unconfirmed:" in rumor_article:
                results.append(TestResult(
                    "Rumor labeling", PASS,
                    '"Unconfirmed:" label present',
                    rumor_article,
                ))
                print("PASS")
            else:
                results.append(TestResult(
                    "Rumor labeling", FAIL,
                    '"Unconfirmed:" label NOT found',
                    rumor_article,
                ))
                print("FAIL")
        except Exception as e:
            results.append(TestResult("Rumor labeling", FAIL, str(e)))
            print("FAIL")

        # ------------------------------------------------------------------
        # Test 8 — Custom length (news-only, no X intel)
        # ------------------------------------------------------------------
        print("  [8/8] Custom length (news-only, 1000 chars)...", end=" ", flush=True)
        try:
            prompt = build_news_only_prompt(DEFAULT_TOPIC, 1000)
            custom_article = await call_grok(
                session, api_key, LIVE_SEARCH_MODEL, prompt,
                tools=[{"type": "web_search"}],
            )
            lo = 500
            actual = len(custom_article)
            status = PASS if actual >= lo else FAIL
            results.append(TestResult(
                "Custom length (news-only)", status,
                f"{actual} chars (target 1000, min {lo})",
                custom_article,
            ))
            print(f"{status} ({actual} chars)")
        except Exception as e:
            results.append(TestResult("Custom length (news-only)", FAIL, str(e)))
            print("FAIL")

    return results


def write_output(results: list[TestResult], output_path: str) -> None:
    lines = [
        "# Israel News Integration — Test Results\n",
        f"Date: {datetime.now().date().isoformat()}\n",
        "---\n",
        "## Summary\n",
    ]
    for r in results:
        lines.append(f"- {r}\n")

    passed = sum(1 for r in results if r.status == PASS)
    failed = sum(1 for r in results if r.status == FAIL)
    lines.append(f"\n**{passed} passed, {failed} failed**\n")

    lines.append("\n---\n\n## Detailed Output\n")
    for r in results:
        if r.output:
            lines.append(f"\n### {r.name}\n\n```\n{r.output}\n```\n")

    with open(output_path, "w") as f:
        f.writelines(lines)


async def main() -> int:
    api_key = os.environ.get("GROK_API_KEY", "").strip()
    if not api_key:
        print("ERROR: Set the GROK_API_KEY environment variable before running.")
        print("  Example: GROK_API_KEY=xai-... python3 test_local.py")
        return 1

    output_path = os.path.join(os.path.dirname(__file__), "test_output.md")

    print(f"\nIsrael News — End-to-End Tests")
    print(f"  Model : {LIVE_SEARCH_MODEL} (with web_search tools)")
    print(f"  Output: {output_path}\n")

    results = await run_tests(api_key)

    write_output(results, output_path)

    print(f"\nResults written to {output_path}")
    print("-" * 40)
    for r in results:
        print(f"  {r}")

    passed = sum(1 for r in results if r.status == PASS)
    failed = sum(1 for r in results if r.status == FAIL)
    print(f"\n{passed} passed, {failed} failed")

    return 0 if failed == 0 else 1


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
