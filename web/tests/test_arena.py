"""arena.py: AI vs AI games, scoring, crash / illegal move handling, self-play records."""

import json
import sys
import types

import arena


def fake_ai(name, choose_move):
    module = types.ModuleType(name)
    module.choose_move = choose_move
    sys.modules[name] = module
    return name


def first_move(game, time_limit):
    import adapter
    return adapter.legal_moves(game)[0]


def test_random_vs_random_records_every_position(tmp_path, capsys):
    out = tmp_path / "sp.jsonl"
    w, d, l = arena.run("ai_random", "ai_random", games=2, time_limit=0.01,
                        max_plies=40, record=str(out))
    assert w + d + l == 2
    rows = [json.loads(line) for line in out.read_text().splitlines()]
    assert rows[0]["ply"] == 0 and rows[0]["fen"].startswith("rnbqkbnr/pppppppp/")
    assert {r["game"] for r in rows} == {0, 1}
    assert all(r["result"] in (0, 0.5, 1) for r in rows)
    assert "score" in capsys.readouterr().out


def test_crashing_ai_loses(capsys):
    def broken(game, time_limit):
        raise NotImplementedError("evaluate() is still empty")
    name = fake_ai("ai_broken", broken)
    w, d, l = arena.run("ai_random", name, games=2, time_limit=0.01)
    assert (w, d, l) == (2, 0, 0)
    assert "NotImplementedError" in capsys.readouterr().err


def test_illegal_move_loses(capsys):
    name = fake_ai("ai_cheater", lambda game, t: "e2e5")
    w, d, l = arena.run("ai_random", name, games=2, time_limit=0.01)
    assert (w, d, l) == (2, 0, 0)
    assert "illegal move" in capsys.readouterr().out


def test_move_limit_is_a_draw():
    a, b = arena.Player(fake_ai("ai_first", first_move)), arena.Player("ai_random")
    winner, how, positions = arena.play_game(a, b, 0.01, max_plies=6)
    assert winner is None and how == "move limit" and len(positions) == 6


def test_elo_difference():
    assert arena.elo_difference(0.5) == 0
    assert round(arena.elo_difference(0.76)) == 200
    assert arena.elo_difference(1.0) is None
