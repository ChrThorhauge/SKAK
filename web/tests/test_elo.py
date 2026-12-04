"""Elo: ELO.update_elo is applied once per finished PvP game and saved to users.json."""

import pytest

import ELO
from game_store import GameStore
from storage import GameArchive, UserStore, atomic_write_json

MATE = ["f2f3", "e7e5", "g2g4", "d8h4"]          # fool's mate: Black wins


class FakeTime:
    def __init__(self):
        self.t = 1000.0

    def __call__(self):
        return self.t


@pytest.fixture
def users(tmp_path):
    store = UserStore(str(tmp_path / "users.json"), 1200)
    for name in ("alice", "bob"):
        store.create(name, "secret123")
    return store


def set_rating(users, name, rating):
    data = users._load()
    data[name]["rating"] = rating
    atomic_write_json(users.path, data)


def play(store, moves, time_control=None):
    s = store.create_pvp("alice", time_control)
    store.join(s.code, "bob")
    w, b = s.players["white"], s.players["black"]
    for i, m in enumerate(moves):
        store.move(s.code, w if i % 2 == 0 else b, m)
    return s


def test_update_elo_formula():
    assert ELO.update_elo(1200, 1200, 1) == (1216, 1184)
    assert ELO.update_elo(1200, 1200, 0.5) == (1200, 1200)
    assert ELO.update_elo(1400, 1200, 1) == (1408, 1192)       # favourite wins: small gain
    assert ELO.update_elo(1400, 1200, 0) == (1376, 1224)       # upset: big swing


def test_record_game_updates_both_players(users):
    change = users.record_game("Alice", "BOB", 0.5)             # names are case-insensitive
    assert change == {"white": [1200, 1200], "black": [1200, 1200]}
    set_rating(users, "alice", 1400)
    change = users.record_game("bob", "alice", 1)               # bob (White) beats the favourite
    assert change == {"white": [1200, 1224], "black": [1400, 1376]}
    assert users.get("bob")["rating"] == 1224
    assert users.get("alice")["rating"] == 1376


def test_record_game_skips_unknown_players(users):
    assert users.record_game("alice", "ghost", 1) is None
    assert users.get("alice")["rating"] == 1200


def test_checkmate_updates_ratings_once(users, tmp_path):
    archive = GameArchive(str(tmp_path / "games.json"))
    store = GameStore(archive, ratings=users)
    s = play(store, MATE)
    loser, winner = s.players["white"], s.players["black"]
    assert users.get(winner)["rating"] == 1216
    assert users.get(loser)["rating"] == 1184
    for _ in range(3):                                          # more polls change nothing
        store.snapshot(s.code, winner)
    assert users.get(winner)["rating"] == 1216
    [record] = archive.all()
    assert record["ratings"] == {"white": [1200, 1184], "black": [1200, 1216]}
    assert store.snapshot(s.code, "carol")["rating_change"] == record["ratings"]


def test_timeout_updates_ratings(users):
    t = FakeTime()
    store = GameStore(ratings=users, now=t)
    s = play(store, ["e2e4"], "1+0")
    assert store.snapshot(s.code, "alice")["rating_change"] is None   # still playing
    t.t += 61                                                   # Black flags
    state = store.snapshot(s.code, "alice")
    assert state["winner"] == "white"
    assert state["rating_change"] == {"white": [1200, 1216], "black": [1200, 1184]}


def test_ai_games_are_not_rated(users):
    store = GameStore(ratings=users)
    s = store.create_ai("alice", "white")
    store.move(s.code, "alice", "e2e4")
    assert store.snapshot(s.code, "alice")["rating_change"] is None
    assert users.get("alice")["rating"] == 1200


def test_broken_rating_update_does_not_break_the_game(users, monkeypatch, capsys):
    def broken(*args):
        raise ValueError("oops")
    monkeypatch.setattr(ELO, "update_elo", broken)
    store = GameStore(ratings=users)
    s = play(store, MATE)
    state = store.snapshot(s.code, "alice")
    assert state["status"] == "checkmate" and state["rating_change"] is None
    assert users.get("alice")["rating"] == 1200
    assert "ValueError: oops" in capsys.readouterr().err
