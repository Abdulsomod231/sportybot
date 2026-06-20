"""
fetcher.py  –  TheSportsDB using correct league IDs and endpoints
               Free key = 3, no limits
"""

import requests
import datetime
import logging
from config import ODDS_API_KEY

log = logging.getLogger(__name__)
BASE = "https://www.thesportsdb.com/api/v1/json/3"

# League IDs from TheSportsDB (numeric IDs)
LEAGUE_IDS = {
    # WORLD CUP & INTERNATIONAL
    4429: "FIFA World Cup 2026",
    4544: "UEFA Nations League",

    # AMERICAS (active now)
    4351: "Brazilian Serie A",
    4346: "Major League Soccer",
    4406: "Argentine Primera Division",
    4354: "Mexican Liga MX",
    4356: "Colombian Liga Betplay",
    4358: "Chilean Primera Division",
    4399: "Ecuadorian Serie A",
    4359: "Peruvian Liga 1",
    4450: "Venezuelan Primera",
    4397: "Paraguayan Primera",

    # AFRICA (active now)
    4363: "Nigerian Professional League",
    4361: "South African PSL",
    4364: "Egyptian Premier League",
    4365: "Ghanaian Premier League",
    4366: "Moroccan Botola Pro",
    4480: "CAF Champions League",

    # ASIA (active now)
    4395: "Japanese J1 League",
    4396: "South Korean K League",
    4409: "Saudi Professional League",
    4410: "UAE Arabian Gulf League",
    4350: "Indian Super League",
    4493: "Chinese Super League",

    # EUROPE (some active now)
    4332: "Scottish Premiership",
    4337: "Norwegian Eliteserien",
    4338: "Swedish Allsvenskan",
    4339: "Danish Superliga",
    4422: "Polish Ekstraklasa",
    4426: "Russian Premier League",
    4342: "Ukrainian Premier League",
    4344: "Finnish Veikkausliiga",
    4398: "Icelandic Úrvalsdeild",

    # OCEANIA
    4355: "Australian A-League",
}


def get_todays_fixtures() -> list[dict]:
    today    = datetime.date.today().strftime("%Y-%m-%d")
    fixtures = []

    log.info(f"Fetching fixtures for {today} from TheSportsDB (by league ID)")

    for league_id, league_name in LEAGUE_IDS.items():
        try:
            # Use league ID based endpoint
            url    = f"{BASE}/eventsday.php"
            params = {"d": today, "l": league_id}
            r = requests.get(url, params=params, timeout=10)
            r.raise_for_status()
            events = r.json().get("events") or []

            for e in events:
                home = e.get("strHomeTeam", "")
                away = e.get("strAwayTeam", "")
                if not home or not away:
                    continue
                fixtures.append({
                    "fixture_id":  e.get("idEvent"),
                    "date":        e.get("dateEvent", today),
                    "home_id":     e.get("idHomeTeam", 0),
                    "away_id":     e.get("idAwayTeam", 0),
                    "home_name":   home,
                    "away_name":   away,
                    "league_id":   league_id,
                    "league_name": league_name,
                    "country":     e.get("strCountry", ""),
                })

            if events:
                log.info(f"{league_name}: {len(events)} fixtures")

        except Exception as e:
            log.warning(f"Error {league_name}: {e}")

    # Also try sport-wide endpoint
    try:
        url    = f"{BASE}/eventsday.php"
        params = {"d": today, "s": "Soccer"}
        r = requests.get(url, params=params, timeout=15)
        r.raise_for_status()
        events = r.json().get("events") or []
        seen   = {f["fixture_id"] for f in fixtures}

        for e in events:
            if e.get("idEvent") in seen:
                continue
            home = e.get("strHomeTeam", "")
            away = e.get("strAwayTeam", "")
            if not home or not away:
                continue
            fixtures.append({
                "fixture_id":  e.get("idEvent"),
                "date":        e.get("dateEvent", today),
                "home_id":     e.get("idHomeTeam", 0),
                "away_id":     e.get("idAwayTeam", 0),
                "home_name":   home,
                "away_name":   away,
                "league_id":   e.get("idLeague", 0),
                "league_name": e.get("strLeague", "Unknown"),
                "country":     e.get("strCountry", ""),
            })

        if events:
            log.info(f"Sport-wide Soccer search: {len(events)} events")

    except Exception as e:
        log.warning(f"Sport-wide search error: {e}")

    log.info(f"Total fixtures today: {len(fixtures)}")

    # If still nothing, try upcoming events per league
    if not fixtures:
        log.info("No fixtures today — fetching upcoming events per league...")
        for league_id, league_name in LEAGUE_IDS.items():
            try:
                url    = f"{BASE}/eventsnextleague.php"
                params = {"id": league_id}
                r = requests.get(url, params=params, timeout=10)
                r.raise_for_status()
                events = r.json().get("events") or []

                for e in events[:3]:  # take next 3 per league
                    home = e.get("strHomeTeam", "")
                    away = e.get("strAwayTeam", "")
                    if not home or not away:
                        continue
                    fixtures.append({
                        "fixture_id":  e.get("idEvent"),
                        "date":        e.get("dateEvent", today),
                        "home_id":     e.get("idHomeTeam", 0),
                        "away_id":     e.get("idAwayTeam", 0),
                        "home_name":   home,
                        "away_name":   away,
                        "league_id":   league_id,
                        "league_name": league_name,
                        "country":     e.get("strCountry", ""),
                    })

                if events:
                    log.info(f"Upcoming {league_name}: {len(events)} events")

            except Exception as e:
                log.warning(f"Upcoming error {league_name}: {e}")

            if len(fixtures) >= 35:
                break

        log.info(f"Upcoming fixtures found: {len(fixtures)}")

    return fixtures


def get_team_form(team_id, league_id) -> dict:
    try:
        r = requests.get(
            f"{BASE}/eventslast.php",
            params={"id": team_id}, timeout=10
        )
        events = r.json().get("results") or []
        wins = draws = losses = 0
        gs_total = gc_total = clean = fts = 0

        for e in events[:5]:
            hid = str(e.get("idHomeTeam", ""))
            hg  = int(e.get("intHomeScore") or 0)
            ag  = int(e.get("intAwayScore") or 0)
            gs  = hg if str(team_id) == hid else ag
            gc  = ag if str(team_id) == hid else hg
            gs_total += gs
            gc_total += gc
            if gc == 0: clean += 1
            if gs == 0: fts   += 1
            if gs > gc:   wins   += 1
            elif gs < gc: losses += 1
            else:         draws  += 1

        n = max(len(events[:5]), 1)
        return {
            "team_id":            team_id,
            "form":               "W"*wins+"D"*draws+"L"*losses or "DDDDD",
            "wins":               wins, "draws": draws, "losses": losses,
            "form_score":         wins*3+draws,
            "avg_goals_scored":   gs_total/n,
            "avg_goals_conceded": gc_total/n,
            "avg_total_goals":    (gs_total+gc_total)/n,
            "clean_sheets":       clean,
            "failed_to_score":    fts,
        }
    except:
        return _empty_form(team_id)


def get_h2h(home_id, away_id) -> dict:
    try:
        r = requests.get(
            f"{BASE}/eventsh2h.php",
            params={"idHomeTeam": home_id, "idAwayTeam": away_id},
            timeout=10
        )
        events = r.json().get("results") or []
        hw = aw = dr = goals = 0
        for e in events[:5]:
            hg  = int(e.get("intHomeScore") or 0)
            ag  = int(e.get("intAwayScore") or 0)
            hid = str(e.get("idHomeTeam", ""))
            goals += hg + ag
            if hg > ag:
                if hid == str(home_id): hw += 1
                else:                   aw += 1
            elif ag > hg:
                if hid == str(home_id): aw += 1
                else:                   hw += 1
            else: dr += 1
        n = max(len(events[:5]), 1)
        return {"home_wins": hw, "away_wins": aw, "draws": dr,
                "avg_h2h_goals": goals/n, "matches": n}
    except:
        return _empty_h2h()


SPORT_KEYS = [
    "soccer_epl", "soccer_france_ligue_one",
    "soccer_germany_bundesliga", "soccer_italy_serie_a",
    "soccer_spain_la_liga", "soccer_brazil_campeonato",
    "soccer_usa_mls", "soccer_uefa_champs_league",
]

def get_odds_for_sport(sport_key):
    try:
        r = requests.get(
            f"https://api.the-odds-api.com/v4/sports/{sport_key}/odds",
            params={
                "apiKey": ODDS_API_KEY, "regions": "eu",
                "markets": "h2h,totals,btts,asian_handicap,double_chance",
                "oddsFormat": "decimal",
            }, timeout=15
        )
        r.raise_for_status()
        return r.json()
    except Exception as e:
        log.warning(f"Odds error {sport_key}: {e}")
        return []

def get_all_odds():
    all_odds = []
    for sk in SPORT_KEYS:
        all_odds.extend(get_odds_for_sport(sk))
    log.info(f"Fetched odds for {len(all_odds)} games")
    return all_odds

def _empty_form(team_id):
    return {"team_id": team_id, "form": "DDDDD",
            "wins": 1, "draws": 2, "losses": 2, "form_score": 5,
            "avg_goals_scored": 1.2, "avg_goals_conceded": 1.2,
            "avg_total_goals": 2.4, "clean_sheets": 1, "failed_to_score": 1}

def _empty_h2h():
    return {"home_wins": 1, "away_wins": 1, "draws": 1,
            "avg_h2h_goals": 2.5, "matches": 3}