"""
formatter.py  –  Format picks into beautiful Telegram messages
"""

import math
import datetime
from src.predictor import Pick


def format_daily_message(picks: list[Pick], share_code: str = None) -> list[str]:
    """
    Returns a list of Telegram message strings (split to stay under 4096 char limit).
    Each message is markdown-formatted.
    """
    today     = datetime.date.today().strftime("%A, %d %B %Y").upper()
    total     = math.prod(p.odds for p in picks)
    messages  = []

    # ── HEADER ──
    header = (
        f"🏆 *SPORTYBOT DAILY PICKS*\n"
        f"📅 {today}\n"
        f"━━━━━━━━━━━━━━━━━━━━━━━━━\n"
        f"🎰 *COMBINED ODDS: {total:,.0f}*\n"
        f"📊 Total Picks: *{len(picks)} Games*\n"
        f"━━━━━━━━━━━━━━━━━━━━━━━━━\n"
    )
    messages.append(header)

    # ── PICKS (chunked into groups of 7) ──
    chunk_size = 7
    for chunk_idx in range(0, len(picks), chunk_size):
        chunk = picks[chunk_idx: chunk_idx + chunk_size]
        start_num = chunk_idx + 1

        chunk_odds = math.prod(p.odds for p in chunk)
        slip_num   = chunk_idx // chunk_size + 1

        lines = [
            f"📋 *SLIP {slip_num}*  _(picks {start_num}–{start_num+len(chunk)-1})_\n"
            f"━━━━━━━━━━━━━━━━━━━━━━━━━\n"
        ]

        for i, p in enumerate(chunk, start_num):
            lines.append(
                f"{p.emoji} *{p.match}*\n"
                f"   🏅 `{p.league}`\n"
                f"   ✅ *{p.market}*\n"
                f"   💰 Odds: `{p.odds:.2f}`\n"
                f"   📈 Conf: `{p.confidence:.0f}%`\n"
                f"   💡 _{p.reason}_\n"
            )

        lines.append(f"\n🔢 *Slip {slip_num} Odds: {chunk_odds:,.2f}*\n")
        messages.append("\n".join(lines))

    # ── FOOTER ──
    if share_code:
        footer = (
            f"━━━━━━━━━━━━━━━━━━━━━━━━━\n"
            f"🔗 *SPORTYBET SHARE CODE*\n"
            f"```\n{share_code}\n```\n"
            f"📲 Open SportyBet → Betslip → Load Code → Paste above\n"
            f"━━━━━━━━━━━━━━━━━━━━━━━━━\n"
            f"⚠️ _Bet responsibly. 18+ only._\n"
            f"🤖 _Powered by SportyBot_"
        )
    else:
        footer = (
            f"━━━━━━━━━━━━━━━━━━━━━━━━━\n"
            f"📲 *HOW TO USE ON SPORTYBET*\n"
            f"1️⃣ Open the SportyBet app\n"
            f"2️⃣ Search each match above\n"
            f"3️⃣ Select the exact market shown\n"
            f"4️⃣ Add all to betslip\n"
            f"5️⃣ Tap *Share* to get your code\n"
            f"━━━━━━━━━━━━━━━━━━━━━━━━━\n"
            f"⚠️ _Bet responsibly. 18+ only._\n"
            f"🤖 _Powered by SportyBot_"
        )
    messages.append(footer)

    return messages


def format_error_message(error: str) -> str:
    today = datetime.date.today().strftime("%A, %d %B %Y").upper()
    return (
        f"⚠️ *SPORTYBOT ALERT*\n"
        f"📅 {today}\n\n"
        f"Could not generate picks today:\n"
        f"`{error}`\n\n"
        f"We'll retry shortly. Stay tuned! 🤖"
    )


def format_stats_summary(picks: list[Pick]) -> str:
    """Summary breakdown by market type for the message."""
    market_counts: dict = {}
    for p in picks:
        mt = p.market_type.split("_")[0]
        market_counts[mt] = market_counts.get(mt, 0) + 1

    lines = ["📊 *MARKET BREAKDOWN*\n"]
    icons = {
        "1x2": "⚽", "double": "🛡️", "over": "🔥", "under": "🧱",
        "btts": "🎯", "ah": "📐", "dnb": "🔒",
        "corners": "🚩", "cards": "🟨",
    }
    for market, count in sorted(market_counts.items(), key=lambda x: -x[1]):
        icon = icons.get(market, "•")
        lines.append(f"{icon} {market.upper():15} {count} picks")

    return "\n".join(lines)
