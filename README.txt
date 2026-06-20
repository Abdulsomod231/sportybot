# 🤖 SportyBot – Daily Picks Telegram Bot

## SETUP IN 5 STEPS

### Step 1 – Fill in your keys
Open `config.py` and fill in:
- TELEGRAM_BOT_TOKEN   → from @BotFather on Telegram
- TELEGRAM_CHANNEL_ID  → your channel e.g. @SportyDailyPicks
- API_FOOTBALL_KEY     → from api-football.com (free)
- ODDS_API_KEY         → from the-odds-api.com (free)

### Step 2 – Install Python 3.11+
Download from: https://python.org

### Step 3 – Install dependencies
Open a terminal/command prompt in this folder and run:

  pip install -r requirements.txt
  playwright install chromium

### Step 4 – Run the bot
  python bot.py

### Step 5 – Test it
Send /picks to your bot on Telegram

---

## COMMANDS
/picks  – Generate today's picks now
/stats  – View win/loss record
/help   – Show help

## FILES
config.py          – Your API keys and settings
bot.py             – Main bot entry point
src/fetcher.py     – Fetches fixtures, odds, stats
src/predictor.py   – Scores and selects picks
src/formatter.py   – Formats Telegram messages
src/sportybet_code.py – Generates SportyBet share code
src/tracker.py     – Logs daily results
