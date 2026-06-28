"""football/formatter.py"""
import math, datetime

def format_daily_message(picks, share_code=None):
    today = datetime.date.today().strftime("%A, %d %B %Y").upper()
    total = math.prod(p.odds for p in picks)
    messages = [
        f"🏀 *SPORTYBOT BASKETBALL PICKS*\n📅 {today}\n"
        f"━━━━━━━━━━━━━━━━━━━━━━━━━\n🎰 *COMBINED ODDS: {total:,.0f}*\n"
        f"📊 Total Picks: *{len(picks)} Games*\n━━━━━━━━━━━━━━━━━━━━━━━━━\n"
    ]
    for i in range(0, len(picks), 7):
        chunk = picks[i:i+7]
        slip_num = i // 7 + 1
        chunk_odds = math.prod(p.odds for p in chunk)
        lines = [f"📋 *SLIP {slip_num}*\n━━━━━━━━━━━━━━━━━━━━━━━━━\n"]
        for p in chunk:
            lines.append(f"{p.emoji} *{p.match}*\n   🏅 `{p.league}`\n   ✅ *{p.market}*\n"
                        f"   💰 Odds: `{p.odds:.2f}`\n   📈 Conf: `{p.confidence:.0f}%`\n")
        lines.append(f"\n🔢 *Slip {slip_num} Odds: {chunk_odds:,.2f}*\n")
        messages.append("\n".join(lines))
    messages.append("━━━━━━━━━━━━━━━━━━━━━━━━━\n⚠️ _Bet responsibly. 18+ only._\n🤖 _Powered by SportyBot_")
    return messages

def format_error_message(error):
    today = datetime.date.today().strftime("%A, %d %B %Y").upper()
    return f"⚠️ *SPORTYBOT ALERT*\n📅 {today}\n\nCould not generate picks:\n`{error}`\n\nWe'll retry shortly! 🤖"

def format_stats_summary(picks):
    counts = {}
    for p in picks:
        mt = p.market_type.split("_")[0]
        counts[mt] = counts.get(mt, 0) + 1
    lines = ["📊 *MARKET BREAKDOWN*\n"]
    for market, count in sorted(counts.items(), key=lambda x: -x[1]):
        lines.append(f"• {market.upper():15} {count} picks")
    return "\n".join(lines)
