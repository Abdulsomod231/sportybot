# ============================================================
#  SPORTYBOT CONFIGURATION
#  Fill in your keys before running
# ============================================================

# --- Telegram ---
TELEGRAM_BOT_TOKEN = "8850107487:AAGrX6DJ123m03FjM8XJNG579MtpVd0qq88"
TELEGRAM_CHANNEL_ID = "@dailygrandaudit"        # e.g. @SportyPicks or -100xxxxxxxxx

# --- Sports Data APIs ---
API_FOOTBALL_KEY = "9c34d2bcb30287f7bd96b217fcb06583"
ODDS_API_KEY     = "1849993fe5b813abddd963f4bcc0986b"

# --- Pick Settings ---
TARGET_TOTAL_ODDS = 75_000
MIN_PICK_ODDS     = 1.25
MAX_PICK_ODDS     = 4.50
NUM_PICKS         = 35
MIN_CONFIDENCE    = 55

# --- Scheduler ---
SEND_HOUR   = 9
SEND_MINUTE = 0

# --- Markets to include ---
ENABLED_MARKETS = [
    "1x2",
    "double_chance",
    "btts",
    "over_under",
    "asian_handicap",
    "dnb",
    "corners",
    "cards",
    "ht_result",
]

# ============================================================
#  LEAGUES  (API-Football IDs)
#  Total: 100+ leagues across all continents + tournaments
# ============================================================
LEAGUE_IDS = [

    # ── UEFA COMPETITIONS ──
    2,    # UEFA Champions League
    3,    # UEFA Europa League
    848,  # UEFA Conference League

    # ── ENGLAND ──
    39,   # Premier League
    40,   # Championship
    41,   # League One
    42,   # League Two
    45,   # FA Cup

    # ── SPAIN ──
    140,  # La Liga
    141,  # La Liga 2

    # ── GERMANY ──
    78,   # Bundesliga
    79,   # 2. Bundesliga

    # ── ITALY ──
    135,  # Serie A
    136,  # Serie B

    # ── FRANCE ──
    61,   # Ligue 1
    62,   # Ligue 2

    # ── PORTUGAL ──
    94,   # Primeira Liga

    # ── NETHERLANDS ──
    88,   # Eredivisie

    # ── BELGIUM ──
    144,  # Pro League

    # ── TURKEY ──
    203,  # Super Lig

    # ── SCOTLAND ──
    179,  # Premiership

    # ── RUSSIA ──
    235,  # Premier League

    # ── GREECE ──
    197,  # Super League

    # ── DENMARK ──
    119,  # Superliga

    # ── SWEDEN ──
    113,  # Allsvenskan

    # ── NORWAY ──
    103,  # Eliteserien

    # ── POLAND ──
    106,  # Ekstraklasa

    # ── AUSTRIA ──
    218,  # Bundesliga

    # ── SWITZERLAND ──
    207,  # Super League

    # ── AMERICAS ──
    253,  # USA MLS
    71,   # Brazil Serie A
    72,   # Brazil Serie B
    128,  # Argentina Primera
    262,  # Mexico Liga MX
    239,  # Colombia Primera A
    244,  # Chile Primera Division
    281,  # Peru Primera Division

    # ── AFRICA ──
    233,  # Nigeria NPFL
    201,  # South Africa PSL
    200,  # Egypt Premier League
    199,  # Morocco Botola Pro
    707,  # Ghana Premier League
    12,   # CAF Champions League

    # ── ASIA ──
    169,  # Japan J1 League
    292,  # South Korea K League
    307,  # Saudi Arabia Pro League
    308,  # UAE Arabian Gulf League
    188,  # India Super League
    296,  # Iran Persian Gulf Pro
]

