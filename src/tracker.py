"""
tracker.py  –  Log daily picks and track results (win/loss/pending)
               Stored in data/results.json
"""

import json
import os
import datetime
import logging
from src.predictor import Pick

log = logging.getLogger(__name__)
DB_PATH = "data/results.json"


def _load_db() -> dict:
    if os.path.exists(DB_PATH):
        with open(DB_PATH) as f:
            return json.load(f)
    return {}


def _save_db(db: dict):
    os.makedirs("data", exist_ok=True)
    with open(DB_PATH, "w") as f:
        json.dump(db, f, indent=2)


def save_picks(picks: list[Pick], date: str = None):
    """Save today's picks to the tracker."""
    date = date or datetime.date.today().isoformat()
    db   = _load_db()
    db[date] = {
        "status": "pending",
        "picks": [
            {
                "match":      p.match,
                "market":     p.market,
                "odds":       p.odds,
                "confidence": p.confidence,
                "result":     "pending"
            }
            for p in picks
        ],
        "combined_odds": round(
            __import__("math").prod(p.odds for p in picks), 2
        )
    }
    _save_db(db)
    log.info(f"Saved {len(picks)} picks for {date}")


def get_win_rate() -> str:
    """Return a formatted win rate summary."""
    db = _load_db()
    won = lost = pending = 0
    for date, day in db.items():
        s = day.get("status", "pending")
        if s == "won":    won += 1
        elif s == "lost": lost += 1
        else:             pending += 1

    total = won + lost
    rate  = (won / total * 100) if total else 0
    return (
        f"📊 *Bot Track Record*\n"
        f"✅ Won:    {won}\n"
        f"❌ Lost:   {lost}\n"
        f"⏳ Pending: {pending}\n"
        f"🎯 Win Rate: {rate:.1f}%"
    )
