# SKAK web

A small Flask web app so friends on the same Wi-Fi can play the SKAK engine in the browser:
log in, then play **Player vs Player** (share a game code/link) or **Player vs AI**.

Everything in `web/` is separate from the engine. The **only** file that imports `Engine.py`
is `web/adapter.py`.

## First-time setup (PowerShell)

```powershell
cd C:\Users\chris\SKAK\web
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
```

(You can also run `.venv\Scripts\Activate.ps1` and then use plain `python`. If PowerShell blocks
the script, run the `.venv\Scripts\python` commands directly as shown here.)

## Start the server

```powershell
cd C:\Users\chris\SKAK\web
.venv\Scripts\python app.py
```

It listens on `0.0.0.0:5000` with debug **off**, so other devices on the network can connect.
Stop it with `Ctrl+C`.

For development on your own PC only, use:

```powershell
.venv\Scripts\python app.py --dev
```

That turns on Flask's debugger and auto-reload, and binds to `127.0.0.1`, so only this PC can
reach it. Never expose debug mode to the network: Flask's debugger lets anyone run code on your
machine.

## How friends connect

1. Find your PC's local IP. Run `ipconfig` and look under your **Wi-Fi** adapter for
   `IPv4 Address`, e.g. `192.168.0.229`. The server also prints it on startup
   (`Running on http://192.168.x.x:5000`).
2. Friends open **`http://<your-ip>:5000`** in a browser, e.g. `http://192.168.0.229:5000`.
   It's `http`, not `https`.
3. They create an account, then join your game with the 6-letter code, or you send them the
   link shown next to the board.

The board scripts (jQuery, chessboard.js) load from a CDN, so browsers need internet access.

### Windows firewall

The first time you start the server, Windows usually asks whether Python may communicate on
networks. Tick **Private networks** and click **Allow**.

If you missed the prompt, or friends get a timeout:

- Make sure your Wi-Fi is set to **Private**: Settings → Network & internet → Wi-Fi → (your
  network) → Network profile type → **Private network**.
- Allow Python: Windows Security → Firewall & network protection → *Allow an app through
  firewall* → *Change settings* → tick **Private** for every `python.exe` entry. If there's none,
  use *Allow another app…* and pick the `python.exe` you installed Python with.
- Or allow just port 5000 instead. In an **administrator** PowerShell, run:

  ```powershell
  New-NetFirewallRule -DisplayName "SKAK web (5000)" -Direction Inbound -Protocol TCP -LocalPort 5000 -Action Allow -Profile Private
  ```

  To remove it later: `Remove-NetFirewallRule -DisplayName "SKAK web (5000)"`.

## Switching off the admin (dev) login

The login page has an **Admin (dev) login** button that logs in as `admin` with no password.
To turn it off, edit `web/config.py`:

```python
DEV_ADMIN_BYPASS = False
```

Then restart the server. The button disappears and `/admin-login` returns 404. While it's on,
the server prints a warning on startup.

## Tests

```powershell
cd C:\Users\chris\SKAK\web
.venv\Scripts\python -m pytest
```

- `tests/test_adapter.py` covers the engine through the adapter: 20 moves at the start,
  changing turns, illegal moves, checkmate, stalemate, repetition, promotion, castling and
  en passant.
- `tests/test_app.py` covers the endpoints: register/login/logout, admin bypass on and off,
  create/join, legal, illegal and wrong-turn moves, archiving and AI games.

## Files

| File | What it does |
|---|---|
| `adapter.py` | **The only bridge to `Engine.py`.** `new_game`, `legal_moves`, `make_move`, `to_dict` (+ `status`, `winner`, `turn`, `to_fen`). |
| `ai.py` | `choose_move(game) -> str`. Plays a random legal move for now; see the docstring for plugging in your own search. |
| `app.py` | Flask routes (pages + JSON API) and the `python app.py [--dev]` entry point. |
| `game_store.py` | Games in memory: seats/colours, turn checks, AI replies, archiving finished PvP games. |
| `storage.py` | `users.json` / `games.json`, written atomically (temp file + `os.replace`). |
| `config.py` | Settings: `DEV_ADMIN_BYPASS`, port, data folder, piece-image folder. |
| `templates/`, `static/` | HTML, CSS and `game.js` (chessboard.js board, polls every second). |
| `data/` | `users.json`, `games.json`, `secret_key`. These are gitignored and created on first use. |

### Data

- `data/users.json` stores each user's name, password hash (werkzeug, never plain text),
  `rating` (default 1200, for Elo later) and creation time.
- `data/games.json` gets a record for each finished PvP game: `white`, `black`, `result`
  (`1-0` / `0-1` / `1/2-1/2`), `termination`, `moves`, `started` and `ended`. Ratings aren't
  updated yet.
- `data/secret_key` signs the login cookies. It's generated on first run. Set the
  `SKAK_SECRET_KEY` environment variable to use your own key instead. Deleting the file logs
  everyone out.

### Good to know

- Running games live in memory, so restarting the server ends them. Finished PvP games are
  already saved in `games.json`.
- Promotion always picks a queen in the browser. The server and adapter already accept
  `e7e8r`, `e7e8b` and `e7e8n`, so only a picker in `static/game.js` is missing.
- The pieces come from your `images_classic/` folder (read-only). Change `PIECE_IMAGES_DIR` in
  `config.py` to use `images/` instead.

### JSON API (used by `game.js`)

- `GET /api/game/<code>` returns the adapter's `to_dict` plus `players`, `you`, `your_turn`,
  `legal_moves` (only on your turn), `result` and `version`.
- `POST /api/game/<code>/move` with `{"move": "e2e4"}` returns the new state. Errors:
  `400` illegal move, `403` not your game, `409` not your turn / waiting for opponent /
  game over.
