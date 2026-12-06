"""PvP clock and the AI plumbing (copy of the game, time limit, errors)."""

import pytest

import adapter
import ai_random as ai      # a computer with no safety net
import Ingebot
from game_store import Clock, GameError, GameStore
from storage import GameArchive

PROMOTION_SETUP = ["e2e4", "d7d5", "e4d5", "c7c6", "d5c6", "g8f6", "c6b7", "b8d7"]


class FakeTime:
    """Stands in for time.monotonic() so the tests don't have to wait."""
    def __init__(self):
        self.t = 1000.0

    def __call__(self):
        return self.t


def started(store, time_control="1+0"):
    s = store.create_pvp("alice", time_control)
    store.join(s.code, "bob")
    return s, s.players["white"], s.players["black"]


# ------------------------------------------------------------------ clock

def test_clock_starts_with_whites_first_move_and_adds_increment():
    t = FakeTime()
    store = GameStore(now=t)
    s, white, black = started(store, "3+2")
    t.t += 50                                   # waiting before the first move is free
    store.move(s.code, white, "e2e4")
    clock = store.snapshot(s.code, white)["clock"]
    assert clock == {"white": 180000, "black": 180000, "running": "black", "time_control": "3+2"}
    t.t += 5
    store.move(s.code, black, "e7e5")
    clock = store.snapshot(s.code, white)["clock"]
    assert clock["black"] == 177000             # 180 - 5 + 2
    assert clock["running"] == "white"
    t.t += 10
    assert store.snapshot(s.code, black)["clock"]["white"] == 170000


def test_timeout_ends_and_archives_the_game(tmp_path):
    archive = GameArchive(str(tmp_path / "games.json"))
    t = FakeTime()
    store = GameStore(archive, now=t)
    s, white, black = started(store, "1+0")
    store.move(s.code, white, "e2e4")
    t.t += 59.9
    assert store.snapshot(s.code, black)["status"] == "ongoing"
    t.t += 0.2
    state = store.snapshot(s.code, black)
    assert state["status"] == "timeout" and state["flagged"] == "black"
    assert state["winner"] == "white" and state["result"] == "1-0"
    assert state["your_turn"] is False and state["legal_moves"] == []
    assert state["clock"]["running"] is None and state["clock"]["black"] == 0
    with pytest.raises(GameError, match="Time is up"):
        store.move(s.code, black, "e7e5")
    [record] = archive.all()
    assert record["termination"] == "timeout" and record["result"] == "1-0"
    assert record["time_control"] == "1+0"


def test_late_move_is_refused_even_if_nobody_polled():
    t = FakeTime()
    store = GameStore(now=t)
    s, white, black = started(store, "1+0")
    store.move(s.code, white, "e2e4")
    t.t += 61
    with pytest.raises(GameError, match="Time is up"):
        store.move(s.code, black, "e7e5")


def test_lone_king_cannot_win_on_time():
    t = FakeTime()
    store = GameStore(now=t)
    s, white, black = started(store, "1+0")
    store.move(s.code, white, "e2e4")
    board = s.game.state.board                  # leave white with only its king
    for r in range(8):
        for c in range(8):
            if board[r][c][0] == "w" and board[r][c] != "wK":
                board[r][c] = "--"
    t.t += 61                                   # black flags
    state = store.snapshot(s.code, white)
    assert state["status"] == "timeout" and state["winner"] is None
    assert state["result"] == "1/2-1/2"


def test_no_clock_and_bad_time_controls():
    store = GameStore()
    assert store.snapshot(store.create_pvp("alice").code, "alice")["clock"] is None
    for bad in ("0+5", "abc", "5", "+3"):
        with pytest.raises(GameError):
            Clock(bad)


# ------------------------------------------------------------------ AI plumbing

def test_copy_game_is_independent():
    game = adapter.new_game()
    adapter.make_move(game, "e2e4")
    before = adapter.to_dict(game)
    copy = adapter.copy_game(game)
    gs = adapter.engine_state(copy)
    assert gs.move_functions["p"].__self__ is gs     # copy's move generators use the copy's board
    for _ in range(3):
        gs.make_move(gs.get_valid_moves()[0])
    assert adapter.to_dict(game) == before
    assert len(adapter.engine_state(game).move_log) == 1


def test_move_to_str_adds_the_promotion_letter():
    game = adapter.new_game()
    for m in PROMOTION_SETUP:
        adapter.make_move(game, m)
    gs = adapter.engine_state(adapter.copy_game(game))
    promos = sorted(adapter.move_to_str(m) for m in gs.get_valid_moves() if m.is_pawn_promotion)
    assert promos == ["b7a8q", "b7b8q", "b7c8q"]        # b8 is empty after ...Nd7


def test_choose_move_plays_on_a_copy():
    game = adapter.new_game()
    for _ in range(10):
        before = adapter.to_dict(game)
        move = Ingebot.choose_move(adapter.copy_game(game), 0.1)
        assert adapter.to_dict(game) == before
        assert move in adapter.legal_moves(game)
        adapter.make_move(game, move)


def test_server_gives_ai_a_copy_and_the_time_limit(monkeypatch):
    seen = {}

    def messy_ai(game, time_limit):
        seen["time_limit"] = time_limit
        gs = adapter.engine_state(game)
        gs.make_move(gs.get_valid_moves()[0])   # search leaves moves on the board...
        gs.make_move(gs.get_valid_moves()[0])
        return "e7e5"                           # ...but the real game only gets this one

    monkeypatch.setattr(Ingebot, "choose_move", messy_ai)
    store = GameStore(ai_time_limit=0.25, ai_versions={"Ingebot": "Ingebot"})
    s = store.create_ai("alice", "white")
    store.move(s.code, "alice", "e2e4")
    assert seen["time_limit"] == 0.25
    assert s.game.moves == ["e2e4", "e7e5"]
    assert len(adapter.engine_state(s.game).move_log) == 2


def test_broken_ai_gives_a_clear_error(monkeypatch):
    def unfinished(game, time_limit):
        raise NotImplementedError("evaluate() is still empty")

    # ai_random has no safety net (Ingebot falls back to a random move instead of failing)
    monkeypatch.setattr(ai, "choose_move", unfinished)
    store = GameStore()                                        # default computer: ai_random
    s = store.create_ai("alice", "white")
    with pytest.raises(GameError) as err:
        store.move(s.code, "alice", "e2e4")
    assert err.value.http_status == 500
    assert "NotImplementedError" in err.value.message


# ------------------------------------------------------------------ spectators / live list

def test_spectators_fade_and_abandoned_games_leave_the_list():
    t = FakeTime()
    store = GameStore(now=t)
    s, white, black = started(store, None)
    store.snapshot(s.code, "carol")
    assert store.snapshot(s.code, white)["spectators"] == ["carol"]
    t.t += 6                                         # carol closed the tab
    store.snapshot(s.code, black)
    assert store.snapshot(s.code, white)["spectators"] == []
    assert store.live_games() == [s]
    t.t += 61                                        # both players gone too
    assert store.live_games() == []
    store.snapshot(s.code, white)                    # white is back
    assert store.live_games() == [s]


def test_finished_games_leave_the_list():
    store = GameStore()
    s, white, black = started(store, None)
    for i, m in enumerate(["f2f3", "e7e5", "g2g4", "d8h4"]):
        store.move(s.code, white if i % 2 == 0 else black, m)
    assert store.live_games() == []


# ------------------------------------------------------------------ chat

def test_chat_between_players():
    t = FakeTime()
    store = GameStore(now=t)
    s, white, black = started(store, None)
    store.send_chat(s.code, white, "  good   luck!\n ")
    state = store.snapshot(s.code, black)
    assert [(m["color"], m["text"]) for m in state["chat"]] == [("white", "good luck!")]
    assert state["chat_open"] is True
    assert store.snapshot(s.code, "carol")["chat"][0]["text"] == "good luck!"   # spectators see it
    assert store.snapshot(s.code, "carol")["chat_open"] is False
    t.t += 11                                       # old messages stop being sent
    assert store.snapshot(s.code, black)["chat"] == []


def test_chat_rules():
    t = FakeTime()
    store = GameStore(now=t)
    s = store.create_pvp("alice")
    with pytest.raises(GameError, match="only open"):
        store.send_chat(s.code, "alice", "anyone?")     # nobody to talk to yet
    store.join(s.code, "bob")
    with pytest.raises(GameError) as err:
        store.send_chat(s.code, "carol", "hi")          # spectator
    assert err.value.http_status == 403
    for bad in ("", "   ", "x" * 201):
        with pytest.raises(GameError):
            store.send_chat(s.code, "alice", bad)
    store.send_chat(s.code, "alice", "hi")
    with pytest.raises(GameError) as err:
        store.send_chat(s.code, "alice", "hi again")    # too fast
    assert err.value.http_status == 429
    store.send_chat(s.code, "bob", "hey")               # the other player isn't slowed down
    t.t += 1.1
    store.send_chat(s.code, "alice", "hi again")
    ai_game = store.create_ai("alice", "white")
    with pytest.raises(GameError):
        store.send_chat(ai_game.code, "alice", "hello computer")


def test_chat_stays_open_briefly_after_the_game():
    t = FakeTime()
    store = GameStore(now=t)
    s, white, black = started(store, None)
    for i, m in enumerate(["f2f3", "e7e5", "g2g4", "d8h4"]):
        store.move(s.code, white if i % 2 == 0 else black, m)
    t.t += 5
    store.send_chat(s.code, white, "gg")
    t.t += 26
    assert store.snapshot(s.code, white)["chat_open"] is False
    with pytest.raises(GameError):
        store.send_chat(s.code, black, "gg")


def test_ingebot_plays_a_random_move_if_the_search_crashes(monkeypatch):
    def unfinished(gs, valid_moves, time_limit):
        raise NotImplementedError("evaluate() is still empty")

    monkeypatch.setattr(Ingebot, "find_best_move", unfinished)
    game = adapter.new_game()
    assert Ingebot.choose_move(game, 0.1) in adapter.legal_moves(game)
