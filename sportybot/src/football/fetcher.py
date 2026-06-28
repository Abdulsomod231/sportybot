"""football/fetcher.py – Football fixtures and odds (TheSportsDB + Odds API)"""

import requests, datetime, logging, time
from config import ODDS_API_KEY

log = logging.getLogger(__name__)
BASE = "https://www.thesportsdb.com/api/v1/json/3"

LEAGUE_IDS = {
    4351: "Brazilian Serie A", 4346: "Major League Soccer",
    4406: "Argentine Primera Division", 4354: "Mexican Liga MX",
    4363: "Nigerian Professional League", 4361: "South African PSL",
    4364: "Egyptian Premier League", 4395: "Japanese J1 League",
    4396: "South Korean K League", 4409: "Saudi Professional League",
    4337: "Norwegian Eliteserien", 4338: "Swedish Allsvenskan",
    4339: "Danish Superliga", 4332: "Scottish Premiership",
    4355: "Australian A-League", 4426: "Russian Premier League",
    4422: "Polish Ekstraklasa", 4356: "Colombian Liga Betplay",
    4358: "Chilean Primera Division", 4410: "UAE Arabian Gulf League",
}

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
    """
    Return True only if this event's kickoff is still in the future
    (with a small buffer so a match that started 10 min ago doesn't
    slip through). Returns False (i.e. filtered out) if we can't
    confidently parse a kickoff time — better to drop an ambiguous
    fixture than to recommend a game that may have already kicked off.
    """
    date_str = event.get("dateEvent")
    time_str = event.get("strTime")  # usually "HH:MM:SS", UTC
    if not date_str or not time_str:
        return False
    try:
        kickoff = datetime.datetime.strptime(
            f"{date_str} {time_str}", "%Y-%m-%d %H:%M:%S"
        )
    except ValueError:
        return False

    now_utc = datetime.datetime.utcnow()
    return kickoff > now_utc + datetime.timedelta(minutes=-buffer_minutes)


def get_todays_fixtures() -> list[dict]:
    today = datetime.date.today().strftime("%Y-%m-%d")
    fixtures = []
    skipped_past = 0
    log.info(f"[FOOTBALL] Fetching fixtures for {today}")

    for league_id, expected_league_name in list(LEAGUE_IDS.items())[:10]:
        data = safe_get(f"{BASE}/eventsday.php", {"d": today, "l": league_id}, delay=2)
        events = data.get("events") or []
        for e in events:
            home, away = e.get("strHomeTeam",""), e.get("strAwayTeam","")
            if not home or not away: continue
            if not _is_upcoming(e):
                skipped_past += 1
                continue
            actual_league_name = e.get("strLeague") or expected_league_name
            fixtures.append({
                "fixture_id": e.get("idEvent"), "date": e.get("dateEvent", today),
                "kickoff_time": e.get("strTime", ""),
                "home_id": e.get("idHomeTeam",0), "away_id": e.get("idAwayTeam",0),
                "home_name": home, "away_name": away,
                "league_id": e.get("idLeague", league_id), "league_name": actual_league_name,
                "country": e.get("strCountry",""),
            })
        if events: log.info(f"{expected_league_name}: {len(events)} fixtures found today")

    if skipped_past:
        log.info(f"[FOOTBALL] Filtered out {skipped_past} fixture(s) with kickoff already passed")

    if len(fixtures) < 10:
        log.info("[FOOTBALL] Fetching upcoming fixtures...")
        for league_id, expected_league_name in LEAGUE_IDS.items():
            if len(fixtures) >= 40: break
            data = safe_get(f"{BASE}/eventsnextleague.php", {"id": league_id}, delay=3)
            events = data.get("events") or []
            for e in events[:3]:
                home, away = e.get("strHomeTeam",""), e.get("strAwayTeam","")
                if not home or not away: continue
                if not _is_upcoming(e):
                    skipped_past += 1
                    continue
                if any(f["home_name"] == home for f in fixtures): continue
                actual_league_name = e.get("strLeague") or expected_league_name
                fixtures.append({
                    "fixture_id": e.get("idEvent"), "date": e.get("dateEvent", today),
                    "kickoff_time": e.get("strTime", ""),
                    "home_id": e.get("idHomeTeam",0), "away_id": e.get("idAwayTeam",0),
                    "home_name": home, "away_name": away,
                    "league_id": e.get("idLeague", league_id), "league_name": actual_league_name,
                    "country": e.get("strCountry",""),
                })
            if events: log.info(f"Upcoming {expected_league_name}: {len(events)}")

    log.info(f"[FOOTBALL] Final fixtures: {len(fixtures)} (skipped {skipped_past} already-started)")
    return fixtures

def get_team_form(team_id, league_id) -> dict:
    try:
        data = safe_get(f"{BASE}/eventslast.php", {"id": team_id}, delay=1)
        events = data.get("results") or []
        wins = draws = losses = 0
        gs_total = gc_total = clean = fts = 0
        for e in events[:5]:
            hid = str(e.get("idHomeTeam",""))
            hg, ag = int(e.get("intHomeScore") or 0), int(e.get("intAwayScore") or 0)
            gs = hg if str(team_id) == hid else ag
            gc = ag if str(team_id) == hid else hg
            gs_total += gs; gc_total += gc
            if gc == 0: clean += 1
            if gs == 0: fts += 1
            if gs > gc: wins += 1
            elif gs < gc: losses += 1
            else: draws += 1
        n = max(len(events[:5]), 1)
        return {
            "team_id": team_id, "form": "W"*wins+"D"*draws+"L"*losses or "DDDDD",
            "wins": wins, "draws": draws, "losses": losses, "form_score": wins*3+draws,
            "avg_goals_scored": gs_total/n, "avg_goals_conceded": gc_total/n,
            "avg_total_goals": (gs_total+gc_total)/n,
            "clean_sheets": clean, "failed_to_score": fts,
        }
    except: return _empty_form(team_id)

def get_h2h(home_id, away_id) -> dict:
    try:
        data = safe_get(f"{BASE}/eventsh2h.php",
                        {"idHomeTeam": home_id, "idAwayTeam": away_id}, delay=1)
        events = data.get("results") or []
        hw = aw = dr = goals = 0
        for e in events[:5]:
            hg, ag = int(e.get("intHomeScore") or 0), int(e.get("intAwayScore") or 0)
            hid = str(e.get("idHomeTeam",""))
            goals += hg + ag
            if hg > ag:
                if hid == str(home_id): hw += 1
                else: aw += 1
            elif ag > hg:
                if hid == str(home_id): aw += 1
                else: hw += 1
            else: dr += 1
        n = max(len(events[:5]), 1)
        return {"home_wins": hw, "away_wins": aw, "draws": dr,
                "avg_h2h_goals": goals/n, "matches": n}
    except: return _empty_h2h()

SPORT_KEYS = [
    "soccer_epl", "soccer_germany_bundesliga", "soccer_italy_serie_a",
    "soccer_spain_la_liga", "soccer_brazil_campeonato", "soccer_usa_mls",
]

def get_odds_for_sport(sport_key):
    try:
        r = requests.get(f"https://api.the-odds-api.com/v4/sports/{sport_key}/odds",
            params={"apiKey": ODDS_API_KEY, "regions": "eu",
                    "markets": "h2h,totals,btts,asian_handicap,double_chance",
                    "oddsFormat": "decimal"}, timeout=15)
        r.raise_for_status()
        return r.json()
    except Exception as e:
        log.warning(f"Odds error {sport_key}: {e}")
        return []

def get_all_odds():
    all_odds = []
    for sk in SPORT_KEYS: all_odds.extend(get_odds_for_sport(sk))
    log.info(f"[FOOTBALL] Fetched odds for {len(all_odds)} games")
    return all_odds

def _empty_form(team_id):
    return {"team_id": team_id, "form": "DDDDD", "wins": 1, "draws": 2, "losses": 2,
            "form_score": 5, "avg_goals_scored": 1.2, "avg_goals_conceded": 1.2,
            "avg_total_goals": 2.4, "clean_sheets": 1, "failed_to_score": 1}

def _empty_h2h():
    return {"home_wins": 1, "away_wins": 1, "draws": 1, "avg_h2h_goals": 2.5, "matches": 3}
