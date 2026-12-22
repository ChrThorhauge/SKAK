"""Resigning: the game ends at once and the opponent wins."""

import pytest

from game_store import AI_NAME, GameError, GameStore


def pvp(store, time_control=None):
    s = store.create_pvp("alice", time_control, "white")
    store.join(s.code, "bob")
    return s


def test_resign_ends_the_game_and_opponent_wins():
    store = GameStore()
    s = pvp(store, "3+2")
    store.move(s.code, "alice", "e2e4")
    store.resign(s.code, "alice")
    state = store.snapshot(s.code, "carol")
    assert state["status"] == "resigned" and state["resigned"] == "white"
    assert state["winner"] == "black" and state["result"] == "0-1"
    assert state["clock"]["running"] is None
    assert s not in store.live_games()
    with pytest.raises(GameError):
        store.move(s.code, "bob", "e7e5")
    with pytest.raises(GameError):
        store.resign(s.code, "bob")                      # already over


def test_resign_on_opponents_turn_and_rematch_after():
    store = GameStore()
    s = pvp(store)
    store.resign(s.code, "bob")                          # white to move, black gives up
    assert s.winner() == "white"
    store.rematch(s.code, "alice")
    store.rematch(s.code, "bob")
    assert s.rematch_code


def test_only_seated_players_can_resign():
    store = GameStore()
    s = store.create_pvp("alice", None, "white")
    with pytest.raises(GameError):
        store.resign(s.code, "alice")                    # no opponent yet
    store.join(s.code, "bob")
    with pytest.raises(GameError):
        store.resign(s.code, "carol")


def test_resign_against_the_computer():
    store = GameStore()
    s = store.create_ai("alice", "white")
    store.resign(s.code, "alice")
    assert s.is_over() and s.winner() == "black" and s.players["black"] == AI_NAME


def test_resign_api(make_client):
    alice, bob = make_client("alice"), make_client("bob")
    r = alice.post("/play/pvp", data={"time_control": "none", "color": "white"})
    code = r.headers["Location"].rsplit("/", 1)[-1]
    bob.post("/play/join", data={"code": code})
    r = bob.post(f"/api/game/{code}/resign")
    assert r.status_code == 200
    assert r.get_json()["status"] == "resigned" and r.get_json()["winner"] == "white"
    assert r.get_json()["rating_change"]["white"][1] > r.get_json()["rating_change"]["white"][0]
    assert alice.post(f"/api/game/{code}/resign").status_code == 409
