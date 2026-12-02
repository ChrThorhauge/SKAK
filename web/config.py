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
# Your piece PNGs (read-only). The first one is the default; P switches, like in pygame.
PIECE_SETS = {
    "classic": os.path.join(PROJECT_DIR, "images_classic"),
    "modern": os.path.join(PROJECT_DIR, "images"),
}
# Your sounds/ folder (read-only). Files there replace the built-in sounds, like in
# pygame. Set to None to always use the built-in (generated) sounds.
SOUND_DIR = os.path.join(PROJECT_DIR, "sounds")

# --- Game -------------------------------------------------------------------
DEFAULT_RATING = 1200   # stored on every user, for Elo later
POLL_INTERVAL_MS = 1000
