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

Everything is served by your PC: no CDN, no internet needed.

## The board

The game page copies the look and controls of your pygame UI (`vibecode_ui.py`):
- **Look:** same board and panel colours, highlights for the last move and the selected
  piece, dots and rings for legal moves, a red glow under a king in check, and the
  game-over card on the board.
- **Player strips:** above the board (your opponent) and below it (you): name, rating,
  captured pieces, material lead and, in PvP, the clock.
- **Panel:** the status pill, a move list in standard notation with the last move on a
  green chip, the chat and the key hints.
- **Controls:** press, drag and release, or click-click. Pressing and releasing an
  already-selected piece deselects it, like in `main.py`. The promotion column of Q/R/B/N
  opens on the promotion square.
- **Keys and sounds:** the pieces are always the classic set (`images_classic/`), **M**
  turns sound on and off, and the sounds are the same as in pygame.

The board flips for whoever plays black, and each player can only move their own pieces.
**Z (undo)** isn't available online. The legal moves, notation and game result all come from
your engine through `adapter.py`. `static/game.js` only draws them and sends moves.

**Sounds:** like in pygame, files in your `sounds/` folder (`Move.ogg`, `Capture.ogg`, ...)
are used when present. Otherwise the sounds are generated with the same formulas as in
`vibecode_ui.py`, ported to `web/sounds.py`. The browser downloads these files from your PC.
Your `.gitignore` notes that the Lichess sounds aren't free to redistribute, so if you'd
rather not hand them out, set `SOUND_DIR = None` in `config.py` to always use the generated
sounds. Browsers only play sound after you've clicked on the page once.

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
  en passant, plus standard notation, captured pieces and the check square.
- `tests/test_app.py` covers the endpoints: register/login/logout, admin bypass on and off,
  create/join, legal, illegal and wrong-turn moves, archiving, AI games, piece images and
  sounds.

## Clock (PvP)

Whoever creates the game picks the time limit in the menu: 3 or 10 minutes, each with or
without increment (`3+0`, `3+2`, `10+0` (default), `10+5`), or no clock. `3+2` means 3
minutes each, plus 2 seconds added after each of your moves. Change the list in
`TIME_CONTROLS` in `config.py`; the menu buttons follow it.

- The **server** keeps the time. The browsers only count down between polls, so reloading
  the page or a slow phone can't change anyone's time.
- The clock starts with **white's first move**, so nobody loses time waiting for a friend
  to join.
- Running out of time loses, unless the opponent has only a king left. Then it's a draw.
- The page shows tenths of a second under 10 s, and the clock turns red under 20 s.

## Spectating

The menu's **Live games** list shows every game that's still going and that a player
still has open. It reloads every 3 seconds.
- **Watch:** opens the game read-only. Spectators can't move, and the API refuses their
  moves with a 403.
- **Join:** a game that's still waiting for its second player.
- **Resume:** one of your own games.

A shared link to a game that's already full opens it for watching. On the join page,
**Just watch** lets you look at a game without taking the free seat. Spectators see the
board from white's side and can press **F** to flip it. Players see who's watching
("Watching: carol").

Who is watching is worked out from the page's normal once-a-second polls: anyone who polled
in the last 5 s counts. A game leaves the list when it ends, or after both players have
had it closed for 60 s.

## Colours and rematch

When you create a PvP game you pick **White**, **Black** or **Random**. Against the computer
you pick White or Black.
The friend who joins gets the other colour.

When a game ends, the players get a **Rematch** button on the game-over card. In PvP it
starts once both have pressed it ("alice wants a rematch" → **Accept rematch**). The
new game has the same clock and the **colours swapped**. Both players, and anyone watching,
move over to it automatically. Against the computer, **Play again** starts a new game at
once with you on the other colour.

## Ratings (Elo)

Every account starts at 1200 (`DEFAULT_RATING` in `config.py`). When a PvP game ends, by
checkmate, stalemate, repetition or time, both ratings are updated once with your
`update_elo` from `ELO.py` (K = 32):

```
white_score = 1 (White won) / 0.5 (draw) / 0 (Black won)
white, black = update_elo(white_rating, black_rating, white_score)
```

The new ratings are saved to `users.json` straight away, and the change is stored with the game in
`games.json`. On the game page the player cards then show it, e.g. `(1216 +16)`. Games against
the computer aren't rated, and neither are games abandoned before they end.

## Chat

In a PvP game, the two players can send short messages. Type in the box under your
player card and press Enter, or use the quick buttons (Good luck / Nice move / gg). The
message pops up as a speech bubble on your player card for 6 seconds.
- The chat opens once both players are seated, and closes 30 s after the game ends (time
  for a "gg").
- Spectators see the bubbles but can't write.
- Messages are at most 200 characters, and you can send one per second.
- Nothing is saved: messages only live in the server's memory, like the game itself.
- Messages are always shown as plain text, so nobody can slip HTML or scripts into someone
  else's page.

## Playing the computer

There's no clock against the computer. It gets about `AI_TIME_LIMIT` seconds per move
(1.5 by default, in `config.py`) and should answer within that. While it thinks, the
status pill says "Computer is thinking…".

`../models/Ingebot.py` is your own engine: `choose_move(game, time_limit)` calls
`find_best_move(gs, valid_moves, time_limit)`, which works directly on your `Game_state` and
`Move` objects. The server hands the AI a **copy** of the
game, so the search can make and undo moves freely, and players can still poll the real
game meanwhile. If your AI crashes, the error appears in the game's status pill and the
full traceback in the server window.

### Computer versions

The vs-computer form has an **Opponent** dropdown. Its entries come from `AI_VERSIONS` in
`config.py`, which maps a shown name to a module in `models/` (next to `Engine.py`) with `choose_move(game, time_limit)`:

```python
AI_VERSIONS = {"Ingebot": "Ingebot", "Random": "ai_random"}
DEFAULT_AI_VERSION = "Ingebot"
```

To keep an old version playable, copy `models/Ingebot.py` to e.g. `models/Ingebot_v1.py` and add `"v1": "Ingebot_v1"`.
The version is shown on the computer's player strip ("Computer (v1)") and in the Live games
list, and a rematch keeps the same version. Restart the server after adding one.

## AI vs AI (`arena.py`)

Plays two AIs against each other in the terminal, without the server:

```powershell
.venv\Scripts\python arena.py Ingebot ai_random             # your AI vs random moves
.venv\Scripts\python arena.py Ingebot Ingebot_v1 --games 20 --time 0.5
.venv\Scripts\python arena.py Ingebot Ingebot --games 50 --record selfplay.jsonl
```

- The two arguments are module names: any `.py` in `models/` with `choose_move(game, time_limit)`.
  To keep an old version, copy `Ingebot.py` to e.g. `Ingebot_v1.py` before changing it.
- Colours alternate every game. At the end it prints `+wins =draws -losses`, the score, the
  Elo difference that score suggests, and the average and slowest think time per move.
- An AI that crashes or plays an illegal move loses that game, and the error is printed.
- Games longer than `--max-plies` (300) half-moves count as a draw, since the engine has no
  50-move rule yet.
- `--record FILE.jsonl` appends one line per position, for training a network:
  `{"game", "ply", "fen", "move", "result"}`, where `result` is White's score in that game (1 / 0.5 / 0).
  `*.jsonl` files are gitignored.

## Files

| File | What it does |
|---|---|
| `adapter.py` | **The only bridge to `Engine.py`.** `new_game`, `legal_moves`, `make_move`, `to_dict` (+ `status`, `winner`, `turn`, `to_fen`, `captured`, standard notation). |
| `../models/Ingebot.py` | `choose_move(game, time_limit) -> str`: your own AI (see "Playing the computer"). |
| `../models/ai_random.py` | A random mover, the baseline opponent for `arena.py`. |
| `arena.py` | AI vs AI in the terminal: score table, think times, optional self-play records. |
| `app.py` | Flask routes (pages + JSON API) and the `python app.py [--dev]` entry point. |
| `game_store.py` | Games in memory: seats/colours, turn checks, the `Clock`, AI replies, archiving finished PvP games. |
| `storage.py` | `users.json` / `games.json`, written atomically (temp file + `os.replace`); applies `ELO.update_elo` after a game. |
| `ELO.py` | Your Elo formula (`expected`, `update_elo`). |
| `sounds.py` | Move sounds: your `sounds/` files, or the generated ones from `vibecode_ui.py`. |
| `config.py` | Settings: `DEV_ADMIN_BYPASS`, port, data folder, piece sets, sound folder, time controls, AI think time. |
| `templates/`, `static/` | HTML, CSS and `game.js` (the pygame-style board; polls every second). |
| `data/` | `users.json`, `games.json`, `secret_key`. These are gitignored and created on first use. |

### Data

- `data/users.json` stores each user's name, password hash (werkzeug, never plain text),
  `rating` (starts at 1200, updated after every finished PvP game) and creation time.
- `data/games.json` gets a record for each finished PvP game: `white`, `black`, `result`
  (`1-0` / `0-1` / `1/2-1/2`), `termination` (`checkmate` / `stalemate` / `repetition` /
  `timeout`), `time_control`, `ratings` (`{"white": [before, after], "black": [...]}`),
  `moves`, `started` and `ended`.
- `data/secret_key` signs the login cookies. It's generated on first run. Set the
  `SKAK_SECRET_KEY` environment variable to use your own key instead. Deleting the file logs
  everyone out.

### Good to know

- Running games live in memory, so restarting the server ends them. Finished PvP games are
  already saved in `games.json`.
- The pieces come from your `images_classic/` folder (read-only), set in `PIECE_SETS` in
  `config.py`. The web app always uses the first set listed there. Each browser remembers its
  own M (sound) choice.

### JSON API (used by `game.js`)

- `GET /api/game/<code>` returns the adapter's `to_dict` (`board`, `turn`, `status`, `san`,
  `history`, `captured`, `check_square`, ...) plus `players`, `ratings`, `you`, `your_turn`,
  `legal_moves` (only on your turn), `result`, `spectating`, `spectators`, `clock` (`white` / `black` in ms, `running`,
  `time_control`, or `null`), `flagged`, `rating_change` (set once a PvP game ends) and `version`. `status` can also be `timeout`.
- `POST /api/game/<code>/chat` with `{"text": "gg"}` sends a message (players only; `429` when
  too fast). The state has `chat` (messages from the last 10 s, with `age_ms`) and `chat_open`.
- `POST /api/game/<code>/rematch` asks for a rematch (players only, after the game). The
  state has `rematch`: `{"offered": ["white"], "code": null}`, and `code` is the new game
  once both agreed.
- `POST /api/game/<code>/move` with `{"move": "e2e4"}` returns the new state. Errors:
  `400` illegal move, `403` not your game, `409` not your turn / waiting for opponent /
  game over / time is up, `500` the computer's move failed (bug in the AI module).
