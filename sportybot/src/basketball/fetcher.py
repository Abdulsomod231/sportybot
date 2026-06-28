"""basketball/fetcher.py – Basketball fixtures and odds"""

import requests, datetime, logging, time
from config import ODDS_API_KEY

log = logging.getLogger(__name__)
BASE = "https://www.thesportsdb.com/api/v1/json/3"

LEAGUES = {
    4387: "NBA", 4389: "NCAA Basketball", 4388: "EuroLeague",
    4390: "Spanish ACB", 4391: "German Bundesliga Basketball",
    4392: "French Pro A", 4393: "Turkish BSL", 4394: "Greek Basket League",
    4395: "Australian NBL", 4396: "Italian Lega Basket",
    4397: "Philippine PBA", 4398: "Brazilian NBB",
    4399: "Adriatic ABA League", 4400: "Israeli Premier League",
    4401: "FIBA Champions League", 4402: "FIBA World Cup",
    4403: "NBA G League", 4404: "WNBA", 4405: "CBA China",
    4406: "KBL South Korea",
}

ODDS_SPORT_KEYS = [
    "basketball_nba", "basketball_ncaab", "basketball_euroleague",
    "basketball_nbl", "basketball_wnba",
]

def safe_get(url, params, delay=2):
    for attempt in range(3):
        try:
            time.sleep(delay)
            r = requests.get(url, params=params, timeout=15)
            if r.status_code == 429:
                log.warning("Rate limited — waiting 10s...")
                time.sleep(10); continue
            r.raise_for_status()
            return r.json()
        except Exception as e:
            log.warning(f"Request error (attempt {attempt+1}): {e}")
            time.sleep(5)
    return {}

def _is_upcoming(event: dict, buffer_minutes: int = 10) -> bool:
    """Only keep events whose tip-off hasn't already passed."""
    date_str = event.get("dateEvent")
    time_str = event.get("strTime")
    if not date_str or not time_str:
        return False
    try:
        tipoff = datetime.datetime.strptime(
            f"{date_str} {time_str}", "%Y-%m-%d %H:%M:%S"
        )
    except ValueError:
        return False
    now_utc = datetime.datetime.utcnow()
    return tipoff > now_utc + datetime.timedelta(minutes=-buffer_minutes)


def get_todays_fixtures() -> list[dict]:
    today = datetime.date.today().strftime("%Y-%m-%d")
    fixtures = []
    skipped_past = 0
    log.info(f"[BASKETBALL] Fetching fixtures for {today}")

    for league_id, league_name in list(LEAGUES.items())[:12]:
        data = safe_get(f"{BASE}/eventsday.php", {"d": today, "l": league_id}, delay=2)
        events = data.get("events") or []
        for e in events:
            if "Basketball" not in e.get("strSport",""): continue
            home, away = e.get("strHomeTeam",""), e.get("strAwayTeam","")
            if not home or not away: continue
            if not _is_upcoming(e):
                skipped_past += 1
                continue
            fixtures.append({
                "fixture_id": e.get("idEvent"), "date": e.get("dateEvent", today),
                "kickoff_time": e.get("strTime", ""),
                "home_id": e.get("idHomeTeam",0), "away_id": e.get("idAwayTeam",0),
                "home_name": home, "away_name": away,
                "league_id": league_id, "league_name": league_name,
                "country": e.get("strCountry",""),
            })
        if events: log.info(f"{league_name}: {len(events)} games found today")

    if skipped_past:
        log.info(f"[BASKETBALL] Filtered out {skipped_past} game(s) with tip-off already passed")

    if len(fixtures) < 10:
        log.info("[BASKETBALL] Fetching upcoming games...")
        for league_id, league_name in LEAGUES.items():
            if len(fixtures) >= 40: break
            data = safe_get(f"{BASE}/eventsnextleague.php", {"id": league_id}, delay=3)
            events = data.get("events") or []
            for e in events[:3]:
                if "Basketball" not in e.get("strSport",""): continue
                home, away = e.get("strHomeTeam",""), e.get("strAwayTeam","")
                if not home or not away: continue
                if not _is_upcoming(e):
                    skipped_past += 1
                    continue
                if any(f["home_name"] == home for f in fixtures): continue
                fixtures.append({
                    "fixture_id": e.get("idEvent"), "date": e.get("dateEvent", today),
                    "kickoff_time": e.get("strTime", ""),
                    "home_id": e.get("idHomeTeam",0), "away_id": e.get("idAwayTeam",0),
                    "home_name": home, "away_name": away,
                    "league_id": league_id, "league_name": league_name,
                    "country": e.get("strCountry",""),
                })
            if events: log.info(f"Upcoming {league_name}: {len(events)}")

    log.info(f"[BASKETBALL] Final fixtures: {len(fixtures)} (skipped {skipped_past} already-started)")
    return fixtures

def get_team_form(team_id, league_id) -> dict:
    try:
        data = safe_get(f"{BASE}/eventslast.php", {"id": team_id}, delay=1)
        events = data.get("results") or []
        wins = losses = draws = 0
        pts_scored = pts_conceded = 0
        for e in events[:5]:
            hid = str(e.get("idHomeTeam",""))
            hg, ag = int(e.get("intHomeScore") or 0), int(e.get("intAwayScore") or 0)
            gs = hg if str(team_id) == hid else ag
            gc = ag if str(team_id) == hid else hg
            pts_scored += gs; pts_conceded += gc
            if gs > gc: wins += 1
            elif gs < gc: losses += 1
            else: draws += 1
        n = max(len(events[:5]), 1)
        return {
            "team_id": team_id, "form": "W"*wins+"L"*losses or "LLLLL",
            "wins": wins, "losses": losses, "draws": draws, "form_score": wins*3,
            "avg_goals_scored": pts_scored/n, "avg_goals_conceded": pts_conceded/n,
            "avg_total_goals": (pts_scored+pts_conceded)/n,
            "clean_sheets": 0, "failed_to_score": 0,
        }
    except: return _empty_form(team_id)

def get_h2h(home_id, away_id) -> dict:
    try:
        data = safe_get(f"{BASE}/eventsh2h.php",
                        {"idHomeTeam": home_id, "idAwayTeam": away_id}, delay=1)
        events = data.get("results") or []
        hw = aw = dr = pts = 0
        for e in events[:5]:
            hg, ag = int(e.get("intHomeScore") or 0), int(e.get("intAwayScore") or 0)
            hid = str(e.get("idHomeTeam",""))
            pts += hg + ag
            if hg > ag:
                if hid == str(home_id): hw += 1
                else: aw += 1
            elif ag > hg:
                if hid == str(home_id): aw += 1
                else: hw += 1
            else: dr += 1
        n = max(len(events[:5]), 1)
        return {"home_wins": hw, "away_wins": aw, "draws": dr,
                "avg_h2h_goals": pts/n, "matches": n}
    except: return _empty_h2h()

def get_odds_for_sport(sport_key):
    try:
        r = requests.get(f"https://api.the-odds-api.com/v4/sports/{sport_key}/odds",
            params={"apiKey": ODDS_API_KEY, "regions": "us,eu",
                    "markets": "h2h,spreads,totals", "oddsFormat": "decimal"}, timeout=15)
        r.raise_for_status()
        return r.json()
    except Exception as e:
        log.warning(f"Odds error {sport_key}: {e}")
        return []

def get_all_odds():
    all_odds = []
    for sk in ODDS_SPORT_KEYS: all_odds.extend(get_odds_for_sport(sk))
    log.info(f"[BASKETBALL] Fetched odds for {len(all_odds)} games")
    return all_odds

def _empty_form(team_id):
    return {"team_id": team_id, "form": "WWLLL", "wins": 2, "losses": 3, "draws": 0,
            "form_score": 6, "avg_goals_scored": 108.0, "avg_goals_conceded": 105.0,
            "avg_total_goals": 213.0, "clean_sheets": 0, "failed_to_score": 0}

def _empty_h2h():
    return {"home_wins": 2, "away_wins": 2, "draws": 0, "avg_h2h_goals": 210.0, "matches": 4}
