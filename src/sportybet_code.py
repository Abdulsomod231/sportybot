"""
sportybet_code.py  –  Build a SportyBet shareable betslip code

SportyBet's share format:
  https://www.sportybet.com/ng/share/betslip?shareCode=XXXXXXXX

The shareCode is generated client-side on the SportyBet website.
Since there is no public API to generate codes, this module:

  1. Uses Selenium/requests to log in (optional) and post the slip
  2. OR formats the picks as a ready-to-copy betslip list with
     all match IDs, so the user can paste it on SportyBet manually
     (most reliable approach without violating ToS)

For a fully automated approach you need:
  - A SportyBet account
  - The match event IDs from SportyBet's internal API
  - A headless browser (Playwright) to submit the slip and capture the code

This module provides BOTH:
  (A) Auto code generation via headless browser  [requires Playwright]
  (B) Formatted manual betslip text as fallback
"""

import json
import logging
import datetime
from dataclasses import dataclass
from typing import Optional
from src.predictor import Pick

log = logging.getLogger(__name__)


# ──────────────────────────────────────────────
#  SPORTYBET INTERNAL EVENT LOOKUP
#  (reverse-engineered public endpoint)
# ──────────────────────────────────────────────

SPORTYBET_EVENTS_URL = "https://www.sportybet.com/api/ng/factsCenter/pcEventList"
SPORTYBET_SHARE_URL  = "https://www.sportybet.com/ng/share/betslip"


def find_sportybet_event_id(home: str, away: str) -> Optional[str]:
    """
    Query SportyBet's public facts endpoint to find the event ID
    for a match. Returns None if not found.
    """
    import requests
    try:
        params = {
            "sportId": "sr:sport:1",   # football
            "marketId": "1",
            "_t": str(int(datetime.datetime.now().timestamp() * 1000)),
        }
        headers = {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                          "AppleWebKit/537.36 (KHTML, like Gecko) "
                          "Chrome/124.0.0.0 Safari/537.36",
            "Referer": "https://www.sportybet.com/ng/",
            "Accept": "application/json",
        }
        r = requests.get(SPORTYBET_EVENTS_URL, params=params,
                         headers=headers, timeout=10)
        r.raise_for_status()
        data = r.json()

        for tournament in data.get("data", {}).get("tournaments", []):
            for event in tournament.get("events", []):
                h = event.get("homeTeamName", "").lower()
                a = event.get("awayTeamName", "").lower()
                if home.lower()[:5] in h and away.lower()[:5] in a:
                    return str(event.get("eventId"))
    except Exception as e:
        log.warning(f"SportyBet event lookup failed: {e}")
    return None


# ──────────────────────────────────────────────
#  AUTO CODE GENERATION  (Playwright headless)
# ──────────────────────────────────────────────

def generate_sportybet_code_auto(picks: list[Pick]) -> Optional[str]:
    """
    Uses Playwright to:
    1. Open sportybet.com
    2. Add each pick to betslip
    3. Click "Share" and capture the code

    Requires: pip install playwright && playwright install chromium
    Returns the share code string or None on failure.
    """
    try:
        from playwright.sync_api import sync_playwright

        with sync_playwright() as pw:
            browser = pw.chromium.launch(headless=True)
            page = browser.new_page()
            page.goto("https://www.sportybet.com/ng/", timeout=30000)
            page.wait_for_load_state("networkidle")

            added = 0
            for pick in picks:
                event_id = find_sportybet_event_id(pick.home, pick.away)
                if not event_id:
                    log.warning(f"No SportyBet event ID for {pick.match}")
                    continue

                # Navigate to match page
                match_url = f"https://www.sportybet.com/ng/sport/football?eventId={event_id}"
                page.goto(match_url, timeout=15000)
                page.wait_for_load_state("domcontentloaded")

                # Try clicking the correct market outcome
                # This selector may need updating if SportyBet changes their DOM
                try:
                    market_label = pick.market.split("(")[0].strip()
                    # Click the market outcome button matching our pick label
                    page.click(f"text={market_label}", timeout=5000)
                    added += 1
                    log.info(f"Added to slip: {pick.match} – {pick.market}")
                except Exception as ce:
                    log.warning(f"Could not click market for {pick.match}: {ce}")

            if added == 0:
                browser.close()
                return None

            # Open betslip and share
            page.click("text=Share", timeout=10000)
            page.wait_for_selector("[class*='share-code']", timeout=10000)
            code_el = page.query_selector("[class*='share-code']")
            code = code_el.inner_text().strip() if code_el else None

            browser.close()
            log.info(f"Generated SportyBet share code: {code}")
            return code

    except ImportError:
        log.error("Playwright not installed. Run: pip install playwright && playwright install chromium")
        return None
    except Exception as e:
        log.error(f"Auto code generation failed: {e}")
        return None


# ──────────────────────────────────────────────
#  FORMAT BETSLIP AS READY-TO-SHARE TEXT
# ──────────────────────────────────────────────

def format_betslip_for_manual_entry(picks: list[Pick]) -> str:
    """
    Returns a nicely formatted betslip that users can use to
    manually recreate the slip on SportyBet or any bookmaker.
    """
    import math
    lines = []
    lines.append("📋 BETSLIP – Copy each game into SportyBet\n")
    lines.append("─" * 35)

    total_odds = 1.0
    for i, p in enumerate(picks, 1):
        total_odds *= p.odds
        lines.append(
            f"{i:>2}. {p.emoji} {p.match}\n"
            f"    Market : {p.market}\n"
            f"    Odds   : {p.odds:.2f}  (conf: {p.confidence:.0f}%)\n"
            f"    League : {p.league}\n"
        )

    lines.append("─" * 35)
    lines.append(f"🎰 TOTAL COMBINED ODDS : {total_odds:,.0f}")
    lines.append(f"📊 NUMBER OF PICKS     : {len(picks)}")
    lines.append(f"📅 DATE                : {datetime.date.today()}")
    lines.append("\n🔗 To get code: Add all games to your SportyBet betslip → tap Share")
    return "\n".join(lines)
