"""
Flask web app for playing the SKAK engine in the browser.

    python app.py          # LAN mode: 0.0.0.0:5000, debug OFF  (friends can connect)
    python app.py --dev    # dev mode: 127.0.0.1:5000, debug ON (only this PC)
"""

import argparse
import os
import secrets
import socket
from datetime import timedelta
from functools import wraps
from urllib.parse import urlsplit

from flask import (Flask, Response, abort, flash, jsonify, redirect, render_template,
                   request, send_file, send_from_directory, session, url_for)

import config
import sounds
from game_store import AI_NAME, GameError, GameStore
from storage import GameArchive, UserError, UserStore

# piece names as in your images folders: wK, bQ, ..., wp, bp
PIECE_NAMES = {c + p for c in "wb" for p in ("K", "Q", "R", "B", "N", "p")}


LOCAL_HOSTS = {"127.0.0.1", "localhost", "::1", "[::1]"}


def lan_ip():
    """This PC's address on the local network, e.g. 192.168.0.229 (None if unknown).
    Connecting a UDP socket sends nothing; it only asks Windows which network
    interface it would use."""
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("10.255.255.255", 1))
        ip = s.getsockname()[0]
        return None if ip.startswith("127.") else ip
    except OSError:
        return None
    finally:
        s.close()


def load_secret_key(data_dir):
    """SKAK_SECRET_KEY env var, else data/secret_key (created on first run, gitignored)."""
    key = os.environ.get("SKAK_SECRET_KEY")
    if key:
        return key
    path = os.path.join(data_dir, "secret_key")
    if not os.path.exists(path):
        os.makedirs(data_dir, exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            f.write(secrets.token_hex(32))
    with open(path, encoding="utf-8") as f:
        return f.read().strip()


def create_app(overrides=None):
    app = Flask(__name__)
    app.config.update(
        DATA_DIR=config.DATA_DIR,
        DEV_ADMIN_BYPASS=config.DEV_ADMIN_BYPASS,
        ADMIN_USERNAME=config.ADMIN_USERNAME,
        PIECE_SETS=config.PIECE_SETS,
        SOUND_DIR=config.SOUND_DIR,
        SHARE_HOST=config.SHARE_HOST,
        POLL_INTERVAL_MS=config.POLL_INTERVAL_MS,
        TIME_CONTROLS=config.TIME_CONTROLS,
        DEFAULT_TIME_CONTROL=config.DEFAULT_TIME_CONTROL,
        AI_TIME_LIMIT=config.AI_TIME_LIMIT,
        AI_VERSIONS=config.AI_VERSIONS,
        DEFAULT_AI_VERSION=config.DEFAULT_AI_VERSION,
        SESSION_COOKIE_SAMESITE="Lax",
        SESSION_COOKIE_HTTPONLY=True,
        PERMANENT_SESSION_LIFETIME=timedelta(days=30),
    )
    if overrides:
        app.config.update(overrides)
    if not app.config.get("SECRET_KEY"):
        app.config["SECRET_KEY"] = load_secret_key(app.config["DATA_DIR"])

    data_dir = app.config["DATA_DIR"]
    users = UserStore(os.path.join(data_dir, "users.json"), config.DEFAULT_RATING)
    games = GameStore(GameArchive(os.path.join(data_dir, "games.json")),
                      ai_time_limit=app.config["AI_TIME_LIMIT"],
                      ai_versions=app.config["AI_VERSIONS"],
                      default_ai_version=app.config["DEFAULT_AI_VERSION"],
                      ratings=users)              # finished PvP games update Elo
    app.extensions["skak_users"] = users
    app.extensions["skak_games"] = games

    # ------------------------------------------------------------ helpers

    def current_user():
        name = session.get("user")
        if name and users.get(name):
            return users.get(name)["username"]
        return None

    def rating_of(name, mode=None):
        if not name or (mode == "ai" and name == AI_NAME):
            return None                       # the computer has no rating
        user = users.get(name)
        return user["rating"] if user else None

    def game_json(code):
        """The game for the logged-in user, plus everyone's rating."""
        state = games.snapshot(code, current_user())
        state["ratings"] = {c: rating_of(n, state["mode"]) for c, n in state["players"].items()}
        return jsonify(state)

    def log_in(username):
        session.clear()
        session.permanent = True
        session["user"] = username

    def login_required(view):
        @wraps(view)
        def wrapper(*args, **kwargs):
            if current_user() is None:
                if request.path.startswith("/api/"):
                    return jsonify(error="Not logged in."), 401
                return redirect(url_for("login", next=request.path))
            return view(*args, **kwargs)
        return wrapper

    def share_url(code):
        """Game link for friends. If you opened the site as 127.0.0.1/localhost
        (only works on your PC), use this PC's LAN address instead."""
        path = url_for("game_page", code=code)
        here = urlsplit(request.host_url)
        if here.hostname in LOCAL_HOSTS:
            ip = app.config["SHARE_HOST"] or lan_ip()
            if ip:
                return f"http://{ip}" + (f":{here.port}" if here.port else "") + path
        return request.host_url.rstrip("/") + path

    def safe_next():
        """Where to go after logging in (e.g. a shared game link). Only paths
        on this site are accepted, so the link can't send people elsewhere."""
        target = request.values.get("next", "")
        if target.startswith("/") and not target.startswith("//") and "\\" not in target:
            return target
        return None

    def after_login():
        return redirect(safe_next() or url_for("menu"))

    @app.context_processor
    def inject_globals():
        user = current_user()
        return {"user": user, "user_rating": rating_of(user),
                "admin_bypass": app.config["DEV_ADMIN_BYPASS"], "next_url": safe_next(),
                "rating_of": rating_of}

    @app.errorhandler(GameError)
    def handle_game_error(err):
        if request.path.startswith("/api/"):
            return jsonify(error=err.message), err.http_status
        flash(err.message, "error")
        return redirect(url_for("menu"))

    # ------------------------------------------------------------ auth

    @app.get("/")
    def index():
        return redirect(url_for("menu" if current_user() else "login"))

    @app.route("/login", methods=["GET", "POST"])
    def login():
        if request.method == "POST":
            user = users.verify(request.form.get("username"), request.form.get("password"))
            if user is None:
                flash("Wrong username or password.", "error")
                return render_template("login.html", tab="login"), 401
            log_in(user["username"])
            return after_login()
        if current_user():
            return after_login()
        return render_template("login.html", tab="login")

    @app.post("/register")
    def register():
        password = request.form.get("password", "")
        if password != request.form.get("password2", ""):
            flash("The passwords don't match.", "error")
            return render_template("login.html", tab="register"), 400
        try:
            user = users.create(request.form.get("username"), password)
        except UserError as e:
            flash(str(e), "error")
            return render_template("login.html", tab="register"), 400
        log_in(user["username"])
        return after_login()

    @app.post("/admin-login")
    def admin_login():
        if not app.config["DEV_ADMIN_BYPASS"]:
            abort(404)
        admin = users.ensure_passwordless(app.config["ADMIN_USERNAME"])
        log_in(admin["username"])
        return after_login()

    @app.post("/logout")
    def logout():
        session.clear()
        return redirect(url_for("login"))

    # ------------------------------------------------------------ menu / lobby

    def live_games():
        """Rows for the menu's "Live games" list."""
        me = current_user()
        rows = []
        for g in games.live_games():
            if g.color_of(me):
                action, url = "Resume", url_for("game_page", code=g.code)
            elif g.open_seat:
                action, url = "Join", url_for("game_page", code=g.code)
            else:
                action, url = "Watch", url_for("game_page", code=g.code)
            rows.append({
                "code": g.code, "action": action, "url": url, "mode": g.mode,
                "players": {c: (n, rating_of(n, g.mode)) for c, n in g.players.items()},
                "time_control": g.time_control, "moves": len(g.game.moves),
                "ai_version": g.ai_version,
            })
        return rows

    @app.get("/menu")
    @login_required
    def menu():
        return render_template("menu.html", time_controls=app.config["TIME_CONTROLS"],
                               default_time_control=app.config["DEFAULT_TIME_CONTROL"],
                               ai_versions=list(app.config["AI_VERSIONS"]),
                               default_ai_version=app.config["DEFAULT_AI_VERSION"],
                               live=live_games())

    @app.get("/menu/live")
    @login_required
    def menu_live():
        """Just the "Live games" list; the menu page reloads it every few seconds."""
        return render_template("_live_games.html", live=live_games())

    @app.post("/play/pvp")
    @login_required
    def new_pvp():
        choice = request.form.get("time_control", app.config["DEFAULT_TIME_CONTROL"])
        if choice != "none" and choice not in app.config["TIME_CONTROLS"]:
            raise GameError("Pick a time control from the list.")
        game = games.create_pvp(current_user(), None if choice == "none" else choice,
                                request.form.get("color", "random"))
        return redirect(url_for("game_page", code=game.code))

    @app.post("/play/join")
    @login_required
    def join():
        game = games.join(request.form.get("code", ""), current_user())
        return redirect(url_for("game_page", code=game.code))

    @app.post("/play/ai")
    @login_required
    def new_ai():
        game = games.create_ai(current_user(), request.form.get("color"),
                               request.form.get("ai_version"))
        return redirect(url_for("game_page", code=game.code))

    @app.get("/game/<code>")
    @login_required
    def game_page(code):
        game = games.require(code)
        watch = request.args.get("watch") == "1"
        if game.color_of(current_user()) is None and game.open_seat and not watch:
            return render_template("join.html", game=game)   # share link -> join or watch
        return render_template(
            "game.html", game=game, poll_ms=app.config["POLL_INTERVAL_MS"],
            share_url=share_url(game.code),
            piece_sets=list(app.config["PIECE_SETS"]),
            sound_manifest=sounds.manifest(app.config["SOUND_DIR"],
                                           lambda n: url_for("sound", name=n)))

    # ------------------------------------------------------------ JSON API

    @app.get("/api/game/<code>")
    @login_required
    def api_state(code):
        return game_json(code)

    @app.post("/api/game/<code>/move")
    @login_required
    def api_move(code):
        data = request.get_json(silent=True) or {}
        move = data.get("move")
        if not isinstance(move, str) or not move:
            return jsonify(error="Send JSON like {\"move\": \"e2e4\"}."), 400
        games.move(code, current_user(), move)
        return game_json(code)

    @app.post("/api/game/<code>/chat")
    @login_required
    def api_chat(code):
        data = request.get_json(silent=True) or {}
        text = data.get("text")
        if not isinstance(text, str):
            return jsonify(error="Send JSON like {\"text\": \"good luck\"}."), 400
        games.send_chat(code, current_user(), text)
        return game_json(code)

    @app.post("/api/game/<code>/resign")
    @login_required
    def api_resign(code):
        games.resign(code, current_user())
        return game_json(code)

    @app.post("/api/game/<code>/rematch")
    @login_required
    def api_rematch(code):
        games.rematch(code, current_user())
        return game_json(code)

    # ------------------------------------------------------------ pieces + sounds

    @app.get("/pieces/<piece_set>/<piece>.png")
    def piece_image(piece_set, piece):
        folder = app.config["PIECE_SETS"].get(piece_set)
        if folder is None or piece not in PIECE_NAMES:
            abort(404)
        response = send_from_directory(folder, piece + ".png")
        response.cache_control.max_age = 86400
        return response

    @app.get("/sounds/<name>")
    def sound(name):
        if name not in sounds.SOUND_FILES:
            abort(404)
        found = sounds.find_file(app.config["SOUND_DIR"], name)
        if found:
            response = send_file(found[0], mimetype=found[1])
        else:
            response = Response(sounds.generated_wav(name), mimetype="audio/wav")
        response.cache_control.max_age = 3600
        return response

    return app


def main():
    parser = argparse.ArgumentParser(description="SKAK web server")
    parser.add_argument("--dev", action="store_true",
                        help="debug mode, only reachable from this PC (127.0.0.1)")
    parser.add_argument("--port", type=int, default=config.PORT)
    args = parser.parse_args()

    app = create_app()
    if args.dev:
        # Flask's debugger lets anyone who can reach it run code -> localhost only.
        app.run(host="127.0.0.1", port=args.port, debug=True)
    else:
        if config.DEV_ADMIN_BYPASS:
            print(" * WARNING: DEV_ADMIN_BYPASS is on (web/config.py): anyone on the "
                  "network can log in as admin.")
        app.run(host=config.HOST, port=args.port, debug=False, threaded=True)


if __name__ == "__main__":
    main()
