"""
bot.py – SportyBot with Football + Basketball, odds tiers, inline buttons
"""

import sys, os, math, logging, asyncio, datetime
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from telegram import Bot, Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import Application, CommandHandler, CallbackQueryHandler, ContextTypes
from apscheduler.schedulers.asyncio import AsyncIOScheduler

from config import TELEGRAM_BOT_TOKEN, TELEGRAM_CHANNEL_ID, SEND_HOUR, SEND_MINUTE
from src.tracker import save_picks, get_win_rate
from src.optimizer import parse_pasted_slip, match_against_candidates, build_optimization_report

# Tracks which chat_ids are currently in "waiting for pasted slip" mode
AWAITING_SLIP_PASTE: set[int] = set()

# Import both sport modules
import src.football.fetcher as fb_fetcher
import src.football.predictor as fb_predictor
import src.football.formatter as fb_formatter

import src.basketball.fetcher as bb_fetcher
import src.basketball.predictor as bb_predictor
import src.basketball.formatter as bb_formatter

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    handlers=[logging.StreamHandler(), logging.FileHandler("logs/sportybot.log")]
)
log = logging.getLogger(__name__)

TIERS = {
    "tier_2":   {"label": "🟢 2 Odds",     "target": 2,     "picks": 2},
    "tier_5":   {"label": "🟡 5 Odds",     "target": 5,     "picks": 3},
    "tier_10":  {"label": "🟠 10 Odds",    "target": 10,    "picks": 4},
    "tier_50":  {"label": "🔴 50 Odds",    "target": 50,    "picks": 6},
    "tier_100": {"label": "💥 100 Odds",   "target": 100,   "picks": 8},
    "tier_500": {"label": "🚀 500 Odds",   "target": 500,   "picks": 10},
    "tier_1k":  {"label": "💎 1,000 Odds", "target": 1000,  "picks": 13},
    "tier_5k":  {"label": "🔥 5,000 Odds", "target": 5000,  "picks": 18},
    "tier_10k": {"label": "⚡ 10,000 Odds","target": 10000, "picks": 22},
    "tier_75k": {"label": "🏆 75,000 Odds","target": 75000, "picks": 35},
}

SPORTS = {
    "football":   {"label": "⚽ Football",   "fetcher": fb_fetcher, "predictor": fb_predictor},
    "basketball": {"label": "🏀 Basketball", "fetcher": bb_fetcher, "predictor": bb_predictor},
}


# ──────────────────────────────────────────────
#  PIPELINE
# ──────────────────────────────────────────────

async def fetch_all_data(sport_key):
    sport     = SPORTS[sport_key]
    fetcher   = sport["fetcher"]
    predictor = sport["predictor"]

    fixtures = fetcher.get_todays_fixtures()
    if not fixtures:
        return []

    stats_map = {}
    for fix in fixtures:
        hid, aid, lid = fix["home_id"], fix["away_id"], fix["league_id"]
        if hid and hid not in stats_map:
            stats_map[hid] = fetcher.get_team_form(hid, lid)
        if aid and aid not in stats_map:
            stats_map[aid] = fetcher.get_team_form(aid, lid)
        h2h_key = f"h2h_{hid}_{aid}"
        if h2h_key not in stats_map:
            stats_map[h2h_key] = fetcher.get_h2h(hid, aid)

    raw_odds = fetcher.get_all_odds()
    odds_map = _build_odds_map(raw_odds)
    return predictor.generate_candidates(fixtures, stats_map, odds_map)


def pick_for_tier(candidates, tier_key, predictor_module):
    tier    = TIERS[tier_key]
    target  = tier["target"]
    n_picks = tier["picks"]
    if not candidates: return []

    target_per = target ** (1 / n_picks)
    def score(p): return abs(p.odds - target_per) - p.confidence * 0.05

    sorted_cands = sorted(candidates, key=score)
    seen, picks = set(), []
    for p in sorted_cands:
        if p.match not in seen:
            seen.add(p.match); picks.append(p)
        if len(picks) >= n_picks: break
    return picks


def _build_odds_map(raw_odds):
    odds_map = {}
    for game in raw_odds:
        home, away = game.get("home_team",""), game.get("away_team","")
        key, mdict = f"{home} vs {away}", {}
        for bm in game.get("bookmakers", []):
            for market in bm.get("markets", []):
                mkey = market.get("key","")
                for outcome in market.get("outcomes", []):
                    name  = outcome.get("name","").lower()
                    price = outcome.get("price", 0)
                    if mkey == "h2h":
                        if name == home.lower(): mdict["1x2_home"] = mdict["ml_home"] = price
                        elif name == away.lower(): mdict["1x2_away"] = mdict["ml_away"] = price
                        elif name == "draw": mdict["1x2_draw"] = price
                    elif mkey == "totals":
                        pt = outcome.get("point", 2.5)
                        if name == "over": mdict[f"over_{pt}"] = price
                        if name == "under": mdict[f"under_{pt}"] = price
                    elif mkey == "btts":
                        if "yes" in name: mdict["btts_yes"] = price
                        if "no" in name: mdict["btts_no"] = price
                    elif mkey == "double_chance":
                        if "1x" in name: mdict["double_chance_1x"] = price
                        elif "x2" in name: mdict["double_chance_x2"] = price
                        elif "12" in name: mdict["double_chance_12"] = price
                    elif mkey == "spreads":
                        if name == home.lower(): mdict["spread_home"] = price
                        else: mdict["spread_away"] = price
        if mdict: odds_map[key] = mdict
    return odds_map


# ──────────────────────────────────────────────
#  KEYBOARDS
# ──────────────────────────────────────────────

def main_menu_keyboard():
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("🎯 Get Picks", callback_data="menu_sport")],
        [InlineKeyboardButton("📊 My Stats", callback_data="menu_stats"),
         InlineKeyboardButton("ℹ️ Help", callback_data="menu_help")],
        [InlineKeyboardButton("📢 Daily Channel", callback_data="menu_channel")],
    ])

def sport_keyboard():
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("⚽ Football", callback_data="sport_football"),
         InlineKeyboardButton("🏀 Basketball", callback_data="sport_basketball")],
        [InlineKeyboardButton("🔙 Back", callback_data="menu_back")],
    ])

def odds_tier_keyboard(sport_key):
    rows = []
    items = list(TIERS.items())
    for i in range(0, len(items), 2):
        row = []
        for key, val in items[i:i+2]:
            row.append(InlineKeyboardButton(val["label"], callback_data=f"pick_{sport_key}_{key}"))
        rows.append(row)
    rows.append([InlineKeyboardButton("🔙 Back", callback_data="menu_sport")])
    return InlineKeyboardMarkup(rows)

def back_keyboard():
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("🎯 Get More Picks", callback_data="menu_sport")],
        [InlineKeyboardButton("🏠 Main Menu", callback_data="menu_back")],
    ])


# ──────────────────────────────────────────────
#  COMMANDS
# ──────────────────────────────────────────────

async def cmd_start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "🤖 *Welcome to SportyBot!*\n\n"
        "Football ⚽ and Basketball 🏀 picks generator.\n"
        "Choose your sport and target odds!\n\n"
        "👇 What would you like to do?",
        parse_mode="Markdown", reply_markup=main_menu_keyboard()
    )

async def cmd_picks(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "🎯 *Choose Your Sport:*", parse_mode="Markdown", reply_markup=sport_keyboard()
    )

async def cmd_stats(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(get_win_rate(), parse_mode="Markdown")

async def cmd_optimize(update: Update, context: ContextTypes.DEFAULT_TYPE):
    AWAITING_SLIP_PASTE.add(update.effective_chat.id)
    await update.message.reply_text(
        "🔍 *Betslip Optimizer*\n\n"
        "Paste your picks below, one per line, like this:\n\n"
        "`Man City vs Arsenal - Over 2.5 @ 1.65`\n"
        "`Real Madrid vs Barcelona - BTTS Yes @ 1.80`\n\n"
        "⚠️ _Note: SportyBet has no public API for reading booking_\n"
        "_codes directly, so paste the picks as text — I can't fetch_\n"
        "_a code's contents automatically yet._",
        parse_mode="Markdown"
    )


async def handle_pasted_slip(update: Update, context: ContextTypes.DEFAULT_TYPE):
    chat_id = update.effective_chat.id
    if chat_id not in AWAITING_SLIP_PASTE:
        return  # not in optimize mode, ignore

    AWAITING_SLIP_PASTE.discard(chat_id)
    text = update.message.text or ""

    legs = parse_pasted_slip(text)
    if not legs:
        await update.message.reply_text(
            "⚠️ I couldn't parse any picks from that. Please use the format:\n"
            "`Team A vs Team B - Market @ Odds`",
            parse_mode="Markdown"
        )
        return

    await update.message.reply_text(f"⏳ Checking {len(legs)} leg(s) against today's data...")

    try:
        candidates = await fetch_all_data("football")
        matched = match_against_candidates(legs, candidates)
        report = build_optimization_report(matched)
        await update.message.reply_text(report, parse_mode="Markdown")
    except Exception as e:
        log.exception(f"Optimize error: {e}")
        await update.message.reply_text(f"⚠️ Error analyzing slip: {str(e)[:150]}")



    await update.message.reply_text(
        "🤖 *SportyBot Help*\n\n/start – Main menu\n/picks – Choose sport + odds\n/stats – Win/loss record\n\n"
        "⚠️ _Bet responsibly. 18+ only._", parse_mode="Markdown"
    )


# ──────────────────────────────────────────────
#  BUTTON HANDLER
# ──────────────────────────────────────────────

async def button_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    data = query.data

    if data == "menu_back":
        await query.edit_message_text("🤖 *SportyBot – Main Menu*\n\n👇 What would you like to do?",
            parse_mode="Markdown", reply_markup=main_menu_keyboard())

    elif data == "menu_sport":
        await query.edit_message_text("🎯 *Choose Your Sport:*", parse_mode="Markdown",
            reply_markup=sport_keyboard())

    elif data == "menu_stats":
        await query.edit_message_text(get_win_rate(), parse_mode="Markdown", reply_markup=back_keyboard())

    elif data == "menu_help":
        await query.edit_message_text(
            "🤖 *SportyBot Help*\n\nChoose a sport, then pick your odds tier.\n\n"
            "⚠️ _Bet responsibly. 18+ only._",
            parse_mode="Markdown", reply_markup=back_keyboard())

    elif data == "menu_channel":
        await query.edit_message_text(
            f"📢 *Daily Channel*\n\nJoin: {TELEGRAM_CHANNEL_ID}\n\n"
            f"Auto picks sent daily at {SEND_HOUR:02d}:{SEND_MINUTE:02d} UTC",
            parse_mode="Markdown", reply_markup=back_keyboard())

    elif data.startswith("sport_"):
        sport_key = data.replace("sport_", "")
        sport = SPORTS.get(sport_key)
        await query.edit_message_text(
            f"🎯 *{sport['label']} – Choose Target Odds:*",
            parse_mode="Markdown", reply_markup=odds_tier_keyboard(sport_key))

    elif data.startswith("pick_"):
        _, sport_key, tier_key = data.split("_", 2)
        tier_key = "_".join(data.split("_")[2:])
        sport_key = data.split("_")[1]
        tier = TIERS.get(tier_key)
        sport = SPORTS.get(sport_key)
        if not tier or not sport: return

        await query.edit_message_text(
            f"⏳ Generating *{sport['label']} {tier['label']}* picks...\nPlease wait 🔄",
            parse_mode="Markdown")

        try:
            candidates = await fetch_all_data(sport_key)
            if not candidates:
                await query.edit_message_text(
                    "⚠️ No fixtures available right now.\nTry again later!",
                    reply_markup=back_keyboard())
                return

            picks = pick_for_tier(candidates, tier_key, sport["predictor"])
            if not picks:
                await query.edit_message_text(
                    "⚠️ Not enough quality picks for this tier.\nTry a lower odds tier!",
                    reply_markup=back_keyboard())
                return

            combined = math.prod(p.odds for p in picks)
            today = datetime.date.today().strftime("%d %B %Y").upper()
            emoji = "⚽" if sport_key == "football" else "🏀"

            lines = [
                f"{emoji} *{tier['label']} PICKS*", f"📅 {today}",
                "━━━━━━━━━━━━━━━━━━━━━━━━━",
                f"🎰 Target: *{tier['label']}*", f"📊 Picks: *{len(picks)} Games*",
                f"💰 Combined: *{combined:,.1f} odds*",
                "━━━━━━━━━━━━━━━━━━━━━━━━━\n",
            ]
            for i, p in enumerate(picks, 1):
                lines.append(f"{p.emoji} *{p.match}*\n   🏅 `{p.league}`\n   ✅ *{p.market}*\n"
                             f"   💰 Odds: `{p.odds:.2f}`\n   📈 Confidence: `{p.confidence:.0f}%`\n")
            lines.append("━━━━━━━━━━━━━━━━━━━━━━━━━")
            lines.append(f"🎯 *COMBINED ODDS: {combined:,.1f}*")
            lines.append("⚠️ _Bet responsibly. 18+ only._")

            msg = "\n".join(lines)
            if len(msg) > 4000:
                mid = len(picks) // 2
                await query.edit_message_text("\n".join(lines[:mid+7]), parse_mode="Markdown")
                await query.message.reply_text("\n".join(lines[mid+7:]), parse_mode="Markdown",
                    reply_markup=back_keyboard())
            else:
                await query.edit_message_text(msg, parse_mode="Markdown", reply_markup=back_keyboard())

            save_picks(picks)

        except Exception as e:
            log.exception(f"Pick error: {e}")
            await query.edit_message_text(f"⚠️ Error: {str(e)[:100]}\nTry again!", reply_markup=back_keyboard())


# ──────────────────────────────────────────────
#  DAILY AUTO-SEND (football to channel)
# ──────────────────────────────────────────────

async def daily_channel_send(bot: Bot):
    log.info("=== Daily channel send started ===")
    try:
        candidates = await fetch_all_data("football")
        if not candidates:
            await bot.send_message(chat_id=TELEGRAM_CHANNEL_ID,
                text=fb_formatter.format_error_message("No fixtures found today."),
                parse_mode="Markdown")
            return

        picks = pick_for_tier(candidates, "tier_75k", fb_predictor)
        if not picks:
            picks = pick_for_tier(candidates, "tier_10k", fb_predictor)

        for msg in fb_formatter.format_daily_message(picks):
            await bot.send_message(chat_id=TELEGRAM_CHANNEL_ID, text=msg, parse_mode="Markdown")
            await asyncio.sleep(1)

        save_picks(picks)
        log.info(f"Channel send done. {len(picks)} picks")
    except Exception as e:
        log.exception(f"Daily send error: {e}")


def main():
    os.makedirs("logs", exist_ok=True)
    os.makedirs("data", exist_ok=True)
    log.info("Starting SportyBot (Football + Basketball)...")

    app = Application.builder().token(TELEGRAM_BOT_TOKEN).build()
    app.add_handler(CommandHandler("start", cmd_start))
    app.add_handler(CommandHandler("picks", cmd_picks))
    app.add_handler(CommandHandler("stats", cmd_stats))
    app.add_handler(CommandHandler("help", cmd_help))
    app.add_handler(CommandHandler("optimize", cmd_optimize))
    from telegram.ext import MessageHandler, filters
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_pasted_slip))
    app.add_handler(CallbackQueryHandler(button_handler))

    scheduler = AsyncIOScheduler()
    scheduler.add_job(daily_channel_send, trigger="cron", hour=SEND_HOUR,
                      minute=SEND_MINUTE, args=[app.bot], id="daily_picks")

    async def start_scheduler(app):
        scheduler.start()
        log.info(f"Scheduler started – {SEND_HOUR:02d}:{SEND_MINUTE:02d} UTC")
    app.post_init = start_scheduler

    log.info("Bot running! Send /start to begin.")
    app.run_polling(drop_pending_updates=True)

if __name__ == "__main__":
    main()
