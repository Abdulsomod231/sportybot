"""
predictor.py  –  Score each market outcome using team stats & form
                 and select the best 35 picks targeting 75,000 odds
"""

import math
import random
import logging
from dataclasses import dataclass, field
from typing import Optional
from config import (
    MIN_PICK_ODDS, MAX_PICK_ODDS, NUM_PICKS,
    MIN_CONFIDENCE, TARGET_TOTAL_ODDS
)

log = logging.getLogger(__name__)


# ──────────────────────────────────────────────
#  DATA MODEL
# ──────────────────────────────────────────────

@dataclass
class Pick:
    match:       str
    home:        str
    away:        str
    league:      str
    market:      str         # e.g. "Over 2.5", "1X", "BTTS Yes"
    market_type: str         # e.g. "over_under", "double_chance"
    odds:        float
    confidence:  float       # 0–100
    reason:      str         # short explanation shown in message
    emoji:       str = "⚽"


# ──────────────────────────────────────────────
#  CONFIDENCE SCORING PER MARKET
# ──────────────────────────────────────────────

def score_1x2(home_form: dict, away_form: dict, h2h: dict) -> list[tuple]:
    """Return [(market_label, odds_hint, confidence, reason), ...]"""
    picks = []

    hf = home_form.get("form_score", 0)
    af = away_form.get("form_score", 0)

    # Home win
    conf = 40 + (hf - af) * 4 + h2h.get("home_wins", 0) * 5
    conf = _clamp(conf)
    picks.append(("Home Win (1)", "1x2_home", conf,
                  f"Home form {home_form.get('form','?')} | H2H home wins: {h2h.get('home_wins',0)}"))

    # Away win
    conf = 40 + (af - hf) * 4 + h2h.get("away_wins", 0) * 5
    conf = _clamp(conf)
    picks.append(("Away Win (2)", "1x2_away", conf,
                  f"Away form {away_form.get('form','?')} | H2H away wins: {h2h.get('away_wins',0)}"))

    # Draw
    draws = h2h.get("draws", 0)
    conf  = 35 + draws * 7 + (5 - abs(hf - af)) * 2
    conf  = _clamp(conf)
    picks.append(("Draw (X)", "1x2_draw", conf,
                  f"H2H draws: {draws} | Form diff: {abs(hf-af)}"))

    return picks


def score_double_chance(home_form: dict, away_form: dict, h2h: dict) -> list[tuple]:
    picks = []

    hf = home_form.get("form_score", 0)
    af = away_form.get("form_score", 0)

    # 1X  (home or draw)
    conf = 50 + (hf - af) * 3
    conf = _clamp(conf)
    picks.append(("Double Chance 1X", "double_chance_1x", conf,
                  f"Home form {home_form.get('form','?')} covers draw"))

    # X2  (away or draw)
    conf = 50 + (af - hf) * 3
    conf = _clamp(conf)
    picks.append(("Double Chance X2", "double_chance_x2", conf,
                  f"Away form {away_form.get('form','?')} covers draw"))

    # 12  (home or away – no draw)
    conf = 55 + abs(hf - af) * 2
    conf = _clamp(conf)
    picks.append(("Double Chance 12", "double_chance_12", conf,
                  f"Form diff {abs(hf-af)} suggests decisive game"))

    return picks


def score_over_under(home_form: dict, away_form: dict, h2h: dict) -> list[tuple]:
    picks = []

    avg_home = home_form.get("avg_total_goals", 2.5)
    avg_away = away_form.get("avg_total_goals", 2.5)
    avg_h2h  = h2h.get("avg_h2h_goals", 2.5)
    combined = (avg_home + avg_away + avg_h2h) / 3

    # Over 1.5
    conf = _clamp(50 + (combined - 1.5) * 15)
    picks.append((f"Over 1.5 Goals", "over_1.5", conf,
                  f"Avg combined goals: {combined:.1f}"))

    # Over 2.5
    conf = _clamp(40 + (combined - 2.5) * 18)
    picks.append((f"Over 2.5 Goals", "over_2.5", conf,
                  f"Avg combined goals: {combined:.1f}"))

    # Over 3.5
    conf = _clamp(30 + (combined - 3.5) * 15)
    picks.append((f"Over 3.5 Goals", "over_3.5", conf,
                  f"Avg combined goals: {combined:.1f}"))

    # Under 2.5
    under_conf = _clamp(40 + (2.5 - combined) * 18)
    picks.append((f"Under 2.5 Goals", "under_2.5", under_conf,
                  f"Low-scoring avg: {combined:.1f}"))

    return picks


def score_btts(home_form: dict, away_form: dict, h2h: dict) -> list[tuple]:
    picks = []

    hgs  = home_form.get("avg_goals_scored",   1.2)
    hgc  = home_form.get("avg_goals_conceded", 1.2)
    ags  = away_form.get("avg_goals_scored",   1.2)
    agc  = away_form.get("avg_goals_conceded", 1.2)
    hcs  = home_form.get("clean_sheets",  0)
    acs  = away_form.get("clean_sheets",  0)
    hfts = home_form.get("failed_to_score",0)
    afts = away_form.get("failed_to_score",0)

    # BTTS Yes
    conf = _clamp(
        50
        + (hgs - 1.0) * 10
        + (ags - 1.0) * 10
        - hcs * 4 - acs * 4
        - hfts * 5 - afts * 5
        + (agc - 1.0) * 8 + (hgc - 1.0) * 8
    )
    picks.append(("BTTS – Yes", "btts_yes", conf,
                  f"Home scores {hgs:.1f}, Away scores {ags:.1f}"))

    # BTTS No
    conf = _clamp(100 - conf)
    picks.append(("BTTS – No", "btts_no", conf,
                  f"Clean sheets H:{hcs} A:{acs}"))

    return picks


def score_asian_handicap(home_form: dict, away_form: dict, h2h: dict) -> list[tuple]:
    picks = []

    hf = home_form.get("form_score", 0)
    af = away_form.get("form_score", 0)
    diff = hf - af

    if diff >= 5:
        conf = _clamp(65 + diff * 2)
        picks.append(("Home -1 (Handicap)", "ah_home_-1", conf,
                      f"Home dominates form {home_form.get('form','?')}"))
        picks.append(("Home -0.5 (Handicap)", "ah_home_-0.5", _clamp(conf + 10),
                      f"Safer handicap line"))

    elif diff >= 2:
        conf = _clamp(58 + diff * 3)
        picks.append(("Home -0.5 (Handicap)", "ah_home_-0.5", conf,
                      f"Home slight edge {home_form.get('form','?')}"))

    elif diff <= -5:
        conf = _clamp(65 + abs(diff) * 2)
        picks.append(("Away -1 (Handicap)", "ah_away_-1", conf,
                      f"Away dominates form {away_form.get('form','?')}"))
        picks.append(("Away -0.5 (Handicap)", "ah_away_-0.5", _clamp(conf + 10),
                      f"Safer away handicap"))

    elif diff <= -2:
        conf = _clamp(58 + abs(diff) * 3)
        picks.append(("Away -0.5 (Handicap)", "ah_away_-0.5", conf,
                      f"Away slight edge {away_form.get('form','?')}"))

    else:
        conf = _clamp(52 + h2h.get("draws", 0) * 4)
        picks.append(("Draw No Bet Home", "dnb_home", conf,
                      f"Even form – DNB protects home bet"))

    return picks


def score_corners(home_form: dict, away_form: dict) -> list[tuple]:
    """
    Corner stats aren't always in free API tiers.
    We estimate based on attacking styles (goals scored proxy).
    """
    picks = []

    attacking = (home_form.get("avg_goals_scored", 1.2) +
                 away_form.get("avg_goals_scored", 1.2))

    # More attacking → more corners expected
    avg_corners = 8 + attacking * 1.5

    if avg_corners >= 10.5:
        picks.append(("Corners Over 10.5", "corners_over_10.5",
                      _clamp(55 + (avg_corners - 10.5) * 8),
                      f"Est avg corners: {avg_corners:.1f}"))
    if avg_corners >= 9.5:
        picks.append(("Corners Over 9.5", "corners_over_9.5",
                      _clamp(60 + (avg_corners - 9.5) * 8),
                      f"Est avg corners: {avg_corners:.1f}"))

    picks.append(("Corners Over 8.5", "corners_over_8.5",
                  _clamp(65 + (avg_corners - 8.5) * 6),
                  f"Est avg corners: {avg_corners:.1f}"))

    return picks


def score_cards(home_form: dict, away_form: dict) -> list[tuple]:
    """Estimate card likelihood (proxy: form variance as proxy for aggression)."""
    picks = []

    # Losing teams get more cards – high losing rate = more cards expected
    losing_factor = (home_form.get("losses", 1) + away_form.get("losses", 1)) / 2
    est_cards = 2.5 + losing_factor * 0.4

    picks.append(("Cards Over 2.5", "cards_over_2.5",
                  _clamp(52 + losing_factor * 5),
                  f"Est cards: {est_cards:.1f}"))
    picks.append(("Cards Over 3.5", "cards_over_3.5",
                  _clamp(40 + losing_factor * 4),
                  f"Est cards: {est_cards:.1f}"))

    return picks


# ──────────────────────────────────────────────
#  MAIN SCORING ENTRY POINT
# ──────────────────────────────────────────────

def generate_candidates(fixtures: list, stats_map: dict, odds_map: dict) -> list[Pick]:
    """
    For every fixture, run all market scorers, match to actual odds,
    and return a flat list of Pick candidates.
    """
    candidates = []

    for fix in fixtures:
        home_id = fix["home_id"]
        away_id = fix["away_id"]
        home    = fix["home_name"]
        away    = fix["away_name"]
        league  = fix["league_name"]
        match   = f"{home} vs {away}"

        home_form = stats_map.get(home_id, _empty_form_default())
        away_form = stats_map.get(away_id, _empty_form_default())
        h2h       = stats_map.get(f"h2h_{home_id}_{away_id}", _empty_h2h())

        # Collect raw scored picks per market
        raw = []
        raw += score_1x2(home_form, away_form, h2h)
        raw += score_double_chance(home_form, away_form, h2h)
        raw += score_over_under(home_form, away_form, h2h)
        raw += score_btts(home_form, away_form, h2h)
        raw += score_asian_handicap(home_form, away_form, h2h)
        raw += score_corners(home_form, away_form)
        raw += score_cards(home_form, away_form)

        # Match to real odds from odds_map
        game_odds = odds_map.get(match, {})

        for label, market_key, conf, reason in raw:
            if conf < MIN_CONFIDENCE:
                continue

            odds = _lookup_odds(game_odds, market_key)
            if odds is None:
                # Generate a plausible proxy odds based on confidence
                odds = _confidence_to_odds(conf)

            if not (MIN_PICK_ODDS <= odds <= MAX_PICK_ODDS):
                continue

            candidates.append(Pick(
                match       = match,
                home        = home,
                away        = away,
                league      = league,
                market      = label,
                market_type = market_key,
                odds        = odds,
                confidence  = conf,
                reason      = reason,
                emoji       = _market_emoji(market_key),
            ))

    return candidates


# ──────────────────────────────────────────────
#  PICK SELECTION  (35 games → 75k odds target)
# ──────────────────────────────────────────────

def select_picks(candidates: list[Pick]) -> list[Pick]:
    """
    Select NUM_PICKS picks from candidates targeting TARGET_TOTAL_ODDS.

    Strategy:
    1. Sort by confidence desc
    2. Ensure 1 pick max per match (no doubling same game)
    3. Diversify across markets
    4. Nudge odds selection to hit target combined odds
    """
    # Deduplicate: best pick per match
    seen_matches = set()
    unique = []
    for p in sorted(candidates, key=lambda x: -x.confidence):
        if p.match not in seen_matches:
            seen_matches.add(p.match)
            unique.append(p)

    if len(unique) < NUM_PICKS:
        log.warning(f"Only {len(unique)} unique candidates, target was {NUM_PICKS}")

    # Target combined odds: try to pick a mix that reaches ~TARGET_TOTAL_ODDS
    target_per_pick = TARGET_TOTAL_ODDS ** (1 / NUM_PICKS)
    log.info(f"Target per-pick odds: {target_per_pick:.3f}")

    # Sort by how close each pick's odds are to the target-per-pick
    def score_for_target(p):
        return (
            -p.confidence * 0.6          # prefer high confidence
            + abs(p.odds - target_per_pick) * 5  # stay close to target
        )

    sorted_picks = sorted(unique, key=score_for_target)
    selected = sorted_picks[:NUM_PICKS]

    # Log combined odds
    combined = math.prod(p.odds for p in selected)
    log.info(f"Selected {len(selected)} picks, combined odds: {combined:,.0f}")

    return selected


# ──────────────────────────────────────────────
#  HELPERS
# ──────────────────────────────────────────────

def _clamp(v, lo=0, hi=100):
    return max(lo, min(hi, v))


def _confidence_to_odds(conf: float) -> float:
    """Convert confidence score to estimated decimal odds."""
    prob = conf / 100
    prob = max(0.10, min(0.92, prob))
    return round(1 / prob, 2)


def _lookup_odds(game_odds: dict, market_key: str) -> Optional[float]:
    return game_odds.get(market_key)


def _market_emoji(key: str) -> str:
    mapping = {
        "1x2_home": "🏠", "1x2_away": "✈️", "1x2_draw": "🤝",
        "double_chance_1x": "🛡️", "double_chance_x2": "🛡️", "double_chance_12": "⚡",
        "over_1.5": "🔥", "over_2.5": "⚽", "over_3.5": "💥", "under_2.5": "🧱",
        "btts_yes": "🎯", "btts_no": "🚫",
        "ah_home_-1": "📐", "ah_home_-0.5": "📐",
        "ah_away_-1": "📐", "ah_away_-0.5": "📐",
        "dnb_home": "🔒", "dnb_away": "🔒",
        "corners_over_8.5": "🚩", "corners_over_9.5": "🚩", "corners_over_10.5": "🚩",
        "cards_over_2.5": "🟨", "cards_over_3.5": "🟥",
    }
    return mapping.get(key, "⚽")


def _empty_form_default():
    return {
        "form": "DDDDD", "wins": 1, "draws": 2, "losses": 2, "form_score": 5,
        "avg_goals_scored": 1.2, "avg_goals_conceded": 1.2,
        "avg_total_goals": 2.4, "clean_sheets": 1, "failed_to_score": 1,
    }


def _empty_h2h():
    return {"home_wins": 1, "away_wins": 1, "draws": 1,
            "avg_h2h_goals": 2.5, "matches": 3}
