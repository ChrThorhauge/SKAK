"""Engine rules tests: run these after every change to Engine.py.

If one fails, find the wrong move with:  python engine_tests/perft.py <name> <depth>
and compare against a known-good engine's divide output (e.g. Stockfish: `go perft 3`).
"""
import pytest

import Engine
from perft import POSITIONS, load_fen, perft

# Deepest depth per position that still runs in about 2 s with the current engine.
TEST_DEPTH = {"start": 3, "kiwipete": 3, "endgame": 4, "promotions": 3, "tricky": 3, "middlegame": 3}


@pytest.mark.parametrize("name", list(TEST_DEPTH))
def test_perft(name):
    fen, counts = POSITIONS[name]
    depth = TEST_DEPTH[name]
    assert perft(load_fen(fen), depth) == counts[depth]


def snapshot(gs):
    cr = gs.current_castle_rights
    return ([row[:] for row in gs.board], gs.white_to_move, gs.en_passant_possible,
            gs.white_king_location, gs.black_king_location,
            (cr.wks, cr.wqs, cr.bks, cr.bqs), len(gs.move_log), len(gs.position_log))


@pytest.mark.parametrize("name", list(TEST_DEPTH))
def test_search_leaves_the_position_unchanged(name):
    """make_move/undo_move and get_valid_moves must put everything back."""
    gs = load_fen(POSITIONS[name][0])
    before = snapshot(gs)
    perft(gs, 2)
    assert snapshot(gs) == before


def test_checkmate_flag():
    gs = Engine.Game_state()                       # fool's mate: 1.f3 e5 2.g4 Qh4#
    for start, end in (((6, 5), (5, 5)), ((1, 4), (3, 4)), ((6, 6), (4, 6)), ((0, 3), (4, 7))):
        gs.make_move(Engine.Move(start, end, gs.board))
    assert gs.get_valid_moves() == []
    assert gs.checkmate and not gs.stalemate


def test_stalemate_flag():
    gs = load_fen("7k/5Q2/6K1/8/8/8/8/8 b - -")   # black king h8, not in check, no moves
    assert gs.get_valid_moves() == []
    assert gs.stalemate and not gs.checkmate


def test_in_check():
    assert load_fen("4k3/8/8/8/8/8/8/4K2r w - -").in_check()        # rook h1 checks along rank 1
    assert not load_fen("4k3/8/8/8/8/8/8/4KN1r w - -").in_check()   # knight f1 blocks
