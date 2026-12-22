"""In-memory games (PvP and vs AI). Only talks to the engine via adapter."""

import random
import re
import secrets
import threading
import time
import traceback

import importlib

import adapter
from storage import now_iso

CODE_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"   # no 0/O/1/I confusion
CODE_LENGTH = 6
AI_NAME = "Computer"
STATUS_TIMEOUT = "timeout"
STATUS_RESIGNED = "resigned"

RESULTS = {"white": "1-0", "black": "0-1", None: "1/2-1/2"}
SCORES = {"white": 1, "black": 0, None: 0.5}     # White's score, for Elo

# Every open game page polls about once a second, which is how we know who is
# looking at a game (no extra traffic needed).
WATCHING_SECONDS = 5     # a spectator counts as watching if they polled this recently
LIVE_SECONDS = 60        # a game is listed in the menu while a player polled this recently

# Chat: short messages between the two players, shown as a bubble on the
# player card. Only kept in memory, never saved.
CHAT_MAX_LENGTH = 200
CHAT_MIN_INTERVAL = 1.0  # seconds between two messages from the same player
CHAT_SHOW_SECONDS = 10   # messages are sent to the browsers for this long
CHAT_AFTER_GAME = 30     # seconds after the game ends that you can still say "gg"
CHAT_KEEP = 20           # messages kept per game
TIME_CONTROL_RE = re.compile(r"^(\d{1,3})\+(\d{1,3})$")


def other(color):
    return "black" if color == "white" else "white"


def pick_color(choice):
    """"white" / "black" as asked, a coin flip for "random"."""
    if choice in (None, "", "random"):
        return random.choice(("white", "black"))
    if choice not in ("white", "black"):
        raise GameError("Pick white, black or random.")
    return choice


class GameError(Exception):
    def __init__(self, message, http_status=400):
        super().__init__(message)
        self.message = message
        self.http_status = http_status


class Clock:
    """A PvP chess clock. The server keeps the real time; browsers only show it.

    `left` holds each side's seconds as of their last move. Only the side to
    move has a running clock, counted from `since` (time.monotonic(): a
    stopwatch that ignores changes to the PC's date/time). It starts with
    white's first move, so nobody loses time waiting for the opponent."""

    def __init__(self, time_control):
        m = TIME_CONTROL_RE.match(time_control or "")
        if not m or m.group(1) == "0":
            raise GameError(f"Bad time control: {time_control!r}")
        self.time_control = time_control
        self.increment = int(m.group(2))
        self.left = {"white": int(m.group(1)) * 60.0, "black": int(m.group(1)) * 60.0}
        self.running = None          # colour whose time is ticking, or None
        self.since = None

    def remaining(self, color, now):
        left = self.left[color]
        if self.running == color:
            left -= now - self.since
        return max(0.0, left)

    def flagged(self, now):
        """The colour whose time has run out, or None."""
        if self.running and self.remaining(self.running, now) <= 0:
            return self.running
        return None

    def press(self, color, now):
        """`color` just moved: stop their time (+ increment), start the opponent's."""
        if self.running == color:
            self.left[color] = self.remaining(color, now) + self.increment
        self.running = other(color)
        self.since = now

    def stop(self, now):
        if self.running:
            self.left[self.running] = self.remaining(self.running, now)
            self.running = None

    def to_dict(self, now):
        return {"white": round(self.remaining("white", now) * 1000),     # milliseconds
                "black": round(self.remaining("black", now) * 1000),
                "running": self.running,
                "time_control": self.time_control}


class GameSession:
    def __init__(self, code, mode, white=None, black=None, ai_color=None, time_control=None,
                 ai_version=None, ai_module=None):
        self.code = code
        self.mode = mode                      # "pvp" or "ai"
        self.players = {"white": white, "black": black}
        self.ai_color = ai_color
        self.ai_version = ai_version          # shown name, e.g. "Random" (vs AI only)
        self.ai_module = ai_module            # module it plays with, e.g. "ai_random"
        self.game = adapter.new_game()
        self.clock = Clock(time_control) if time_control else None
        self.flagged = None                   # colour that ran out of time
        self.resigned = None                  # colour that resigned
        self.created = now_iso()
        self.version = 0                      # bumped on every change; clients poll it
        self.archived = False
        self.rating_change = None             # {"white": [before, after], "black": [...]}
        self.rematch_offers = set()           # colours that pressed "Rematch"
        self.rematch_code = None              # the new game, once both agreed
        self.seen = {}                        # lowercase name -> (name, last poll time)
        self.chat = []                        # {"id", "color", "name", "text", "time"}
        self.ended_at = None                  # time the game ended (for the "gg" window)
        self.lock = threading.Lock()          # hold it while reading or changing the game

    def color_of(self, username):
        if username is None:
            return None
        for color in ("white", "black"):
            if self.players[color] is not None and self.players[color].lower() == username.lower():
                return color
        return None

    @property
    def ready(self):
        return self.players["white"] is not None and self.players["black"] is not None

    @property
    def open_seat(self):
        if self.mode != "pvp":
            return None
        for color in ("white", "black"):
            if self.players[color] is None:
                return color
        return None

    def note_viewer(self, username, now):
        if username:
            self.seen[username.lower()] = (username, now)

    def seen_recently(self, username, now, seconds):
        entry = self.seen.get((username or "").lower())
        return entry is not None and now - entry[1] <= seconds

    def spectators(self, now):
        """Names of people (not the players) who have this game open right now."""
        return sorted(name for name, t in list(self.seen.values())
                      if self.color_of(name) is None and now - t <= WATCHING_SECONDS)

    def chat_open(self, color, now):
        """Can `color` send a message now? Only in PvP games with both players
        seated, and until CHAT_AFTER_GAME seconds after the end."""
        if color is None or self.mode != "pvp" or not self.ready:
            return False
        return self.ended_at is None or now - self.ended_at <= CHAT_AFTER_GAME

    def recent_chat(self, now):
        return [{"id": m["id"], "color": m["color"], "name": m["name"], "text": m["text"],
                 "age_ms": round((now - m["time"]) * 1000)}
                for m in self.chat if now - m["time"] <= CHAT_SHOW_SECONDS]

    @property
    def time_control(self):
        return self.clock.time_control if self.clock else None

    # The engine decides mate / stalemate / repetition; running out of time and
    # resigning are the only ways a game ends that the engine doesn't know about.
    def is_over(self):
        return (self.flagged is not None or self.resigned is not None
                or adapter.is_over(self.game))

    def status(self):
        if self.resigned:
            return STATUS_RESIGNED
        return STATUS_TIMEOUT if self.flagged else adapter.status(self.game)

    def winner(self):
        if self.resigned:
            return other(self.resigned)
        if self.flagged:
            w = other(self.flagged)
            return None if adapter.only_king_left(self.game, w) else w   # lone king can't win
        return adapter.winner(self.game)

    def result(self):
        return RESULTS[self.winner()] if self.is_over() else None

    def to_dict(self, viewer=None, now=None):
        state = adapter.to_dict(self.game)
        state["status"] = self.status()
        state["winner"] = self.winner()
        you = self.color_of(viewer)
        your_turn = (you is not None and self.ready and not self.is_over()
                     and state["turn"] == you)
        now = time.monotonic() if now is None else now
        state.update({
            "code": self.code,
            "mode": self.mode,
            "players": dict(self.players),
            "you": you,
            "ready": self.ready,
            "your_turn": your_turn,
            "legal_moves": adapter.legal_moves(self.game) if your_turn else [],
            "result": self.result(),
            "flagged": self.flagged,
            "resigned": self.resigned,
            "viewer": viewer,
            "spectating": you is None,
            "spectators": self.spectators(now),
            "chat": self.recent_chat(now),
            "chat_open": self.chat_open(you, now),
            "clock": self.clock.to_dict(now) if self.clock else None,
            "rating_change": self.rating_change,
            "ai_color": self.ai_color,
            "ai_version": self.ai_version,
            "rematch": {"offered": sorted(self.rematch_offers), "code": self.rematch_code},
            "version": self.version,
        })
        return state


class GameStore:
    def __init__(self, archive=None, ai_time_limit=1.5, now=time.monotonic, ratings=None,
                 ai_versions=None, default_ai_version=None):
        self.archive = archive            # storage.GameArchive or None
        self.ratings = ratings            # storage.UserStore (record_game) or None
        self.ai_versions = dict(ai_versions or {"Random": "ai_random"})     # name -> module
        self.default_ai_version = default_ai_version or next(iter(self.ai_versions))
        self.ai_time_limit = ai_time_limit
        self._now = now                   # swapped for a fake clock in the tests
        self._games = {}
        self._lock = threading.Lock()

    def _new_code(self):
        while True:
            code = "".join(secrets.choice(CODE_ALPHABET) for _ in range(CODE_LENGTH))
            if code not in self._games:
                return code

    def get(self, code):
        return self._games.get((code or "").strip().upper())

    def require(self, code):
        session = self.get(code)
        if session is None:
            raise GameError("No game with that code.", 404)
        return session

    def snapshot(self, code, viewer):
        """The game as a dict for `viewer`. Taken under the game's lock, so it
        never sees a half-made move."""
        session = self.require(code)
        with session.lock:
            now = self._now()
            session.note_viewer(viewer, now)
            self._check_time(session, now)
            return session.to_dict(viewer, now)

    def live_games(self):
        """Games that aren't over and that a player still has open, newest first:
        the menu's "Live games" list (join the open ones, watch the rest)."""
        now = self._now()
        live = [s for s in list(self._games.values())
                if not s.is_over()
                and any(s.seen_recently(p, now, LIVE_SECONDS) for p in s.players.values())]
        return sorted(live, key=lambda s: s.created, reverse=True)

    # ------------------------------------------------------------ creation

    def create_pvp(self, creator, time_control=None, color="random"):
        color = pick_color(color)
        with self._lock:
            session = GameSession(self._new_code(), "pvp", time_control=time_control,
                                  **{color: creator})
            session.note_viewer(creator, self._now())
            self._games[session.code] = session
        return session

    def create_ai(self, player, player_color, version=None):
        player_color = pick_color(player_color)
        version = version or self.default_ai_version
        if version not in self.ai_versions:
            raise GameError("Pick a computer from the list.")
        ai_color = other(player_color)
        with self._lock:
            session = GameSession(self._new_code(), "ai", ai_color=ai_color,
                                  ai_version=version, ai_module=self.ai_versions[version],
                                  **{player_color: player, ai_color: AI_NAME})
            session.note_viewer(player, self._now())
            self._games[session.code] = session
        self._maybe_ai_move(session)                    # AI opens if it is white
        return session

    def join(self, code, username):
        session = self.require(code)
        with session.lock:
            if session.color_of(username):
                return session                          # already in it: fine
            if session.mode != "pvp":
                raise GameError("That is a game against the computer.", 403)
            seat = session.open_seat
            if seat is None:
                raise GameError("That game is already full.", 409)
            session.players[seat] = username
            session.version += 1
        return session

    # ------------------------------------------------------------ rematch

    def rematch(self, code, username):
        """A player asks for a rematch after the game. PvP: once both asked, a new
        game starts with the colours swapped (same clock). vs AI: starts at once,
        you get the other colour. Everyone on the old page is sent to the new game."""
        session = self.require(code)
        with session.lock:
            color = session.color_of(username)
            if color is None:
                raise GameError("Only the players can ask for a rematch.", 403)
            if not session.is_over():
                raise GameError("The game is not over yet.", 409)
            if session.rematch_code is None:
                session.rematch_offers.add(color)
                if session.mode == "ai" or len(session.rematch_offers) == 2:
                    session.rematch_code = self._start_rematch(session).code
                session.version += 1
        return session

    def _start_rematch(self, old):
        if old.mode == "ai":
            player_color = other(old.ai_color)
            return self.create_ai(old.players[player_color], old.ai_color, old.ai_version)
        with self._lock:
            new = GameSession(self._new_code(), "pvp", time_control=old.time_control,
                              white=old.players["black"], black=old.players["white"])
            now = self._now()
            for name in new.players.values():
                new.note_viewer(name, now)
            self._games[new.code] = new
        return new

    # ------------------------------------------------------------ moves

    def move(self, code, username, move):
        session = self.require(code)
        with session.lock:
            now = self._now()
            color = session.color_of(username)
            if color is None:
                raise GameError("You are not playing in this game.", 403)
            if not session.ready:
                raise GameError("Waiting for an opponent to join.", 409)
            self._check_time(session, now)
            if session.flagged:
                raise GameError("Time is up.", 409)
            if session.is_over():
                raise GameError("The game is over.", 409)
            if adapter.turn(session.game) != color:
                raise GameError("It is not your turn.", 409)
            try:
                adapter.make_move(session.game, move)
            except adapter.IllegalMoveError:
                raise GameError(f"Illegal move: {move}", 400)
            if session.clock:
                session.clock.press(color, now)
                if session.is_over():
                    session.clock.stop(now)
            session.version += 1
            self._mark_ended(session, now)
            self._maybe_archive(session)
        self._maybe_ai_move(session)        # after the lock is released, see _maybe_ai_move
        return session

    def resign(self, code, username):
        """A player gives up: the game ends at once and the opponent wins."""
        session = self.require(code)
        with session.lock:
            now = self._now()
            color = session.color_of(username)
            if color is None:
                raise GameError("You are not playing in this game.", 403)
            if not session.ready:
                raise GameError("Waiting for an opponent to join.", 409)
            self._check_time(session, now)
            if session.is_over():
                raise GameError("The game is over.", 409)
            session.resigned = color
            if session.clock:
                session.clock.stop(now)
            session.version += 1          # also makes a thinking computer drop its move
            self._mark_ended(session, now)
            self._maybe_archive(session)
        return session

    # ------------------------------------------------------------ chat

    def send_chat(self, code, username, text):
        session = self.require(code)
        text = " ".join(str(text).split())               # no newlines / runs of spaces
        with session.lock:
            now = self._now()
            color = session.color_of(username)
            if color is None:
                raise GameError("Only the players can chat.", 403)
            self._check_time(session, now)
            if not session.chat_open(color, now):
                raise GameError("Chat is only open while you're playing someone.", 409)
            if not text:
                raise GameError("Type a message first.", 400)
            if len(text) > CHAT_MAX_LENGTH:
                raise GameError(f"Keep it under {CHAT_MAX_LENGTH} characters.", 400)
            last = next((m for m in reversed(session.chat) if m["color"] == color), None)
            if last and now - last["time"] < CHAT_MIN_INTERVAL:
                raise GameError("Slow down a little.", 429)
            msg_id = session.chat[-1]["id"] + 1 if session.chat else 1
            session.chat.append({"id": msg_id, "color": color, "name": session.players[color],
                                 "text": text, "time": now})
            del session.chat[:-CHAT_KEEP]
            session.version += 1                         # polls pick it up like a move
        return session

    def _mark_ended(self, session, now):
        if session.ended_at is None and session.is_over():
            session.ended_at = now

    def _check_time(self, session, now):
        """Ends the game if the side to move has run out of time. Checked
        whenever anyone looks at the game, i.e. every poll (~1 s)."""
        if session.clock is None or session.is_over():
            return
        color = session.clock.flagged(now)
        if color:
            session.clock.stop(now)
            session.flagged = color
            session.version += 1
            self._mark_ended(session, now)
            self._maybe_archive(session)

    def _maybe_ai_move(self, session):
        """Lets the computer reply. Call it WITHOUT holding session.lock: the AI
        thinks on a copy while the lock is free, so polls (spectators) get the
        player's move right away instead of both moves at once after the search."""
        with session.lock:
            if not (session.mode == "ai" and not session.is_over()
                    and adapter.turn(session.game) == session.ai_color):
                return
            game, version = adapter.copy_game(session.game), session.version
        try:
            # The search gets a copy, so it can't break the real game.
            ai = importlib.import_module(session.ai_module)   # models/Ingebot.py, models/ai_random.py, ...
            choice = ai.choose_move(game, self.ai_time_limit)
            with session.lock:
                if session.version != version:              # game changed while it thought
                    return
                adapter.make_move(session.game, choice)     # checked like a player's move
                session.version += 1
                self._mark_ended(session, self._now())
        except Exception as e:                              # bug in the AI: show it, don't crash
            traceback.print_exc()
            raise GameError(f"The computer failed to move ({type(e).__name__}: {e}). "
                            "See the server window.", 500)

    def _maybe_archive(self, session):
        if session.mode != "pvp" or session.archived or not session.is_over():
            return
        session.archived = True
        if self.ratings is not None:
            try:
                session.rating_change = self.ratings.record_game(
                    session.players["white"], session.players["black"], SCORES[session.winner()])
            except Exception:             # a broken rating update must not break the game
                traceback.print_exc()
        if self.archive is not None:
            self.archive.append({
                "code": session.code,
                "white": session.players["white"],
                "black": session.players["black"],
                "result": session.result(),
                "termination": session.status(),
                "time_control": session.time_control,
                "ratings": session.rating_change,
                "moves": adapter.to_dict(session.game)["moves"],
                "started": session.created,
                "ended": now_iso(),
            })
