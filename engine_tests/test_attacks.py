"""Tests for Game_state.is_square_attacked(row, col, by_color).

    by_color is "w" or "b": is the square (row, col) attacked by that side's pieces?
    Rows/cols as on the board: row 0 = rank 8, col 0 = file a.

They are skipped until the method exists. Squares are written as "e4" for readability.
"""
import pytest

import Engine
from perft import POSITIONS, load_fen

pytestmark = pytest.mark.skipif(not hasattr(Engine.Game_state, "is_square_attacked"),
                                reason="Game_state.is_square_attacked not written yet")


def sq(name):
    return 8 - int(name[1]), "abcdefgh".index(name[0])


def attacked(fen, square, by):
    return load_fen(fen).is_square_attacked(*sq(square), by)


@pytest.mark.parametrize("fen, square, by, expected", [
    # rook: along files and ranks, stopped by the first piece of either colour
    ("4k3/8/8/8/8/8/8/R3K3 w - -", "a8", "w", True),
    ("4k3/8/8/8/8/8/8/R3K3 w - -", "d1", "w", True),
    ("4k3/8/8/8/8/8/8/R3K3 w - -", "b2", "w", False),
    ("4k3/8/8/8/P7/8/8/R3K3 w - -", "a8", "w", False),     # own pawn blocks
    ("4k3/8/8/8/p7/8/8/R3K3 w - -", "a8", "w", False),     # enemy pawn blocks...
    ("4k3/8/8/8/p7/8/8/R3K3 w - -", "a4", "w", True),      # ...but is itself attacked
    ("4k3/8/8/8/8/8/8/R3K3 w - -", "a8", "b", False),      # the rook is white, not black
    # bishop: diagonals only
    ("4k3/8/8/8/8/8/8/2B1K3 w - -", "h6", "w", True),
    ("4k3/8/8/8/8/8/8/2B1K3 w - -", "a3", "w", True),
    ("4k3/8/8/8/8/8/8/2B1K3 w - -", "c3", "w", False),
    ("4k3/8/8/8/8/4p3/8/2B1K3 w - -", "h6", "w", False),   # blocked on e3
    # queen: both
    ("4k3/8/8/8/8/8/8/3QK3 w - -", "h5", "w", True),
    ("4k3/8/8/8/8/8/8/3QK3 w - -", "d7", "w", True),
    ("4k3/8/8/8/8/8/8/3QK3 w - -", "e3", "w", False),
    # knight: jumps, so blockers don't matter
    ("4k3/8/8/8/8/8/PPP5/1N2K3 w - -", "c3", "w", True),
    ("4k3/8/8/8/8/8/8/1N2K3 w - -", "d2", "w", True),
    ("4k3/8/8/8/8/8/8/1N2K3 w - -", "b3", "w", False),
    # king
    ("4k3/8/8/8/8/8/8/4K3 w - -", "d2", "w", True),
    ("4k3/8/8/8/8/8/8/4K3 w - -", "c2", "w", False),
    # pawns attack diagonally forwards only, never straight ahead or backwards
    ("4k3/8/8/8/4P3/8/8/4K3 w - -", "d5", "w", True),
    ("4k3/8/8/8/4P3/8/8/4K3 w - -", "f5", "w", True),
    ("4k3/8/8/8/4P3/8/8/4K3 w - -", "e5", "w", False),
    ("4k3/8/8/8/4P3/8/8/4K3 w - -", "d3", "w", False),
    ("4k3/8/8/4p3/8/8/8/4K3 w - -", "d4", "b", True),
    ("4k3/8/8/4p3/8/8/8/4K3 w - -", "d6", "b", False),
    # edges: no wrapping round the board (board[r][-1] is the h-file in Python!)
    ("4k3/8/8/8/7P/8/8/4K3 w - -", "a5", "w", False),
    ("4k3/8/8/8/1p5R/8/8/4K3 w - -", "a4", "w", False),    # rook h4 is blocked by b4
    ("K7/8/8/8/8/8/8/7k w - -", "a8", "b", False),          # board[-1][-1] is the h1 king
    ("4k3/8/8/8/8/8/8/K7 w - -", "h1", "w", False),
    ("4k3/8/8/8/8/8/8/K7 w - -", "a1", "b", False),        # corner square: no IndexError
    ("K7/8/8/8/8/8/8/7k w - -", "h8", "w", False),
])
def test_is_square_attacked(fen, square, by, expected):
    assert attacked(fen, square, by) is expected


def test_does_not_change_the_position():
    gs = load_fen(POSITIONS["kiwipete"][0])
    board, turn = [row[:] for row in gs.board], gs.white_to_move
    for r in range(8):
        for c in range(8):
            gs.is_square_attacked(r, c, "w")
            gs.is_square_attacked(r, c, "b")
    assert gs.board == board and gs.white_to_move == turn


@pytest.mark.parametrize("name", list(POSITIONS))
def test_agrees_with_in_check(name):
    """In every position up to 2 plies deep: king attacked <=> in_check()."""
    gs = load_fen(POSITIONS[name][0])

    def king_attacked():
        r, c = gs.white_king_location if gs.white_to_move else gs.black_king_location
        return gs.is_square_attacked(r, c, "b" if gs.white_to_move else "w")

    def walk(depth):
        assert king_attacked() == gs.in_check()
        if depth:
            for m in gs.get_valid_moves():
                gs.make_move(m)
                walk(depth - 1)
                gs.undo_move()

    walk(2)
