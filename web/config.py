"""Settings for the web app. Edit this file; nothing else needs to change."""

import os

WEB_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_DIR = os.path.dirname(WEB_DIR)

# --- Dev shortcut -----------------------------------------------------------
# True: the login page shows an "Admin (dev) login" button that logs you in as
# user "admin" without a password. Set to False before friends connect if you
# don't want anyone on the network to be able to do that.
DEV_ADMIN_BYPASS = True
ADMIN_USERNAME = "admin"

# --- Network ----------------------------------------------------------------
HOST = "0.0.0.0"        # listen on all interfaces -> reachable from the Wi-Fi
PORT = 5000
# Address put in the "Copy link" game links when you browse via 127.0.0.1 /
# localhost (those only work on your own PC). None = detect this PC's LAN IP.
# Set it (e.g. "192.168.0.229") if the detected one is wrong, e.g. with a VPN.
SHARE_HOST = None

# --- Files ------------------------------------------------------------------
DATA_DIR = os.path.join(WEB_DIR, "data")          # users.json, games.json, secret_key
# Your piece PNGs (read-only). The web app always uses the first set; there is no
# way to switch in the browser.
PIECE_SETS = {
    "classic": os.path.join(PROJECT_DIR, "images_classic"),
}
# Your sounds/ folder (read-only). Files there replace the built-in sounds, like in
# pygame. Set to None to always use the built-in (generated) sounds.
SOUND_DIR = os.path.join(PROJECT_DIR, "sounds")

# --- Game -------------------------------------------------------------------
DEFAULT_RATING = 1200   # every new user starts here; ELO.py updates it after PvP games
POLL_INTERVAL_MS = 1000

# PvP clocks offered in the menu, "minutes+increment" (increment = seconds added
# after each of your moves). "No clock" is always offered too. The clock starts
# with white's first move.
TIME_CONTROLS = ["3+0", "3+2", "10+0", "10+5"]
DEFAULT_TIME_CONTROL = "10+0"   # preselected in the menu ("none" = no clock)

# Seconds the computer gets per move in Player vs AI (passed to ai.choose_move).
# The AI has no clock: it just answers within about this long.
AI_TIME_LIMIT = 3

# Computer versions in the "Player vs AI" dropdown, in this order: shown name -> module in
# models/ with a choose_move(game, time_limit). To keep an old version playable, copy
# models/Ingebot.py to e.g. models/Ingebot_v1.py and add "v1": "Ingebot_v1" here.
AI_VERSIONS = {"Random": "ai_random", "Ingebot": "Ingebot",  "Ingebot2": "Ingebot2", "BotBot-IngeBot":"Ingebot3"}
DEFAULT_AI_VERSION = "Ingebot"
