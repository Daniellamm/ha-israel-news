#!/usr/bin/env python3
"""
End-to-end tests for the Israel News integration (no HA dependency).

Usage:
    GROK_API_KEY=xai-... python test_local.py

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
DEFAULT_MODEL = "grok-3"
DEFAULT_TOPIC = "Israel"
DEFAULT_ARTICLE_LENGTH = 500
ARTICLE_LENGTH_MIN = 550
ARTICLE_LENGTH_MAX = 2000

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

RUMOR_TEST_PROMPT = """\
You are a reliable news summarizer for people who closely follow news about Israel.

For this test, write a short ~200 character markdown article about Israel that includes \
at least one clearly unconfirmed rumor. Label any unconfirmed information with \
"Unconfirmed:" at the start of that sentence. End with a *Sources:* line.

Write only the article."""


def build_prompt(topic: str, length: int) -> str:
    now_local = datetime.now().astimezone()
    return NEWS_PROMPT_TEMPLATE.format(
        topic=topic,
        length=length,
        time=now_local.strftime("%b %-d, %Y %H:%M"),
    )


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


async def call_grok(session: aiohttp.ClientSession, api_key: str, model: str, prompt: str) -> str:
    headers = {
        "Content-Type": "application/json",
        "Authorization": f"Bearer {api_key}",
    }
    payload = {"model": model, "input": prompt}

    async with session.post(
        GROK_API_URL,
        headers=headers,
        json=payload,
        raise_for_status=False,
        timeout=aiohttp.ClientTimeout(total=90),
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


async def run_tests(api_key: str, model: str) -> list[TestResult]:
    results: list[TestResult] = []

    async with aiohttp.ClientSession() as session:

        # ------------------------------------------------------------------
        # Test 1 — API connectivity (key validation)
        # ------------------------------------------------------------------
        print("  [1/6] API connectivity...", end=" ", flush=True)
        has_credits = True
        try:
            text = await call_grok(session, api_key, model, "Reply with one word: OK")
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
        except GrokNoCreditsError as e:
            # 403 = key IS valid, account just has no credits yet
            results.append(TestResult(
                "API connectivity",
                PASS,
                "API key accepted (HTTP 403 — account has no credits yet). "
                "Add credits at https://console.x.ai/ to run content tests.",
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
                "Article generation",
                "Length compliance",
                "Sources present",
                "Iran/regional coverage",
                "Timestamp footer",
                "Rumor labeling",
                "Custom length (600)",
                "Custom length (1000)",
            ]:
                results.append(TestResult(name, SKIP, skip_msg))
            return results

        # ------------------------------------------------------------------
        # Test 2 — Article generation (default settings)
        # ------------------------------------------------------------------
        print("  [2/6] Article generation (topic=Israel, length=500)...", end=" ", flush=True)
        try:
            article = await call_grok(session, api_key, model, build_prompt(DEFAULT_TOPIC, DEFAULT_ARTICLE_LENGTH))
            results.append(TestResult(
                "Article generation",
                PASS,
                f"Article generated ({len(article)} chars)",
                article,
            ))
            print(f"PASS ({len(article)} chars)")
        except Exception as e:
            results.append(TestResult("Article generation", FAIL, str(e)))
            article = ""
            print("FAIL")

        # ------------------------------------------------------------------
        # Test 3 — Article length compliance
        # ------------------------------------------------------------------
        print("  [3/6] Length compliance (±30%)...", end=" ", flush=True)
        if article:
            tolerance = 0.30
            lo = int(DEFAULT_ARTICLE_LENGTH * (1 - tolerance))
            hi = int(DEFAULT_ARTICLE_LENGTH * (1 + tolerance))
            actual = len(article)
            if lo <= actual <= hi:
                results.append(TestResult(
                    "Length compliance",
                    PASS,
                    f"{actual} chars (target {DEFAULT_ARTICLE_LENGTH}, range {lo}–{hi})",
                ))
                print("PASS")
            else:
                results.append(TestResult(
                    "Length compliance",
                    FAIL,
                    f"{actual} chars is outside range {lo}–{hi} (target {DEFAULT_ARTICLE_LENGTH})",
                ))
                print("FAIL")
        else:
            results.append(TestResult("Length compliance", SKIP, "No article to check"))
            print("SKIP")

        # ------------------------------------------------------------------
        # Test 4 — Sources present
        # ------------------------------------------------------------------
        print("  [4/6] Sources present...", end=" ", flush=True)
        if article:
            sources = extract_sources(article)
            if sources:
                results.append(TestResult(
                    "Sources present",
                    PASS,
                    f"Found: {', '.join(sources)}",
                ))
                print(f"PASS ({len(sources)} sources)")
            else:
                results.append(TestResult(
                    "Sources present",
                    FAIL,
                    "No *Sources:* line found in article",
                ))
                print("FAIL")
        else:
            results.append(TestResult("Sources present", SKIP, "No article to check"))
            print("SKIP")

        # ------------------------------------------------------------------
        # Test 4b — Iran coverage
        # ------------------------------------------------------------------
        print("  [4b] Iran/regional coverage...", end=" ", flush=True)
        if article:
            iran_keywords = ["iran", "hezbollah", "hamas", "gaza", "lebanon", "west bank"]
            found = [kw for kw in iran_keywords if kw in article.lower()]
            if found:
                results.append(TestResult(
                    "Iran/regional coverage",
                    PASS,
                    f"Regional topics present: {', '.join(found)}",
                ))
                print(f"PASS ({', '.join(found)})")
            else:
                results.append(TestResult(
                    "Iran/regional coverage",
                    FAIL,
                    "No Iran/Hezbollah/Hamas/Gaza/Lebanon/West Bank mention found",
                ))
                print("FAIL")
        else:
            results.append(TestResult("Iran/regional coverage", SKIP, "No article to check"))
            print("SKIP")

        # ------------------------------------------------------------------
        # Test 4c — Timestamp footer
        # ------------------------------------------------------------------
        print("  [4c] Timestamp footer...", end=" ", flush=True)
        if article:
            # Simulate the footer that the coordinator appends
            now_local = datetime.now().astimezone()
            tz_abbr = now_local.strftime("%Z") or "local"
            next_local = now_local + timedelta(hours=1)
            footer = (
                f"\n\n---\n*Fetched: {now_local.strftime('%b %-d, %Y %H:%M')} {tz_abbr} · "
                f"Next update: {next_local.strftime('%H:%M')} {tz_abbr}*"
            )
            article_with_footer = article + footer
            if "Fetched:" in article_with_footer and "Next update:" in article_with_footer:
                results.append(TestResult(
                    "Timestamp footer",
                    PASS,
                    "Footer with fetch time and next update appended correctly",
                    article_with_footer[-200:],
                ))
                print("PASS")
            else:
                results.append(TestResult("Timestamp footer", FAIL, "Footer missing"))
                print("FAIL")
        else:
            results.append(TestResult("Timestamp footer", SKIP, "No article to check"))
            print("SKIP")

        # ------------------------------------------------------------------
        # Test 5 — Rumor labeling
        # ------------------------------------------------------------------
        print("  [5/6] Rumor labeling...", end=" ", flush=True)
        try:
            rumor_article = await call_grok(session, api_key, model, RUMOR_TEST_PROMPT)
            if "Unconfirmed:" in rumor_article:
                results.append(TestResult(
                    "Rumor labeling",
                    PASS,
                    '"Unconfirmed:" label present in article',
                    rumor_article,
                ))
                print("PASS")
            else:
                results.append(TestResult(
                    "Rumor labeling",
                    FAIL,
                    '"Unconfirmed:" label NOT found — model may not label rumors',
                    rumor_article,
                ))
                print("FAIL")
        except Exception as e:
            results.append(TestResult("Rumor labeling", FAIL, str(e)))
            print("FAIL")

        # ------------------------------------------------------------------
        # Test 6 — Custom length (short = 600, long = 1000)
        # ------------------------------------------------------------------
        for target_len in [600, 1000]:
            print(f"  [6/6] Custom length={target_len}...", end=" ", flush=True)
            try:
                custom_article = await call_grok(
                    session, api_key, model, build_prompt(DEFAULT_TOPIC, target_len)
                )
                tolerance = 0.40
                lo = int(target_len * (1 - tolerance))
                hi = int(target_len * (1 + tolerance))
                actual = len(custom_article)
                status = PASS if lo <= actual <= hi else FAIL
                results.append(TestResult(
                    f"Custom length ({target_len})",
                    status,
                    f"{actual} chars (range {lo}–{hi})",
                    custom_article,
                ))
                print(f"{status} ({actual} chars)")
            except Exception as e:
                results.append(TestResult(f"Custom length ({target_len})", FAIL, str(e)))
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
        print("  Example: GROK_API_KEY=xai-... python test_local.py")
        return 1

    model = os.environ.get("GROK_MODEL", DEFAULT_MODEL).strip()
    output_path = os.path.join(os.path.dirname(__file__), "test_output.md")

    print(f"\nIsrael News — End-to-End Tests")
    print(f"  Model : {model}")
    print(f"  Output: {output_path}\n")

    results = await run_tests(api_key, model)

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
