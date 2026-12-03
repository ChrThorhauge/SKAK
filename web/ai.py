"""
The computer opponent for "Player vs AI".

The server calls exactly one function:

    choose_move(game, time_limit) -> str        e.g. "e2e4" or "e7e8q"

  * `game` is a private COPY of the real game (adapter.copy_game), so your
    search can make and undo as many moves on it as it likes.
  * `time_limit` is roughly how many seconds you have (AI_TIME_LIMIT in
    config.py). Nothing stops you overshooting, but the player is waiting.
  * The string you return is checked against the real game's legal moves
    and then played.

Right now find_best_move() picks a random move. The functions under it are
the usual building blocks of a real engine. They are empty on purpose; they
are yours to write. Suggested order:

    1. evaluate()         material only to begin with
    2. negamax()          plain alpha-beta to a fixed depth
    3. search_root()      try every move at the root, keep the best
    4. find_best_move()   iterative deepening: depth 1, 2, 3, ... until time is up
    5. order_moves()      captures first -> many more cutoffs -> deeper search
    6. quiescence()       keep searching captures at depth 0 (no "horizon" blunders)

They all work directly on your engine's Game_state (`gs`) and Move objects,
the same ones main.py uses:

    gs.get_valid_moves()   legal Moves for the side to move; also sets
                           gs.checkmate / gs.stalemate / gs.draw_by_repetition
    gs.make_move(m)        play a Move        gs.undo_move()   take it back
    gs.white_to_move       gs.board[r][c] -> "wK", "bp", "--", ...
    gs.in_check()          gs.position_key()  (hashable: good for a table)
    m.piece_moved, m.piece_captured, m.is_pawn_promotion, m.promotion_choice

Tip: Engine.Move defines __eq__ but not __hash__, so Moves can't go in a set
or be dict keys. Use m.move_id (an int) instead.
"""

import random
import time

import adapter

PIECE_VALUES = {"K": 0, "Q": 900, "R": 500, "B": 330, "N": 320, "p": 100}   # centipawns
CHECKMATE = 100_000
STALEMATE = 0


class OutOfTime(Exception):
    """Raise this inside the search when time.monotonic() passes the deadline.
    find_best_move() catches it and keeps the move from the last depth that
    finished completely."""


# ---------------------------------------------------------------- called by the server

def choose_move(game, time_limit=1.5):
    gs = adapter.engine_state(game)          # `game` is already a copy: safe to change
    valid_moves = gs.get_valid_moves()
    if not valid_moves:
        raise ValueError("no legal moves: the game is over")
    best = find_best_move(gs, valid_moves, time_limit)
    return adapter.move_to_str(best)


# ---------------------------------------------------------------- yours to write

def find_best_move(gs, valid_moves, time_limit):
    """Return the Move to play (one of valid_moves).

    Placeholder: a random move. Replace with iterative deepening, e.g.

        deadline = time.monotonic() + time_limit
        best = valid_moves[0]
        depth = 1
        try:
            while True:
                best = search_root(gs, valid_moves, depth, deadline)
                depth += 1
        except OutOfTime:
            pass                    # keep the best move of the last full depth
        return best
    """
    return random.choice(valid_moves)


def search_root(gs, valid_moves, depth, deadline):
    """Search every root move `depth` plies deep and return the best Move.

    For each move m (best one from the previous depth first):
        gs.make_move(m)
        score = -negamax(gs, depth - 1, -beta, -alpha, deadline)
        gs.undo_move()
    and keep the move with the highest score.
    """
    raise NotImplementedError


def negamax(gs, depth, alpha, beta, deadline):
    """Alpha-beta search. Returns the score for the side to move
    (positive = good for whoever is to move in `gs`).

        if time.monotonic() > deadline: raise OutOfTime
        moves = gs.get_valid_moves()
        if gs.checkmate: return -CHECKMATE    (minus plies from the root: prefer faster mates)
        if gs.stalemate or gs.draw_by_repetition: return STALEMATE
        if depth == 0: return quiescence(gs, alpha, beta, deadline)   (or evaluate(gs))
        for m in order_moves(gs, moves):
            make, score = -negamax(gs, depth - 1, -beta, -alpha, deadline), undo
            if score >= beta: return beta     (cutoff: the opponent won't allow this line)
            alpha = max(alpha, score)
        return alpha
    """
    raise NotImplementedError


def quiescence(gs, alpha, beta, deadline):
    """At depth 0, keep searching CAPTURES only, so the search never stops in
    the middle of an exchange (e.g. QxP when the pawn is defended).

        stand_pat = evaluate(gs); if stand_pat >= beta: return beta
        alpha = max(alpha, stand_pat)
        for each capture (m.piece_captured != "--"), best first: make, -quiescence, undo, cutoffs
    """
    raise NotImplementedError


def evaluate(gs):
    """Score of the position in centipawns, from the side to move's view.

    Start with material: sum PIECE_VALUES for white minus black (board
    squares look like "wQ" / "bp"; the piece letter is square[1]), then
    flip the sign if it is black to move. Later: piece-square tables,
    king safety, pawn structure, mobility...
    """
    raise NotImplementedError


def order_moves(gs, moves):
    """Return `moves` sorted best guess first. Good ordering lets alpha-beta
    cut much more, so you reach a deeper depth in the same time.

    Usual order: captures by MVV-LVA (most valuable victim, least valuable
    attacker: PxQ before QxP), then promotions, then quiet moves.
    """
    return moves
