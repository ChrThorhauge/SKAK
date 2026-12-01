"""
The ONLY bridge between the web app and the chess engine in ../Engine.py.

No other file in web/ may import Engine. Everything the web app needs goes
through the small interface below, so the engine can change freely as long as
this file is kept in sync.

    new_game()            -> Game
    legal_moves(game)     -> list[str]   coordinate notation: "e2e4", "e7e8q"
    make_move(game, move) -> None        raises IllegalMoveError
    to_dict(game)         -> dict        board / turn / status / ... (see below)

Things the engine does not provide that are implemented here as helpers:
  * coordinate move strings with a promotion letter ("e7e8q")
    - the engine generates ONE Move per promotion square; we expose four
      strings (q/r/b/n) and set Move.promotion_choice before playing it
  * a single "status" value derived from the engine's flags
  * FEN export (the engine has no FEN; the halfmove clock is recomputed from
    the move log because the engine doesn't track it)
"""

import os
import sys

_ENGINE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _ENGINE_DIR not in sys.path:
    sys.path.insert(0, _ENGINE_DIR)

import Engine  # noqa: E402  (the user's engine; never modified from here)


PROMOTION_PIECES = "qrbn"

STATUS_ONGOING = "ongoing"
STATUS_CHECKMATE = "checkmate"
STATUS_STALEMATE = "stalemate"
STATUS_REPETITION = "repetition"   # threefold repetition (engine's draw_by_repetition)


class IllegalMoveError(ValueError):
    """Raised by make_move() for a move that isn't in legal_moves()."""


class Game:
    """Opaque handle around Engine.Game_state. Treat it as a black box outside
    this file; use the functions below."""

    def __init__(self):
        self.state = Engine.Game_state()
        self.moves = []              # coordinate strings played so far
        self._legal = {}             # move string -> Engine.Move
        self._refresh()

    def _refresh(self):
        # get_valid_moves() is also what updates checkmate/stalemate/repetition flags.
        valid = self.state.get_valid_moves()
        legal = {}
        if not self.state.draw_by_repetition:      # engine/main.py treat repetition as game over
            for m in valid:
                base = m.get_chess_notation()
                if m.is_pawn_promotion:
                    for p in PROMOTION_PIECES:
                        legal[base + p] = m
                else:
                    legal[base] = m
        self._legal = legal


# ---------------------------------------------------------------- interface

def new_game():
    return Game()


def legal_moves(game):
    return list(game._legal.keys())


def make_move(game, move):
    if not isinstance(move, str):
        raise IllegalMoveError("move must be a string")
    move = move.strip().lower()
    engine_move = game._legal.get(move)
    if engine_move is None:
        raise IllegalMoveError(f"illegal move: {move!r}")
    if engine_move.is_pawn_promotion:
        engine_move.promotion_choice = move[4].upper()
    game.state.make_move(engine_move)   # play the engine's own Move so its flags are kept
    game.moves.append(move)
    game._refresh()


def turn(game):
    return "white" if game.state.white_to_move else "black"


def status(game):
    s = game.state
    if s.checkmate:
        return STATUS_CHECKMATE
    if s.stalemate:
        return STATUS_STALEMATE
    if s.draw_by_repetition:
        return STATUS_REPETITION
    return STATUS_ONGOING


def winner(game):
    """'white' / 'black' after checkmate, else None (draw or still playing)."""
    if game.state.checkmate:
        return "black" if game.state.white_to_move else "white"
    return None


def is_over(game):
    return status(game) != STATUS_ONGOING


def to_dict(game):
    s = game.state
    return {
        "board": _board_rows(game),
        "turn": turn(game),
        "status": status(game),
        "winner": winner(game),
        "in_check": s.in_check(),
        "moves": list(game.moves),
        "last_move": game.moves[-1] if game.moves else None,
        "fen": to_fen(game),
    }


# ---------------------------------------------------------------- helpers

def _board_rows(game):
    """8x8, rank 8 first, uppercase = white, lowercase = black, '.' = empty."""
    rows = []
    for row in game.state.board:
        out = []
        for sq in row:
            if sq == "--":
                out.append(".")
            else:
                letter = sq[1].lower()
                out.append(letter.upper() if sq[0] == "w" else letter)
        rows.append(out)
    return rows


def to_fen(game):
    s = game.state
    ranks = []
    for row in _board_rows(game):
        out, empty = "", 0
        for sq in row:
            if sq == ".":
                empty += 1
            else:
                if empty:
                    out += str(empty)
                    empty = 0
                out += sq
        if empty:
            out += str(empty)
        ranks.append(out)

    cr = s.current_castle_rights
    castling = "".join(f for f, ok in (("K", cr.wks), ("Q", cr.wqs), ("k", cr.bks), ("q", cr.bqs)) if ok) or "-"

    ep = "-"
    if s.en_passant_possible:
        r, c = s.en_passant_possible
        ep = "abcdefgh"[c] + str(8 - r)

    halfmove = 0
    for m in reversed(s.move_log):
        if m.piece_moved[1] == "p" or m.piece_captured != "--":
            break
        halfmove += 1
    fullmove = len(s.move_log) // 2 + 1

    return f"{'/'.join(ranks)} {turn(game)[0]} {castling} {ep} {halfmove} {fullmove}"
