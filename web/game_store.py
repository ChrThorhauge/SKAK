"""In-memory games (PvP and vs AI). Only talks to the engine via adapter."""

import random
import secrets
import threading

import adapter
import ai
from storage import now_iso

CODE_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"   # no 0/O/1/I confusion
CODE_LENGTH = 6
AI_NAME = "Computer"

RESULTS = {"white": "1-0", "black": "0-1", None: "1/2-1/2"}


class GameError(Exception):
    def __init__(self, message, http_status=400):
        super().__init__(message)
        self.message = message
        self.http_status = http_status


class GameSession:
    def __init__(self, code, mode, white=None, black=None, ai_color=None):
        self.code = code
        self.mode = mode                      # "pvp" or "ai"
        self.players = {"white": white, "black": black}
        self.ai_color = ai_color
        self.game = adapter.new_game()
        self.created = now_iso()
        self.version = 0                      # bumped on every change; clients poll it
        self.archived = False
        self.lock = threading.Lock()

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

    def result(self):
        if not adapter.is_over(self.game):
            return None
        return RESULTS[adapter.winner(self.game)]

    def to_dict(self, viewer=None):
        state = adapter.to_dict(self.game)
        you = self.color_of(viewer)
        your_turn = (you is not None and self.ready and state["status"] == "ongoing"
                     and state["turn"] == you)
        state.update({
            "code": self.code,
            "mode": self.mode,
            "players": dict(self.players),
            "you": you,
            "ready": self.ready,
            "your_turn": your_turn,
            "legal_moves": adapter.legal_moves(self.game) if your_turn else [],
            "result": self.result(),
            "version": self.version,
        })
        return state


class GameStore:
    def __init__(self, archive=None):
        self.archive = archive            # storage.GameArchive or None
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

    # ------------------------------------------------------------ creation

    def create_pvp(self, creator):
        color = random.choice(("white", "black"))      # server assigns colours
        with self._lock:
            session = GameSession(self._new_code(), "pvp", **{color: creator})
            self._games[session.code] = session
        return session

    def create_ai(self, player, player_color):
        if player_color not in ("white", "black"):
            raise GameError("Pick white or black.")
        ai_color = "black" if player_color == "white" else "white"
        with self._lock:
            session = GameSession(self._new_code(), "ai", ai_color=ai_color,
                                  **{player_color: player, ai_color: AI_NAME})
            self._games[session.code] = session
        with session.lock:
            self._maybe_ai_move(session)                # AI opens if it is white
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

    # ------------------------------------------------------------ moves

    def move(self, code, username, move):
        session = self.require(code)
        with session.lock:
            color = session.color_of(username)
            if color is None:
                raise GameError("You are not playing in this game.", 403)
            if not session.ready:
                raise GameError("Waiting for an opponent to join.", 409)
            if adapter.is_over(session.game):
                raise GameError("The game is over.", 409)
            if adapter.turn(session.game) != color:
                raise GameError("It is not your turn.", 409)
            try:
                adapter.make_move(session.game, move)
            except adapter.IllegalMoveError:
                raise GameError(f"Illegal move: {move}", 400)
            session.version += 1
            self._maybe_ai_move(session)
            self._maybe_archive(session)
        return session

    def _maybe_ai_move(self, session):
        if (session.mode == "ai" and not adapter.is_over(session.game)
                and adapter.turn(session.game) == session.ai_color):
            choice = ai.choose_move(session.game)
            adapter.make_move(session.game, choice)     # raises if ai.py returns junk
            session.version += 1

    def _maybe_archive(self, session):
        if session.mode != "pvp" or session.archived or not adapter.is_over(session.game):
            return
        session.archived = True
        if self.archive is not None:
            self.archive.append({
                "code": session.code,
                "white": session.players["white"],
                "black": session.players["black"],
                "result": session.result(),
                "termination": adapter.status(session.game),
                "moves": adapter.to_dict(session.game)["moves"],
                "started": session.created,
                "ended": now_iso(),
            })
