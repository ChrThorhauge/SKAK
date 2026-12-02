import json
import os

import pytest

from app import create_app


def game_code(response):
    assert response.status_code == 302, response.data
    return response.headers["Location"].rstrip("/").split("/")[-1]


def move(client, code, mv):
    return client.post(f"/api/game/{code}/move", json={"move": mv})


@pytest.fixture
def pvp(make_client):
    """A started PvP game: returns (code, white_client, black_client)."""
    alice, bob = make_client("alice"), make_client("bob")
    code = game_code(alice.post("/play/pvp"))
    r = bob.post("/play/join", data={"code": code.lower()})     # codes are case-insensitive
    assert r.status_code == 302
    state = alice.get(f"/api/game/{code}").get_json()
    white, black = (alice, bob) if state["players"]["white"] == "alice" else (bob, alice)
    return code, white, black


# ------------------------------------------------------------------ accounts

def test_login_page_and_redirects(make_client):
    c = make_client()
    assert c.get("/").headers["Location"].endswith("/login")
    assert c.get("/menu").headers["Location"].endswith("/login")
    assert c.get("/api/game/ABCDEF").status_code == 401
    assert c.get("/login").status_code == 200


def test_register_stores_hashed_password(app, make_client):
    c = make_client("alice", "hunter22")
    assert c.get("/menu").status_code == 200
    with open(os.path.join(app.config["DATA_DIR"], "users.json")) as f:
        users = json.load(f)
    assert users["alice"]["rating"] == 1200
    assert "hunter22" not in json.dumps(users)
    assert users["alice"]["password_hash"].startswith(("scrypt:", "pbkdf2:"))


def test_register_validation(make_client):
    make_client("alice")
    c = make_client()
    dup = c.post("/register", data={"username": "ALICE", "password": "abcd", "password2": "abcd"})
    assert dup.status_code == 400 and b"taken" in dup.data
    short = c.post("/register", data={"username": "zed", "password": "ab", "password2": "ab"})
    assert short.status_code == 400
    mismatch = c.post("/register", data={"username": "zed", "password": "abcd", "password2": "abce"})
    assert mismatch.status_code == 400


def test_login_logout(make_client):
    make_client("alice", "hunter22")
    c = make_client()
    assert c.post("/login", data={"username": "alice", "password": "wrong"}).status_code == 401
    assert c.get("/menu").status_code == 302
    r = c.post("/login", data={"username": "alice", "password": "hunter22"})
    assert r.status_code == 302 and r.headers["Location"].endswith("/menu")
    assert b"alice" in c.get("/menu").data
    c.post("/logout")
    assert c.get("/menu").status_code == 302


def test_admin_bypass_enabled(make_client):
    c = make_client()
    assert b"Admin (dev) login" in c.get("/login").data
    r = c.post("/admin-login")
    assert r.status_code == 302
    menu = c.get("/menu")
    assert menu.status_code == 200 and b"admin" in menu.data


def test_admin_has_no_usable_password(make_client):
    make_client().post("/admin-login")
    c = make_client()
    assert c.post("/login", data={"username": "admin", "password": ""}).status_code == 401


def test_admin_bypass_disabled(tmp_path):
    app = create_app({"TESTING": True, "SECRET_KEY": "x", "DATA_DIR": str(tmp_path),
                      "DEV_ADMIN_BYPASS": False})
    c = app.test_client()
    assert b"Admin (dev) login" not in c.get("/login").data
    assert c.post("/admin-login").status_code == 404
    assert c.get("/menu").status_code == 302


# ------------------------------------------------------------------ PvP

def test_create_and_join_game(make_client):
    alice, bob, carol = make_client("alice"), make_client("bob"), make_client("carol")
    code = game_code(alice.post("/play/pvp"))
    state = alice.get(f"/api/game/{code}").get_json()
    assert state["ready"] is False
    assert state["you"] in ("white", "black")
    assert state["legal_moves"] == []
    assert sorted(p for p in state["players"].values() if p) == ["alice"]

    # the share link shows a join page to others
    assert b"Join game" in bob.get(f"/game/{code}").data
    bob.post("/play/join", data={"code": code})
    state = bob.get(f"/api/game/{code}").get_json()
    assert state["ready"] is True
    assert sorted(state["players"].values()) == ["alice", "bob"]
    assert state["you"] != alice.get(f"/api/game/{code}").get_json()["you"]

    # game is full: a third user can watch but not join
    r = carol.post("/play/join", data={"code": code})
    assert r.status_code == 302 and r.headers["Location"].endswith("/menu")
    assert carol.get(f"/api/game/{code}").get_json()["you"] is None
    assert move(carol, code, "e2e4").status_code == 403


def test_join_unknown_code(make_client):
    c = make_client("alice")
    r = c.post("/play/join", data={"code": "NOPE99"}, follow_redirects=True)
    assert b"No game with that code" in r.data
    assert c.get("/api/game/NOPE99").status_code == 404


def test_cannot_move_before_opponent_joins(make_client):
    alice = make_client("alice")
    code = game_code(alice.post("/play/pvp"))
    r = move(alice, code, "e2e4")
    assert r.status_code == 409


def test_legal_move(pvp):
    code, white, black = pvp
    assert "e2e4" in white.get(f"/api/game/{code}").get_json()["legal_moves"]
    r = move(white, code, "e2e4")
    assert r.status_code == 200
    state = r.get_json()
    assert state["turn"] == "black" and state["moves"] == ["e2e4"]
    seen_by_black = black.get(f"/api/game/{code}").get_json()
    assert seen_by_black["your_turn"] is True
    assert seen_by_black["version"] == state["version"]
    assert len(seen_by_black["legal_moves"]) == 20


def test_illegal_move(pvp):
    code, white, _ = pvp
    r = move(white, code, "e2e5")
    assert r.status_code == 400 and "Illegal" in r.get_json()["error"]
    assert white.post(f"/api/game/{code}/move", data="e2e4").status_code == 400   # not JSON
    assert white.get(f"/api/game/{code}").get_json()["moves"] == []


def test_wrong_turn_move(pvp):
    code, white, black = pvp
    assert move(black, code, "e7e5").status_code == 409
    assert move(white, code, "e2e4").status_code == 200
    assert move(white, code, "d2d4").status_code == 409
    assert move(black, code, "e7e5").status_code == 200


def test_checkmate_ends_game_and_is_archived(app, pvp):
    code, white, black = pvp
    for client, mv in zip([white, black] * 2, ["f2f3", "e7e5", "g2g4", "d8h4"]):
        assert move(client, code, mv).status_code == 200
    state = white.get(f"/api/game/{code}").get_json()
    assert state["status"] == "checkmate"
    assert state["winner"] == "black"
    assert state["result"] == "0-1"
    assert move(white, code, "e2e4").status_code == 409

    with open(os.path.join(app.config["DATA_DIR"], "games.json")) as f:
        archive = json.load(f)
    assert len(archive) == 1
    rec = archive[0]
    assert rec["result"] == "0-1" and rec["termination"] == "checkmate"
    assert rec["moves"] == ["f2f3", "e7e5", "g2g4", "d8h4"]
    assert {rec["white"], rec["black"]} == {"alice", "bob"}


# ------------------------------------------------------------------ vs AI

def test_ai_game_as_white(make_client):
    c = make_client("alice")
    code = game_code(c.post("/play/ai", data={"color": "white"}))
    state = c.get(f"/api/game/{code}").get_json()
    assert state["you"] == "white" and state["ready"] and state["your_turn"]
    state = move(c, code, "e2e4").get_json()
    assert len(state["moves"]) == 2              # the AI answered at once
    assert state["your_turn"] is True


def test_ai_game_as_black_ai_moves_first(make_client):
    c = make_client("alice")
    code = game_code(c.post("/play/ai", data={"color": "black"}))
    state = c.get(f"/api/game/{code}").get_json()
    assert state["you"] == "black"
    assert len(state["moves"]) == 1
    assert state["your_turn"] is True


def test_ai_game_cannot_be_joined(make_client):
    alice, bob = make_client("alice"), make_client("bob")
    code = game_code(alice.post("/play/ai", data={"color": "white"}))
    r = bob.post("/play/join", data={"code": code}, follow_redirects=True)
    assert b"against the computer" in r.data


def test_ai_games_are_not_archived(app, make_client):
    c = make_client("alice")
    code = game_code(c.post("/play/ai", data={"color": "white"}))
    for _ in range(200):                         # play random moves until it ends or we stop
        state = c.get(f"/api/game/{code}").get_json()
        if state["status"] != "ongoing":
            break
        assert move(c, code, state["legal_moves"][0]).status_code == 200
    assert not os.path.exists(os.path.join(app.config["DATA_DIR"], "games.json"))


# ------------------------------------------------------------------ pages / assets

def test_game_page_and_pieces(make_client):
    c = make_client("alice")
    code = game_code(c.post("/play/ai", data={"color": "black"}))
    page = c.get(f"/game/{code}")
    assert page.status_code == 200 and b"game.js" in page.data
    for piece_set in ("classic", "modern"):
        for piece in ("wK", "bp", "wp", "bN"):
            r = c.get(f"/pieces/{piece_set}/{piece}.png")
            assert r.status_code == 200 and r.mimetype == "image/png", (piece_set, piece)
            r.close()
    assert c.get("/pieces/classic/..%2Fmain.png").status_code == 404
    assert c.get("/pieces/classic/xx.png").status_code == 404
    assert c.get("/pieces/nope/wK.png").status_code == 404


def test_sounds_use_files_like_pygame(app, tmp_path):
    import sounds
    folder = tmp_path / "snd"
    folder.mkdir()
    (folder / "Move.ogg").write_bytes(b"x" * 200)
    (folder / "Capture.ogg").write_bytes(b"x" * 200)
    (folder / "GenericNotify.ogg").write_bytes(b"x" * 200)
    m = sounds.manifest(str(folder), lambda n: "/sounds/" + n)
    assert "check" not in m                         # files in use + no Check file: no check sound
    assert m["castle"]["builtin"] is False          # falls back to Move.ogg
    assert m["game_end"]["builtin"] is False        # GenericNotify.ogg
    assert sounds.find_file(str(folder), "draw")[0].endswith("GenericNotify.ogg")

    m = sounds.manifest(None, lambda n: "/sounds/" + n)
    assert set(m) == set(sounds.SOUND_FILES) and all(v["builtin"] for v in m.values())

    app.config["SOUND_DIR"] = None
    c = app.test_client()
    r = c.get("/sounds/check")
    assert r.status_code == 200 and r.mimetype == "audio/wav" and r.data[:4] == b"RIFF"
    assert c.get("/sounds/nope").status_code == 404
