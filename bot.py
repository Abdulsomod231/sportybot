"""
bot.py  –  Interactive SportyBot with odds tiers and inline buttons
"""

import sys, os, math, logging, asyncio, datetime
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from telegram import Bot, Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import (
    Application, CommandHandler, CallbackQueryHandler,
    ContextTypes
)
from apscheduler.schedulers.asyncio import AsyncIOScheduler

from config import (
    TELEGRAM_BOT_TOKEN, TELEGRAM_CHANNEL_ID,
    SEND_HOUR, SEND_MINUTE
)
from src.fetcher   import get_todays_fixtures, get_team_form, get_h2h, get_all_odds
from src.predictor import generate_candidates, select_picks
from src.formatter import format_daily_message, format_error_message, format_stats_summary
from src.sportybet_code import format_betslip_for_manual_entry
from src.tracker   import save_picks, get_win_rate

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    handlers=[
        logging.StreamHandler(),
        logging.FileHandler("logs/sportybot.log"),
    ]
)
log = logging.getLogger(__name__)


# ──────────────────────────────────────────────
#  ODDS TIERS
# ──────────────────────────────────────────────

TIERS = {
    "tier_2":     {"label": "🟢 2 Odds",      "target": 2,       "picks": 2},
    "tier_5":     {"label": "🟡 5 Odds",       "target": 5,       "picks": 3},
    "tier_10":    {"label": "🟠 10 Odds",      "target": 10,      "picks": 4},
    "tier_50":    {"label": "🔴 50 Odds",      "target": 50,      "picks": 6},
    "tier_100":   {"label": "💥 100 Odds",     "target": 100,     "picks": 8},
    "tier_500":   {"label": "🚀 500 Odds",     "target": 500,     "picks": 10},
    "tier_1k":    {"label": "💎 1,000 Odds",   "target": 1000,    "picks": 13},
    "tier_5k":    {"label": "🔥 5,000 Odds",   "target": 5000,    "picks": 18},
    "tier_10k":   {"label": "⚡ 10,000 Odds",  "target": 10000,   "picks": 22},
    "tier_75k":   {"label": "🏆 75,000 Odds",  "target": 75000,   "picks": 35},
}


# ──────────────────────────────────────────────
#  PIPELINE
# ──────────────────────────────────────────────

async def fetch_all_data():
    """Fetch fixtures, stats and odds. Returns (candidates, odds_map)."""
    fixtures = get_todays_fixtures()
    if not fixtures:
        return [], {}

    stats_map = {}
    for fix in fixtures:
        hid = fix["home_id"]
        aid = fix["away_id"]
        lid = fix["league_id"]
        if hid and hid not in stats_map:
            stats_map[hid] = get_team_form(hid, lid)
        if aid and aid not in stats_map:
            stats_map[aid] = get_team_form(aid, lid)
        h2h_key = f"h2h_{hid}_{aid}"
        if h2h_key not in stats_map:
            stats_map[h2h_key] = get_h2h(hid, aid)

    raw_odds = get_all_odds()
    odds_map = _build_odds_map(raw_odds)
    candidates = generate_candidates(fixtures, stats_map, odds_map)
    return candidates, odds_map


def pick_for_tier(candidates, tier_key):
    """Select picks targeting a specific odds tier."""
    tier    = TIERS[tier_key]
    target  = tier["target"]
    n_picks = tier["picks"]

    if not candidates:
        return []

    # Sort by confidence
    sorted_cands = sorted(candidates, key=lambda x: -x.confidence)

    # Target per-pick odds to reach combined target
    target_per = target ** (1 / n_picks)

    def score(p):
        return abs(p.odds - target_per) - p.confidence * 0.05

    sorted_for_target = sorted(sorted_cands, key=score)

    # Deduplicate by match
    seen = set()
    picks = []
    for p in sorted_for_target:
        if p.match not in seen:
            seen.add(p.match)
            picks.append(p)
        if len(picks) >= n_picks:
            break

    return picks


# ──────────────────────────────────────────────
#  KEYBOARD BUILDERS
# ──────────────────────────────────────────────

def main_menu_keyboard():
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("🎯 Get Picks",    callback_data="menu_picks")],
        [InlineKeyboardButton("📊 My Stats",     callback_data="menu_stats"),
         InlineKeyboardButton("ℹ️ Help",          callback_data="menu_help")],
        [InlineKeyboardButton("📢 Daily Channel", callback_data="menu_channel")],
    ])


def odds_tier_keyboard():
    rows = []
    items = list(TIERS.items())
    for i in range(0, len(items), 2):
        row = []
        for key, val in items[i:i+2]:
            row.append(InlineKeyboardButton(val["label"], callback_data=f"pick_{key}"))
        rows.append(row)
    rows.append([InlineKeyboardButton("🔙 Back", callback_data="menu_back")])
    return InlineKeyboardMarkup(rows)


def back_keyboard():
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("🎯 Get More Picks", callback_data="menu_picks")],
        [InlineKeyboardButton("🏠 Main Menu",      callback_data="menu_back")],
    ])


# ──────────────────────────────────────────────
#  COMMANDS
# ──────────────────────────────────────────────

async def cmd_start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "🤖 *Welcome to SportyBot!*\n\n"
        "Your daily football picks generator.\n"
        "Choose your target odds and get picks instantly!\n\n"
        "👇 What would you like to do?",
        parse_mode="Markdown",
        reply_markup=main_menu_keyboard()
    )


async def cmd_picks(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "🎯 *Choose Your Target Odds:*\n\n"
        "Select how big you want to go today 👇",
        parse_mode="Markdown",
        reply_markup=odds_tier_keyboard()
    )


async def cmd_stats(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        get_win_rate(), parse_mode="Markdown"
    )


async def cmd_help(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "🤖 *SportyBot Help*\n\n"
        "/start  – Main menu\n"
        "/picks  – Choose odds tier and get picks\n"
        "/stats  – View win/loss record\n\n"
        "*Odds Tiers:*\n"
        "🟢 2 Odds – 2 safe picks\n"
        "🟡 5 Odds – 3 picks\n"
        "🟠 10 Odds – 4 picks\n"
        "🔴 50 Odds – 6 picks\n"
        "💥 100 Odds – 8 picks\n"
        "🚀 500 Odds – 10 picks\n"
        "💎 1,000 Odds – 13 picks\n"
        "🔥 5,000 Odds – 18 picks\n"
        "⚡ 10,000 Odds – 22 picks\n"
        "🏆 75,000 Odds – 35 picks\n\n"
        "⚠️ _Higher odds = more risk. Bet responsibly!_",
        parse_mode="Markdown"
    )


# ──────────────────────────────────────────────
#  BUTTON CALLBACKS
# ──────────────────────────────────────────────

async def button_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    data  = query.data

    if data == "menu_back":
        await query.edit_message_text(
            "🤖 *SportyBot – Main Menu*\n\n"
            "👇 What would you like to do?",
            parse_mode="Markdown",
            reply_markup=main_menu_keyboard()
        )

    elif data == "menu_picks":
        await query.edit_message_text(
            "🎯 *Choose Your Target Odds:*\n\n"
            "Select how big you want to go today 👇",
            parse_mode="Markdown",
            reply_markup=odds_tier_keyboard()
        )

    elif data == "menu_stats":
        await query.edit_message_text(
            get_win_rate(),
            parse_mode="Markdown",
            reply_markup=back_keyboard()
        )

    elif data == "menu_help":
        await query.edit_message_text(
            "🤖 *SportyBot Help*\n\n"
            "/picks  – Choose odds tier\n"
            "/stats  – Win/loss record\n\n"
            "Pick your odds tier and the bot generates\n"
            "the right number of games to hit that target!\n\n"
            "⚠️ _Bet responsibly. 18+ only._",
            parse_mode="Markdown",
            reply_markup=back_keyboard()
        )

    elif data == "menu_channel":
        await query.edit_message_text(
            f"📢 *Daily Channel*\n\n"
            f"Join our channel for automatic daily picks:\n"
            f"👉 {TELEGRAM_CHANNEL_ID}\n\n"
            f"Picks are sent every day at "
            f"{SEND_HOUR:02d}:{SEND_MINUTE:02d} UTC",
            parse_mode="Markdown",
            reply_markup=back_keyboard()
        )

    elif data.startswith("pick_"):
        tier_key = data.replace("pick_", "")
        tier     = TIERS.get(tier_key)
        if not tier:
            return

        await query.edit_message_text(
            f"⏳ Generating *{tier['label']}* picks...\n"
            f"Please wait a moment 🔄",
            parse_mode="Markdown"
        )

        try:
            candidates, _ = await fetch_all_data()

            if not candidates:
                await query.edit_message_text(
                    "⚠️ No fixtures available right now.\n"
                    "Try again later or tomorrow!",
                    reply_markup=back_keyboard()
                )
                return

            picks = pick_for_tier(candidates, tier_key)

            if not picks:
                await query.edit_message_text(
                    "⚠️ Not enough quality picks for this tier.\n"
                    "Try a lower odds tier!",
                    reply_markup=back_keyboard()
                )
                return

            combined = math.prod(p.odds for p in picks)
            today    = datetime.date.today().strftime("%d %B %Y").upper()

            # Build message
            lines = [
                f"🏆 *{tier['label']} PICKS*",
                f"📅 {today}",
                f"━━━━━━━━━━━━━━━━━━━━━━━━━",
                f"🎰 Target: *{tier['label']}*",
                f"📊 Picks: *{len(picks)} Games*",
                f"💰 Combined: *{combined:,.1f} odds*",
                f"━━━━━━━━━━━━━━━━━━━━━━━━━\n",
            ]

            for i, p in enumerate(picks, 1):
                lines.append(
                    f"{p.emoji} *{p.match}*\n"
                    f"   🏅 `{p.league}`\n"
                    f"   ✅ *{p.market}*\n"
                    f"   💰 Odds: `{p.odds:.2f}`\n"
                    f"   📈 Confidence: `{p.confidence:.0f}%`\n"
                )

            lines.append("━━━━━━━━━━━━━━━━━━━━━━━━━")
            lines.append(f"🎯 *COMBINED ODDS: {combined:,.1f}*")
            lines.append("⚠️ _Bet responsibly. 18+ only._")

            msg = "\n".join(lines)

            # Telegram max 4096 chars — split if needed
            if len(msg) > 4000:
                mid = len(picks) // 2
                await query.edit_message_text(
                    "\n".join(lines[:mid+7]),
                    parse_mode="Markdown"
                )
                await query.message.reply_text(
                    "\n".join(lines[mid+7:]),
                    parse_mode="Markdown",
                    reply_markup=back_keyboard()
                )
            else:
                await query.edit_message_text(
                    msg,
                    parse_mode="Markdown",
                    reply_markup=back_keyboard()
                )

            save_picks(picks)

        except Exception as e:
            log.exception(f"Pick error: {e}")
            await query.edit_message_text(
                f"⚠️ Error generating picks: {str(e)[:100]}\n"
                "Please try again!",
                reply_markup=back_keyboard()
            )


# ──────────────────────────────────────────────
#  DAILY AUTO-SEND TO CHANNEL
# ──────────────────────────────────────────────

async def daily_channel_send(bot: Bot):
    """Auto-send 75k picks to channel daily."""
    log.info("=== Daily channel send started ===")
    try:
        candidates, _ = await fetch_all_data()
        if not candidates:
            await bot.send_message(
                chat_id=TELEGRAM_CHANNEL_ID,
                text=format_error_message("No fixtures found for today."),
                parse_mode="Markdown"
            )
            return

        picks = pick_for_tier(candidates, "tier_75k")
        if not picks:
            picks = pick_for_tier(candidates, "tier_10k")

        messages = format_daily_message(picks)
        for msg in messages:
            await bot.send_message(
                chat_id=TELEGRAM_CHANNEL_ID,
                text=msg,
                parse_mode="Markdown"
            )
            await asyncio.sleep(1)

        save_picks(picks)
        combined = math.prod(p.odds for p in picks)
        log.info(f"Channel send done. {len(picks)} picks, {combined:,.0f} odds")

    except Exception as e:
        log.exception(f"Daily send error: {e}")


# ──────────────────────────────────────────────
#  ODDS MAP BUILDER
# ──────────────────────────────────────────────

def _build_odds_map(raw_odds):
    odds_map = {}
    for game in raw_odds:
        home  = game.get("home_team", "")
        away  = game.get("away_team", "")
        key   = f"{home} vs {away}"
        mdict = {}
        for bookmaker in game.get("bookmakers", []):
            for market in bookmaker.get("markets", []):
                mkey = market.get("key", "")
                for outcome in market.get("outcomes", []):
                    name  = outcome.get("name", "").lower()
                    price = outcome.get("price", 0)
                    if mkey == "h2h":
                        if name == home.lower():   mdict["1x2_home"] = price
                        elif name == away.lower():  mdict["1x2_away"] = price
                        elif name == "draw":        mdict["1x2_draw"] = price
                    elif mkey == "totals":
                        pt = outcome.get("point", 2.5)
                        if name == "over":  mdict[f"over_{pt}"]  = price
                        if name == "under": mdict[f"under_{pt}"] = price
                    elif mkey == "btts":
                        if "yes" in name: mdict["btts_yes"] = price
                        if "no"  in name: mdict["btts_no"]  = price
                    elif mkey == "double_chance":
                        if "1x" in name:   mdict["double_chance_1x"] = price
                        elif "x2" in name: mdict["double_chance_x2"] = price
                        elif "12" in name: mdict["double_chance_12"] = price
                    elif mkey == "asian_handicap":
                        pt = outcome.get("point", 0)
                        if name == home.lower(): mdict[f"ah_home_{pt}"] = price
                        else:                    mdict[f"ah_away_{pt}"] = price
        if mdict:
            odds_map[key] = mdict
    return odds_map


# ──────────────────────────────────────────────
#  MAIN
# ──────────────────────────────────────────────

def main():
    os.makedirs("logs", exist_ok=True)
    os.makedirs("data", exist_ok=True)

    log.info("Starting SportyBot...")

    app = Application.builder().token(TELEGRAM_BOT_TOKEN).build()

    app.add_handler(CommandHandler("start",  cmd_start))
    app.add_handler(CommandHandler("picks",  cmd_picks))
    app.add_handler(CommandHandler("stats",  cmd_stats))
    app.add_handler(CommandHandler("help",   cmd_help))
    app.add_handler(CallbackQueryHandler(button_handler))

    scheduler = AsyncIOScheduler()
    scheduler.add_job(
        daily_channel_send,
        trigger="cron",
        hour=SEND_HOUR,
        minute=SEND_MINUTE,
        args=[app.bot],
        id="daily_picks",
    )

    async def start_scheduler(app):
        scheduler.start()
        log.info(f"Scheduler started – daily send at {SEND_HOUR:02d}:{SEND_MINUTE:02d} UTC")

    app.post_init = start_scheduler

    log.info("Bot running! Send /start to begin.")
    app.run_polling(drop_pending_updates=True)


if __name__ == "__main__":
    main()