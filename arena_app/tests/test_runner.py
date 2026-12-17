"""runner.py: one game, the live state from events, and a real match in worker processes."""

import sys
import time
import types

import adapter
import results
import runner


def fake_bot(name, choose_move):
    module = types.ModuleType(name)
    module.choose_move = choose_move
    sys.modules[name] = module
    return name


def chatty_first_move(game, time_limit):
    print("depth 1 ... depth 2 ...")             # like Ingebot2's debug print
    return adapter.legal_moves(game)[0]


def test_play_one_alternates_colours_and_hides_bot_prints(capsys):
    name = fake_bot("bot_chatty", chatty_first_move)
    a, b = runner.QuietPlayer(name), runner.QuietPlayer("ai_random")
    even = runner.play_one(0, a, b, 0.01, max_plies=10)
    odd = runner.play_one(1, a, b, 0.01, max_plies=10)
    assert (even["white"], even["a_color"]) == ("bot_chatty", "white")
    assert (odd["white"], odd["a_color"]) == ("ai_random", "black")
    assert even["plies"] == len(even["moves"]) <= 10
    assert even["think"]["a"]["moves"] == (even["plies"] + 1) // 2      # a moved on every white ply
    assert "depth" not in capsys.readouterr().out


def test_crash_loses_and_scores_for_the_other_side():
    def broken(game, time_limit):
        raise NotImplementedError("not written yet")
    a, b = runner.QuietPlayer("ai_random"), runner.QuietPlayer(fake_bot("bot_broken", broken))
    game = runner.play_one(0, a, b, 0.01)
    assert (game["how"], game["a_score"]) == ("crash", 1)


def test_match_state_replays_moves_and_counts():
    record = results.new_match("A", "B", 1, 0.1, 1)
    state = runner.MatchState(record)
    state.apply(("start", 0, {"white": "A", "black": "B"}), now=0)
    state.apply(("move", 0, "e2e4"), now=0)
    assert [g.index for g in state.running()] == [0]
    assert state.games[0].game.moves == ["e2e4"]
    game = {"index": 0, "white": "A", "black": "B", "a_color": "white", "winner": "white",
            "how": "checkmate", "plies": 1, "a_score": 1, "moves": ["e2e4"],
            "think": {"a": {"total": 0.1, "moves": 1, "max": 0.1},
                      "b": {"total": 0.0, "moves": 0, "max": 0.0}}}
    state.apply(("end", 0, game), now=1)
    assert state.done and record["wins"] == 1 and state.running() == []
    assert [g.index for g in state.finished()] == [0]


def test_real_match_in_worker_processes():
    run = runner.MatchRun("ai_random", "ai_random", games=4, time_limit=0.01, workers=2, max_plies=30)
    state = runner.MatchState(run.record)
    deadline = time.monotonic() + 60
    try:
        while not state.done and time.monotonic() < deadline:
            for event in run.poll():
                state.apply(event)
            time.sleep(0.02)
    finally:
        run.stop()
    assert state.done, state.errors
    assert results.games_played(run.record) == 4
    colours = sorted((g["index"], g["a_color"]) for g in run.record["games"])
    assert colours == [(0, "white"), (1, "black"), (2, "white"), (3, "black")]
    for g in run.record["games"]:
        replay = state.games[g["index"]].game          # the window saw every move
        assert replay.moves == g["moves"]
