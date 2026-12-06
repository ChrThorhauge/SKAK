"""Picking a colour when creating a game, and rematches with the colours swapped."""

import pytest

from game_store import AI_NAME, GameError, GameStore

MATE = ["f2f3", "e7e5", "g2g4", "d8h4"]          # fool's mate: Black wins


def finished(store, creator_color="white", time_control=None):
    s = store.create_pvp("alice", time_control, creator_color)
    store.join(s.code, "bob")
    for i, m in enumerate(MATE):
        store.move(s.code, s.players["white"] if i % 2 == 0 else s.players["black"], m)
    return s


# ------------------------------------------------------------------ colour choice

@pytest.mark.parametrize("choice", ["white", "black"])
def test_creator_picks_a_colour(choice):
    store = GameStore()
    s = store.create_pvp("alice", None, choice)
    assert s.players[choice] == "alice" and s.open_seat != choice
    store.join(s.code, "bob")
    assert s.color_of("bob") != choice


def test_random_colour_gives_both_sides():
    store = GameStore()
    seen = {store.create_pvp("alice", None, "random").color_of("alice") for _ in range(60)}
    assert seen == {"white", "black"}
    seen = {store.create_ai("alice", "random").color_of("alice") for _ in range(60)}
    assert seen == {"white", "black"}


def test_bad_colour_is_refused():
    store = GameStore()
    with pytest.raises(GameError):
        store.create_pvp("alice", None, "green")
    with pytest.raises(GameError):
        store.create_ai("alice", "purple")


# ------------------------------------------------------------------ rematch

def test_rematch_needs_both_players_and_swaps_colours():
    store = GameStore()
    old = finished(store, "white", "3+2")
    store.rematch(old.code, "alice")
    state = store.snapshot(old.code, "bob")
    assert state["rematch"] == {"offered": ["white"], "code": None}
    store.rematch(old.code, "alice")                          # pressing twice changes nothing
    assert store.snapshot(old.code, "bob")["rematch"]["code"] is None
    store.rematch(old.code, "bob")
    code = store.snapshot(old.code, "carol")["rematch"]["code"]
    new = store.require(code)
    assert new.players == {"white": "bob", "black": "alice"}
    assert new.time_control == "3+2" and new.ready and not new.is_over()
    assert new in store.live_games()
    store.rematch(old.code, "bob")                            # already started: same game
    assert old.rematch_code == code
    store.move(code, "bob", "e2e4")                           # bob opens now


def test_rematch_of_the_rematch_swaps_back():
    store = GameStore()
    old = finished(store, "white")
    store.rematch(old.code, "alice")
    store.rematch(old.code, "bob")
    new = store.require(old.rematch_code)
    for i, m in enumerate(MATE):
        store.move(new.code, new.players["white"] if i % 2 == 0 else new.players["black"], m)
    store.rematch(new.code, "bob")
    store.rematch(new.code, "alice")
    assert store.require(new.rematch_code).players == {"white": "alice", "black": "bob"}


def test_rematch_rules():
    store = GameStore()
    s = store.create_pvp("alice", None, "white")
    store.join(s.code, "bob")
    with pytest.raises(GameError, match="not over"):
        store.rematch(s.code, "alice")
    for i, m in enumerate(MATE):
        store.move(s.code, "alice" if i % 2 == 0 else "bob", m)
    with pytest.raises(GameError) as err:
        store.rematch(s.code, "carol")                        # spectators can't
    assert err.value.http_status == 403


def test_ai_rematch_starts_at_once_with_the_other_colour():
    store = GameStore()
    s = store.create_ai("alice", "white")
    s.game.state.checkmate = True                             # pretend the game ended
    store.rematch(s.code, "alice")
    new = store.require(s.rematch_code)
    assert new.mode == "ai"
    assert new.players == {"white": AI_NAME, "black": "alice"}
    assert len(new.game.moves) == 1                           # the computer opened as White
