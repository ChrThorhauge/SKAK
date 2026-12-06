"""Picking which computer version to play (config.AI_VERSIONS -> module with choose_move)."""

import importlib

import pytest

import adapter
import ai_random
import config
from game_store import GameError, GameStore

VERSIONS = {"Latest": "ai", "Random": "ai_random"}


def test_each_version_plays_with_its_own_module(monkeypatch):
    calls = []
    monkeypatch.setattr(ai_random, "choose_move",
                        lambda game, t: calls.append("random") or adapter.legal_moves(game)[0])
    store = GameStore(ai_versions=VERSIONS, default_ai_version="Latest")
    s = store.create_ai("alice", "black", "Random")            # computer opens as White
    assert calls == ["random"] and len(s.game.moves) == 1
    state = store.snapshot(s.code, "alice")
    assert state["ai_version"] == "Random" and state["ai_color"] == "white"


def test_default_and_unknown_versions():
    store = GameStore(ai_versions=VERSIONS, default_ai_version="Latest")
    assert store.create_ai("alice", "white").ai_version == "Latest"
    with pytest.raises(GameError, match="Pick a computer"):
        store.create_ai("alice", "white", "Stockfish")


def test_rematch_keeps_the_version():
    store = GameStore(ai_versions=VERSIONS)
    s = store.create_ai("alice", "white", "Random")
    s.game.state.checkmate = True                              # pretend it ended
    store.rematch(s.code, "alice")
    new = store.require(s.rematch_code)
    assert new.ai_version == "Random" and new.color_of("alice") == "black"


def test_missing_module_gives_a_clear_error():
    store = GameStore(ai_versions={"Ghost": "ai_does_not_exist"})
    s = store.create_ai("alice", "white")
    with pytest.raises(GameError) as err:
        store.move(s.code, "alice", "e2e4")
    assert err.value.http_status == 500 and "ModuleNotFoundError" in err.value.message


def test_config_versions_point_at_real_modules():
    assert config.DEFAULT_AI_VERSION in config.AI_VERSIONS
    for module in config.AI_VERSIONS.values():
        assert callable(importlib.import_module(module).choose_move), module


def test_menu_dropdown_and_route(make_client):
    c = make_client("alice")
    page = c.get("/menu").get_data(as_text=True)
    assert '<option value="Engine" selected>' in page and '<option value="Random"' in page
    r = c.post("/play/ai", data={"color": "white", "ai_version": "Random"})
    code = r.headers["Location"].rsplit("/", 1)[1]
    state = c.get(f"/api/game/{code}").get_json()
    assert state["ai_version"] == "Random" and state["ratings"]["black"] is None
    assert "vs computer (Random)" in c.get("/menu/live").get_data(as_text=True)
