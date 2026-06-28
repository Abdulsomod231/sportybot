"""football/predictor.py – Football prediction engine"""

import math, logging
from dataclasses import dataclass
from typing import Optional
from config import MIN_PICK_ODDS, MAX_PICK_ODDS

log = logging.getLogger(__name__)

@dataclass
class Pick:
    match: str; home: str; away: str; league: str
    market: str; market_type: str; odds: float
    confidence: float; reason: str; emoji: str = "⚽"

def score_1x2(home_form, away_form, h2h):
    picks = []
    hf, af = home_form.get("form_score",0), away_form.get("form_score",0)
    conf = _clamp(40+(hf-af)*4+h2h.get("home_wins",0)*5)
    picks.append(("Home Win (1)", "1x2_home", conf, f"Home form {home_form.get('form','?')}"))
    conf = _clamp(40+(af-hf)*4+h2h.get("away_wins",0)*5)
    picks.append(("Away Win (2)", "1x2_away", conf, f"Away form {away_form.get('form','?')}"))
    conf = _clamp(35+h2h.get("draws",0)*7+(5-abs(hf-af))*2)
    picks.append(("Draw (X)", "1x2_draw", conf, f"H2H draws: {h2h.get('draws',0)}"))
    return picks

def score_double_chance(home_form, away_form, h2h):
    picks = []
    hf, af = home_form.get("form_score",0), away_form.get("form_score",0)
    picks.append(("Double Chance 1X", "double_chance_1x", _clamp(50+(hf-af)*3), "Covers draw"))
    picks.append(("Double Chance X2", "double_chance_x2", _clamp(50+(af-hf)*3), "Covers draw"))
    picks.append(("Double Chance 12", "double_chance_12", _clamp(55+abs(hf-af)*2), "No draw expected"))
    return picks

def score_over_under(home_form, away_form, h2h):
    picks = []
    combined = (home_form.get("avg_total_goals",2.5)+away_form.get("avg_total_goals",2.5)+h2h.get("avg_h2h_goals",2.5))/3
    picks.append(("Over 1.5 Goals", "over_1.5", _clamp(50+(combined-1.5)*15), f"Avg goals: {combined:.1f}"))
    picks.append(("Over 2.5 Goals", "over_2.5", _clamp(40+(combined-2.5)*18), f"Avg goals: {combined:.1f}"))
    picks.append(("Under 2.5 Goals", "under_2.5", _clamp(40+(2.5-combined)*18), f"Avg goals: {combined:.1f}"))
    return picks

def score_btts(home_form, away_form, h2h):
    picks = []
    hgs, ags = home_form.get("avg_goals_scored",1.2), away_form.get("avg_goals_scored",1.2)
    conf = _clamp(50+(hgs-1)*10+(ags-1)*10)
    picks.append(("BTTS – Yes", "btts_yes", conf, f"Scoring rates H:{hgs:.1f} A:{ags:.1f}"))
    picks.append(("BTTS – No", "btts_no", _clamp(100-conf), "Low scoring expected"))
    return picks

def score_handicap(home_form, away_form, h2h):
    picks = []
    diff = home_form.get("form_score",0) - away_form.get("form_score",0)
    if diff >= 3:
        picks.append(("Home -0.5 Handicap", "ah_home_-0.5", _clamp(58+diff*3), "Home dominant"))
    elif diff <= -3:
        picks.append(("Away -0.5 Handicap", "ah_away_-0.5", _clamp(58+abs(diff)*3), "Away dominant"))
    else:
        picks.append(("Draw No Bet Home", "dnb_home", _clamp(52+h2h.get("draws",0)*4), "Even matchup"))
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
        raw += score_1x2(hf, af, h2h)
        raw += score_double_chance(hf, af, h2h)
        raw += score_over_under(hf, af, h2h)
        raw += score_btts(hf, af, h2h)
        raw += score_handicap(hf, af, h2h)

        game_odds = odds_map.get(match, {})
        for label, mkey, conf, reason in raw:
            from config import MIN_CONFIDENCE
            if conf < MIN_CONFIDENCE: continue
            odds = game_odds.get(mkey)
            if odds is None:
                # No real bookmaker odds for this match/market — skip rather
                # than invent a number from the confidence score. A picks
                # bot showing fake odds is worse than showing fewer picks.
                continue
            if not (MIN_PICK_ODDS <= odds <= MAX_PICK_ODDS): continue
            candidates.append(Pick(match, home, away, league, label, mkey, odds, conf, reason, _emoji(mkey)))
    return candidates

def select_picks(candidates: list[Pick]) -> list[Pick]:
    from config import TARGET_TOTAL_ODDS, NUM_PICKS
    seen, unique = set(), []
    for p in sorted(candidates, key=lambda x: -x.confidence):
        if p.match not in seen:
            seen.add(p.match); unique.append(p)
    target_per = TARGET_TOTAL_ODDS ** (1/max(NUM_PICKS,1))
    selected = sorted(unique, key=lambda p: abs(p.odds-target_per)-p.confidence*0.05)[:NUM_PICKS]
    log.info(f"[FOOTBALL] Selected {len(selected)} picks, odds: {math.prod(p.odds for p in selected):,.0f}")
    return selected

def _clamp(v,lo=0,hi=100): return max(lo,min(hi,v))
def _confidence_to_odds(conf): return round(1/max(0.1,min(0.92,conf/100)),2)
def _emoji(key):
    m = {"1x2_home":"🏠","1x2_away":"✈️","1x2_draw":"🤝","over_1.5":"🔥","over_2.5":"⚽",
         "under_2.5":"🧱","btts_yes":"🎯","btts_no":"🚫","dnb_home":"🔒"}
    return m.get(key, "⚽")
def _empty_form():
    return {"form":"DDDDD","wins":1,"draws":2,"losses":2,"form_score":5,
            "avg_goals_scored":1.2,"avg_goals_conceded":1.2,"avg_total_goals":2.4}
def _empty_h2h():
    return {"home_wins":1,"away_wins":1,"draws":1,"avg_h2h_goals":2.5,"matches":3}
