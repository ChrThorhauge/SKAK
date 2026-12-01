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

# --- Files ------------------------------------------------------------------
DATA_DIR = os.path.join(WEB_DIR, "data")          # users.json, games.json, secret_key
PIECE_IMAGES_DIR = os.path.join(PROJECT_DIR, "images_classic")   # your piece PNGs (read-only)

# --- Game -------------------------------------------------------------------
DEFAULT_RATING = 1200   # stored on every user, for Elo later
POLL_INTERVAL_MS = 1000
