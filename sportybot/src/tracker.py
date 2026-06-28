"""tracker.py – Log daily picks and results"""
import json, os, datetime, logging, math

log = logging.getLogger(__name__)
DB_PATH = "data/results.json"

def _load_db():
    if os.path.exists(DB_PATH):
        with open(DB_PATH) as f: return json.load(f)
    return {}

def _save_db(db):
    os.makedirs("data", exist_ok=True)
    with open(DB_PATH, "w") as f: json.dump(db, f, indent=2)

def save_picks(picks, date=None):
    date = date or datetime.date.today().isoformat()
    db = _load_db()
    db[date] = {
        "status": "pending",
        "picks": [{"match": p.match, "market": p.market, "odds": p.odds,
                   "confidence": p.confidence, "result": "pending"} for p in picks],
        "combined_odds": round(math.prod(p.odds for p in picks), 2)
    }
    _save_db(db)
    log.info(f"Saved {len(picks)} picks for {date}")

def get_win_rate():
    db = _load_db()
    won = lost = pending = 0
    for day in db.values():
        s = day.get("status", "pending")
        if s == "won": won += 1
        elif s == "lost": lost += 1
        else: pending += 1
    total = won + lost
    rate = (won/total*100) if total else 0
    return f"📊 *Bot Track Record*\n✅ Won: {won}\n❌ Lost: {lost}\n⏳ Pending: {pending}\n🎯 Win Rate: {rate:.1f}%"
