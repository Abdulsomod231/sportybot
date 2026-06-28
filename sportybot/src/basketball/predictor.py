"""basketball/predictor.py – Basketball prediction engine"""

import math, logging
from dataclasses import dataclass
from typing import Optional
from config import MIN_PICK_ODDS, MAX_PICK_ODDS

log = logging.getLogger(__name__)

@dataclass
class Pick:
    match: str; home: str; away: str; league: str
    market: str; market_type: str; odds: float
    confidence: float; reason: str; emoji: str = "🏀"

def score_moneyline(home_form, away_form, h2h):
    picks = []
    hf, af = home_form.get("form_score",0), away_form.get("form_score",0)
    conf = _clamp(45+(hf-af)*4+h2h.get("home_wins",0)*5)
    picks.append(("Home Win", "ml_home", conf, f"Home form {home_form.get('form','?')}"))
    conf = _clamp(45+(af-hf)*4+h2h.get("away_wins",0)*5)
    picks.append(("Away Win", "ml_away", conf, f"Away form {away_form.get('form','?')}"))
    return picks

def score_totals(home_form, away_form, h2h):
    picks = []
    combined = (home_form.get("avg_total_goals",213)+away_form.get("avg_total_goals",213)+h2h.get("avg_h2h_goals",210))/3
    for line in [205.5, 210.5, 215.5, 220.5]:
        picks.append((f"Over {line} Points", f"over_{line}", _clamp(45+(combined-line)*2), f"Avg pts: {combined:.1f}"))
        picks.append((f"Under {line} Points", f"under_{line}", _clamp(45+(line-combined)*2), f"Avg pts: {combined:.1f}"))
    return picks

def score_spreads(home_form, away_form):
    picks = []
    hs, hc = home_form.get("avg_goals_scored",108), home_form.get("avg_goals_conceded",105)
    as_, ac = away_form.get("avg_goals_scored",108), away_form.get("avg_goals_conceded",105)
    diff = (hs-hc)-(as_-ac)
    if diff > 3:
        picks.append(("Home -3.5 Spread", "spread_home", _clamp(55+diff*2), f"Pt diff: {diff:.1f}"))
    elif diff < -3:
        picks.append(("Away -3.5 Spread", "spread_away", _clamp(55+abs(diff)*2), f"Pt diff: {abs(diff):.1f}"))
    else:
        picks.append(("Home +3.5 Spread", "spread_home_plus", _clamp(50+abs(diff)*3), "Close matchup"))
    return picks

def score_double_chance(home_form, away_form):
    picks = []
    hf, af = home_form.get("form_score",0), away_form.get("form_score",0)
    picks.append(("Home or Draw", "dc_home", _clamp(60+(hf-af)*2), "Home advantage"))
    picks.append(("Away or Draw", "dc_away", _clamp(60+(af-hf)*2), "Away advantage"))
    return picks

def generate_candidates(fixtures, stats_map, odds_map) -> list[Pick]:
    candidates = []
    for fix in fixtures:
        hid, aid = fix["home_id"], fix["away_id"]
        home, away, league = fix["home_name"], fix["away_name"], fix["league_name"]
        match = f"{home} vs {away}"
        hf = stats_map.get(hid, _empty_form())
        af = stats_map.get(aid, _empty_form())
        h2h = stats_map.get(f"h2h_{hid}_{aid}", _empty_h2h())

        raw = []
        raw += score_moneyline(hf, af, h2h)
        raw += score_totals(hf, af, h2h)
        raw += score_spreads(hf, af)
        raw += score_double_chance(hf, af)

        game_odds = odds_map.get(match, {})
        for label, mkey, conf, reason in raw:
            from config import MIN_CONFIDENCE
            if conf < MIN_CONFIDENCE: continue
            odds = game_odds.get(mkey)
            if odds is None:
                continue
            if not (MIN_PICK_ODDS <= odds <= MAX_PICK_ODDS): continue
            candidates.append(Pick(match, home, away, league, label, mkey, odds, conf, reason, _emoji(mkey)))
    return candidates

# Leagues most people recognize and trust — these get a small priority
# boost when ranking picks, ahead of smaller/less-followed leagues.
MAJOR_LEAGUES = {"NBA", "EuroLeague", "WNBA", "Spanish ACB", "Turkish BSL"}

def select_picks(candidates: list[Pick]) -> list[Pick]:
    from config import TARGET_TOTAL_ODDS, NUM_PICKS
    seen, unique = set(), []
    for p in sorted(candidates, key=lambda x: -x.confidence):
        if p.match not in seen:
            seen.add(p.match); unique.append(p)

    target_per = TARGET_TOTAL_ODDS ** (1/max(NUM_PICKS,1))

    def rank_score(p):
        base = abs(p.odds - target_per) - p.confidence * 0.05
        # Major league + strong recent form (confidence already reflects
        # form, so this just nudges recognizable leagues slightly ahead
        # when picks are otherwise close in quality).
        if p.league in MAJOR_LEAGUES:
            base -= 1.5
        return base

    selected = sorted(unique, key=rank_score)[:NUM_PICKS]
    log.info(f"[BASKETBALL] Selected {len(selected)} picks, odds: {math.prod(p.odds for p in selected):,.0f}")
    return selected

def _clamp(v,lo=0,hi=100): return max(lo,min(hi,v))
def _confidence_to_odds(conf): return round(1/max(0.1,min(0.92,conf/100)),2)
def _emoji(key):
    m = {"ml_home":"🏠","ml_away":"✈️","spread_home":"📐","spread_away":"📐",
         "spread_home_plus":"🛡️","dc_home":"🛡️","dc_away":"🛡️"}
    if "over" in key: return "🔥"
    if "under" in key: return "🧱"
    return m.get(key, "🏀")
def _empty_form():
    return {"form":"WWLLL","wins":2,"losses":3,"draws":0,"form_score":6,
            "avg_goals_scored":108.0,"avg_goals_conceded":105.0,"avg_total_goals":213.0}
def _empty_h2h():
    return {"home_wins":2,"away_wins":2,"draws":0,"avg_h2h_goals":210.0,"matches":4}
