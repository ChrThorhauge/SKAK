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
  * standard notation (Nf3, exd5, O-O, e8=Q, +, #): same rules as _san() in
    vibecode_ui.py, ported here because that file needs pygame
  * captured pieces per side, from the engine's move_log

For the computer opponents (models/Ingebot.py, models/ai_random.py):

    copy_game(game)       -> Game        independent copy for a search to play on
    engine_state(game)    -> Engine.Game_state   (only ever pass a copy to a search)
    move_to_str(move)     -> str         Engine.Move -> "e2e4" / "e7e8q"
"""

import copy
import os
import sys

_ENGINE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_MODELS_DIR = os.path.join(_ENGINE_DIR, "models")   # the AIs: Ingebot.py, ai_random.py, ...
for _path in (_ENGINE_DIR, _MODELS_DIR):
    if _path not in sys.path:
        sys.path.insert(0, _path)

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
        self.history = []            # one dict per move, see make_move()
        self.start_board = _board_rows(self)   # position before move 1 (for browsing history)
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
    san = _san(engine_move, list(game._legal.values()))
    game.state.make_move(engine_move)   # play the engine's own Move so its flags are kept
    game.moves.append(move)
    game._refresh()

    check = game.state.in_check()
    if game.state.checkmate:
        san += "#"
    elif check:
        san += "+"
    game.history.append({
        "uci": move,
        "san": san,
        "capture": engine_move.piece_captured != "--",
        "castle": bool(engine_move.is_castle_move),
        "check": check,
        "status": status(game),          # status right after this move
        "board": _board_rows(game),      # position right after this move (for browsing history)
        "check_square": _check_square(game),
    })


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


def only_king_left(game, color):
    """True if `color` has nothing but its king, so it can't checkmate (used
    when the other side runs out of time: that is a draw, not a win)."""
    prefix = color[0]
    return all(p == prefix + "K" for row in game.state.board for p in row if p[0] == prefix)


# ---------------------------------------------------------------- for the AI

def copy_game(game):
    """A fully independent copy (board, move log, castle rights, ...). The AI
    searches on this, so nothing it does can touch the real game, and the
    game page can keep reading the real one while the computer thinks."""
    return copy.deepcopy(game)


def engine_state(game):
    """The engine's own Game_state inside a Game, for a search that wants to
    call make_move / undo_move / get_valid_moves directly (fast). Only hand
    it a copy_game() copy."""
    return game.state


def move_to_str(engine_move):
    """Engine Move -> the string make_move() takes: "e2e4", or "e7e8q" for a
    promotion (letter from move.promotion_choice, "Q" unless you change it)."""
    s = engine_move.get_chess_notation()
    if engine_move.is_pawn_promotion:
        s += engine_move.promotion_choice.lower()
    return s


def to_dict(game):
    s = game.state
    in_check = s.in_check()
    check_square = _check_square(game)
    return {
        "board": _board_rows(game),
        "turn": turn(game),
        "status": status(game),
        "winner": winner(game),
        "in_check": in_check,
        "check_square": check_square,         # king's square when in check, e.g. "e1"
        "moves": list(game.moves),
        "san": [h["san"] for h in game.history],
        "history": [dict(h) for h in game.history],
        "start_board": [list(row) for row in game.start_board],
        "last_move": game.moves[-1] if game.moves else None,
        "captured": captured(game),
        "fen": to_fen(game),
    }


def captured(game):
    """Pieces each side has taken, in board letters:
    {"white": ["p", "n"], "black": ["P"]} (white took a black pawn and knight)."""
    taken = {"white": [], "black": []}
    for m in game.state.move_log:
        if m.piece_captured != "--":
            side = "white" if m.piece_moved[0] == "w" else "black"
            taken[side].append(_letter(m.piece_captured))
    return taken


# ---------------------------------------------------------------- helpers

def _letter(piece):
    """Engine piece ("wK", "bp") -> board letter ("K", "p")."""
    letter = piece[1].lower()
    return letter.upper() if piece[0] == "w" else letter


def _check_square(game):
    """Square of the king that is in check right now ("e1"), or None."""
    s = game.state
    if not s.in_check():
        return None
    r, c = s.white_king_location if s.white_to_move else s.black_king_location
    return _square_name(r, c)


def _square_name(r, c):
    return "abcdefgh"[c] + str(8 - r)


def _san(move, legal_moves):
    """Standard notation without +/#, e.g. Nf3, exd5, O-O, e8=Q, Nbd2.
    Same rules as _san() in vibecode_ui.py."""
    if move.is_castle_move:
        return "O-O" if move.end_col > move.start_col else "O-O-O"
    piece = move.piece_moved[1]
    target = move.get_rank_file(move.end_row, move.end_col)
    capture = move.piece_captured != "--"
    file = move.cols_to_files[move.start_col]
    rank = move.rows_to_ranks[move.start_row]
    if piece == "p":
        text = (file + "x" if capture else "") + target
        if move.is_pawn_promotion:
            text += "=" + move.promotion_choice
        return text
    rivals = [m for m in legal_moves
              if m.piece_moved == move.piece_moved
              and (m.end_row, m.end_col) == (move.end_row, move.end_col)
              and (m.start_row, m.start_col) != (move.start_row, move.start_col)]
    hint = ""
    if rivals:
        if all(m.start_col != move.start_col for m in rivals):
            hint = file
        elif all(m.start_row != move.start_row for m in rivals):
            hint = rank
        else:
            hint = file + rank
    return piece + hint + ("x" if capture else "") + target

def _board_rows(game):
    """8x8, rank 8 first, uppercase = white, lowercase = black, '.' = empty."""
    rows = []
    for row in game.state.board:
        rows.append(["." if sq == "--" else _letter(sq) for sq in row])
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
