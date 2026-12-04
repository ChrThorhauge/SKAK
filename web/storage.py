"""JSON-file storage for users and finished games (no database, ~6 people)."""

import json
import os
import re
import tempfile
import threading
from datetime import datetime, timezone

from werkzeug.security import check_password_hash, generate_password_hash

import ELO

USERNAME_RE = re.compile(r"^[A-Za-z0-9_-]{3,20}$")
MIN_PASSWORD_LENGTH = 4


def now_iso():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def atomic_write_json(path, data):
    """Write to a temp file in the same folder, then os.replace() it over the
    target, so a crash never leaves a half-written file."""
    folder = os.path.dirname(path)
    os.makedirs(folder, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=folder, prefix=".", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, path)
    except BaseException:
        try:
            os.remove(tmp)
        except OSError:
            pass
        raise


def read_json(path, default):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except FileNotFoundError:
        return default


class UserError(ValueError):
    pass


class UserStore:
    """users.json: { "<lowercase name>": {"username", "password_hash", "rating", "created"} }"""

    def __init__(self, path, default_rating=1200):
        self.path = path
        self.default_rating = default_rating
        self._lock = threading.Lock()

    def _load(self):
        return read_json(self.path, {})

    def get(self, username):
        if not username:
            return None
        return self._load().get(username.lower())

    def create(self, username, password):
        username = (username or "").strip()
        if not USERNAME_RE.match(username):
            raise UserError("Username must be 3-20 characters: letters, digits, _ or -.")
        if len(password or "") < MIN_PASSWORD_LENGTH:
            raise UserError(f"Password must be at least {MIN_PASSWORD_LENGTH} characters.")
        with self._lock:
            users = self._load()
            if username.lower() in users:
                raise UserError("That username is taken.")
            user = {
                "username": username,
                "password_hash": generate_password_hash(password),
                "rating": self.default_rating,
                "created": now_iso(),
            }
            users[username.lower()] = user
            atomic_write_json(self.path, users)
            return user

    def verify(self, username, password):
        """Returns the user dict if the password is right, else None."""
        user = self.get((username or "").strip())
        if user and user.get("password_hash") and check_password_hash(user["password_hash"], password or ""):
            return user
        return None

    def ensure_passwordless(self, username):
        """Used for the dev admin: an account that exists (so it has a rating)
        but has no password, so it can't be logged into with the normal form."""
        with self._lock:
            users = self._load()
            if username.lower() not in users:
                users[username.lower()] = {
                    "username": username,
                    "password_hash": None,
                    "rating": self.default_rating,
                    "created": now_iso(),
                }
                atomic_write_json(self.path, users)
            return users[username.lower()]

    def record_game(self, white, black, white_score):
        """Updates both players' ratings after a finished game, using ELO.update_elo.
        white_score: 1 = White won, 0.5 = draw, 0 = Black won.
        Returns {"white": [before, after], "black": [before, after]},
        or None if either player has no account."""
        with self._lock:                  # read, change and write in one go
            users = self._load()
            w, b = users.get((white or "").lower()), users.get((black or "").lower())
            if w is None or b is None or w is b:
                return None
            before = (w["rating"], b["rating"])
            w["rating"], b["rating"] = ELO.update_elo(before[0], before[1], white_score)
            atomic_write_json(self.path, users)
            return {"white": [before[0], w["rating"]], "black": [before[1], b["rating"]]}


class GameArchive:
    """games.json: list of finished PvP games, with the rating change each one caused."""

    def __init__(self, path):
        self.path = path
        self._lock = threading.Lock()

    def append(self, record):
        with self._lock:
            games = read_json(self.path, [])
            games.append(record)
            atomic_write_json(self.path, games)

    def all(self):
        return read_json(self.path, [])
