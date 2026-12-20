import pytest

import adapter
import Ingebot


def play(game, moves):
    for m in moves:
        adapter.make_move(game, m)


FOOLS_MATE = ["f2f3", "e7e5", "g2g4", "d8h4"]


def test_start_position_has_20_legal_moves():
    game = adapter.new_game()
    assert len(adapter.legal_moves(game)) == 20
    assert "e2e4" in adapter.legal_moves(game)


def test_start_position_dict():
    d = adapter.to_dict(adapter.new_game())
    assert d["board"][0] == list("rnbqkbnr")
    assert d["board"][1] == list("pppppppp")
    assert d["board"][4] == list("........")
    assert d["board"][7] == list("RNBQKBNR")
    assert d["turn"] == "white"
    assert d["status"] == "ongoing"
    assert d["winner"] is None
    assert d["in_check"] is False
    assert d["moves"] == []
    assert d["fen"] == "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1"


def test_move_changes_turn_and_board():
    game = adapter.new_game()
    adapter.make_move(game, "e2e4")
    d = adapter.to_dict(game)
    assert d["turn"] == "black"
    assert d["board"][6][4] == "."
    assert d["board"][4][4] == "P"
    assert d["last_move"] == "e2e4"
    assert d["fen"] == "rnbqkbnr/pppppppp/8/8/4P3/8/PPPP1PPP/RNBQKBNR b KQkq e3 0 1"


@pytest.mark.parametrize("bad", ["e2e5", "e7e5", "a1a1", "zz99", "", "e2", None, 42])
def test_illegal_move_is_rejected_and_nothing_changes(bad):
    game = adapter.new_game()
    before = adapter.to_dict(game)
    with pytest.raises(adapter.IllegalMoveError):
        adapter.make_move(game, bad)
    assert adapter.to_dict(game) == before


def test_checkmate_is_detected():
    game = adapter.new_game()
    play(game, FOOLS_MATE)
    d = adapter.to_dict(game)
    assert d["status"] == "checkmate"
    assert d["winner"] == "black"
    assert d["in_check"] is True
    assert adapter.legal_moves(game) == []
    assert adapter.is_over(game)


def test_stalemate_is_detected():
    # Sam Loyd's 10-move stalemate
    game = adapter.new_game()
    play(game, ["e2e3", "a7a5", "d1h5", "a8a6", "h5a5", "h7h5", "h2h4", "a6h6", "a5c7", "f7f6",
                "c7d7", "e8f7", "d7b7", "d8d3", "b7b8", "d3h7", "b8c8", "f7g6", "c8e6"])
    d = adapter.to_dict(game)
    assert d["status"] == "stalemate"
    assert d["winner"] is None
    assert adapter.legal_moves(game) == []


def test_threefold_repetition_ends_the_game():
    game = adapter.new_game()
    play(game, ["g1f3", "g8f6", "f3g1", "f6g8"] * 2)
    assert adapter.status(game) == "repetition"
    assert adapter.legal_moves(game) == []


def test_promotion_offers_four_pieces_and_respects_choice():
    game = adapter.new_game()
    play(game, ["e2e4", "d7d5", "e4d5", "c7c6", "d5c6", "g8f6", "c6b7", "b8d7"])
    legal = adapter.legal_moves(game)
    for p in "qrbn":
        assert "b7a8" + p in legal
        assert "b7c8" + p in legal
    assert "b7a8" not in legal                 # promotion must say which piece
    adapter.make_move(game, "b7a8n")
    assert adapter.to_dict(game)["board"][0][0] == "N"


def test_castling_moves_the_rook():
    game = adapter.new_game()
    play(game, ["e2e4", "e7e5", "g1f3", "b8c6", "f1c4", "g8f6"])
    assert "e1g1" in adapter.legal_moves(game)
    adapter.make_move(game, "e1g1")
    d = adapter.to_dict(game)
    assert d["board"][7][4:] == [".", "R", "K", "."]
    assert d["fen"].split()[2] == "kq"


def test_en_passant_removes_the_pawn():
    game = adapter.new_game()
    play(game, ["e2e4", "a7a6", "e4e5", "d7d5"])
    assert "e5d6" in adapter.legal_moves(game)
    adapter.make_move(game, "e5d6")
    d = adapter.to_dict(game)
    assert d["board"][2][3] == "P"
    assert d["board"][3][3] == "."


def test_standard_notation():
    game = adapter.new_game()
    play(game, ["e2e4", "d7d5", "e4d5", "g8f6", "g1f3", "f6d5", "f1c4", "e7e6", "e1g1"])
    assert adapter.to_dict(game)["san"] == ["e4", "d5", "exd5", "Nf6", "Nf3", "Nxd5", "Bc4", "e6", "O-O"]


def test_notation_check_mate_promotion_and_disambiguation():
    game = adapter.new_game()
    play(game, FOOLS_MATE)
    assert adapter.to_dict(game)["san"] == ["f3", "e5", "g4", "Qh4#"]

    game = adapter.new_game()
    play(game, ["e2e4", "f7f5", "d1h5"])
    assert adapter.to_dict(game)["san"][-1] == "Qh5+"

    game = adapter.new_game()
    play(game, ["d2d4", "a7a6", "g1f3", "a6a5", "b1d2"])
    assert adapter.to_dict(game)["san"][-1] == "Nbd2"           # Nf3 could also go to d2

    game = adapter.new_game()
    play(game, ["e2e4", "d7d5", "e4d5", "c7c6", "d5c6", "g8f6", "c6b7", "b8d7", "b7a8q"])
    assert adapter.to_dict(game)["san"][-1] == "bxa8=Q"


def test_history_captured_and_check_square():
    game = adapter.new_game()
    play(game, ["e2e4", "d7d5", "e4d5", "d8d5", "b1c3", "d5e5", "g1e2"])
    d = adapter.to_dict(game)
    assert d["captured"] == {"white": ["p"], "black": ["P"]}
    h = dict(d["history"][2])
    board, check_square = h.pop("board"), h.pop("check_square")
    assert h == {"uci": "e4d5", "san": "exd5", "capture": True, "castle": False,
                 "check": False, "status": "ongoing"}
    assert board[3][3] == "P" and board[4][4] == "." and check_square is None   # pawn now on d5
    assert d["history"][5]["check"] is True and d["san"][5] == "Qe5+"
    assert d["history"][5]["check_square"] == "e1"
    assert d["check_square"] is None                             # Ne2 blocked the check

    game = adapter.new_game()
    play(game, FOOLS_MATE)
    d = adapter.to_dict(game)
    assert d["check_square"] == "e1"
    assert d["history"][-1]["status"] == "checkmate"


def test_history_snapshots_let_you_browse_every_position():
    game = adapter.new_game()
    start = adapter.to_dict(game)
    assert start["start_board"] == start["board"] and start["history"] == []

    moves = ["e2e4", "d7d5", "e4d5", "d8d5", "b1c3", "d5e5", "g1e2"]
    boards = []
    for m in moves:
        adapter.make_move(game, m)
        boards.append(adapter.to_dict(game)["board"])                # live board after each move
    d = adapter.to_dict(game)
    assert [h["board"] for h in d["history"]] == boards
    assert d["start_board"] == start["board"]                         # unchanged by the moves
    assert d["history"][-1]["board"] == d["board"]


def test_ai_returns_a_legal_move():
    game = adapter.new_game()
    for _ in range(10):
        move = Ingebot.choose_move(game)
        assert move in adapter.legal_moves(game)
        adapter.make_move(game, move)
