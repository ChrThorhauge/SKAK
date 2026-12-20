# SKAK arena

A window for testing the bots against each other: pick two bots, play a match, watch the
games while they're played, and keep the results to see how the versions improve over time.

```powershell
cd C:\Users\chris\SKAK
python arena_app/app.py
```

Use the same Python you use for `main.py`: it needs pygame and numpy.

## The window

**Board (left):** one of the games being played right now. When a game ends, its final
position stays up for a couple of seconds, then the board moves on to the next game still being
played. Use **← →** or click a game in the list to watch a different one.

**Match tab:**
- **Bot A / Bot B:** every `.py` file in `models/` that has a `choose_move(game, time_limit)`.
  A new file shows up the next time you start the window.
- **Games, Time per move, Games at once:** for a custom match.
- **Standard match:** 100 games at 1 s per move. Only standard matches get a saved bar
  picture and go into the evolution chart, so their results can be compared with each other.
- **While it runs:** wins / draws / losses for bot A, a live bar, how many games are left,
  the games being played, the finished games, and each bot's average and slowest move time.
  **Stop match** ends it early and keeps the games that finished.
- **When it's done:** the result bar, with the stronger bot on the left.

**Results tab:** the baseline selector, the evolution chart (see below), the latest standard
match, and a button that opens the results folder.

**Tab** switches between the two tabs.

## The rules of a match

The games are played by `web/arena.py`, the same code as the command-line arena:

- **Colours switch every game.** Bot A has white in games 1, 3, 5, ... and black in 2, 4, 6, ...
- **A crash or an illegal move loses** that game. The error is printed in the terminal.
- **After 300 half-moves the game is a draw.** The engine has no 50-move rule, so without
  this limit two bots could shuffle their pieces forever.
- **The time limit is passed to the bot,** like the web server does. The arena doesn't enforce
  it: a bot that ignores it simply takes longer. If a bot's slowest move goes over 110 % of
  the limit, its time is shown in red, so you can see it's not keeping to it. `Ingebot`
  searches to depth 2 at most, and stops earlier if the time runs out.
- **What bots print is hidden** (e.g. Ingebot2's line per depth). Errors still show.

## The bars

Green = wins, grey = draws, red = losses, from the point of view of the bot on the **left**.

- **Match bar:** the bot that scored more is on the left, so the bar is mostly green.
  Below it are the score in percent and an Elo estimate with a rough 95 % range,
  e.g. `about +120 Elo (likely +60 to +185)`.

  **With 100 games, that range is usually about ±60 Elo.** Two versions whose ranges
  overlap a lot may just be equally strong: the difference could be luck.
- **Evolution chart:** one row per standard match against the baseline (`Ingebot` at first),
  oldest at the top. Every row is from the **version's** point of view, so newer, stronger
  versions show more green further down.

## Changing the baseline

When the versions beat the baseline nearly every time, the chart can't show any more
progress: 95 % and 97 % look the same. Then choose a stronger baseline, e.g. `Ingebot2`, with
**< >** at the top of the **Results** tab.

- **Nothing is deleted.** The chart shows every finished standard match against the new
  baseline, including matches played before you switched. Switch back, and the old chart
  is there again.
- **The old baseline becomes the first row,** if you've played a standard match between the
  two. For example, `Ingebot` against `Ingebot2`, mostly red. So the new chart starts where the
  old one ended.
- **The choice is saved** in `results.json` (`"baseline"`), so it's still there when you
  start the window again. Bot B in a new match starts on the current baseline.
- **`evolution.png` always shows the current baseline.** Each baseline also gets its own file,
  `evolution_<baseline>.png`, so the charts from earlier baselines are kept.

From then on, the same rule as for `Ingebot.py` applies: **don't change the baseline's
file.** Make changes in a new copy.

## Results files

Everything is saved in `arena_app/results/`:

| File | What |
|---|---|
| `results.json` | Every match, custom ones too: wins, draws and losses, the settings, and the time used. The games themselves aren't saved. |
| `<date>_<A>_vs_<B>.png` | The bar of a standard match, saved when it finishes. |
| `evolution.png` | The evolution chart against the current baseline, updated after every standard match and when you switch baseline. |
| `evolution_<baseline>.png` | The same chart for each baseline you've used, so the old charts stay. |

Each match also saves a short fingerprint of each bot's `.py` file (`a_code`, `b_code`).
If you edit a bot and test it again, you can tell the two versions apart.

## Adding a new version

1. **Leave the baseline's file as it is** (`models/Ingebot.py` at first). It's what every
   version is measured against. If it changes, older and newer rows aren't comparable anymore.
   Rows played against an older version of the baseline's file get a `*` in the evolution
   chart.
2. Before you change a bot you've already tested, **copy it to a new file**, e.g.
   `Ingebot2.py` → `Ingebot3.py`, and make the changes in the copy.
3. Start the window, choose **Bot A = Ingebot3** and **Bot B = the baseline**, and click
   **Standard match**.
4. To check whether 3 beats 2 directly, play a match between them as well. It shows up in
   the latest-match bar, but not in the evolution chart, which only shows matches against the baseline.

## Games at once

Every game runs in its own process, on its own CPU core. The window doesn't freeze, and
several games play at once. The default is one game per physical core, minus one for the
window. On this PC that's 7, so a standard match takes roughly 15–20 minutes instead of 2 hours.

More games at once than there are cores makes every bot a bit slower, because they
share cores, so a bot reaches less depth in the same time. Both bots are slowed down equally, but
**use the same number of games at once for all standard matches**, so they stay comparable.
The number is saved with each match (`workers`).

## Settings

At the top of `arena_app/results.py`:

```python
BASELINE = "Ingebot"     # the first baseline (afterwards, switch it in the Results tab)
STANDARD_GAMES = 100     # the standard match format
STANDARD_TIME = 1.0      # seconds per move
MAX_PLIES = 300          # longer games are draws
```

If you change the standard format, matches from before the change no longer count as standard.

## Files

| File | What it does |
|---|---|
| `app.py` | The window (pygame). |
| `runner.py` | Starts the worker processes, plays the games through `web/arena.py`, and turns their messages into what the window shows. No pygame. |
| `results.py` | Saving and loading, scores, Elo, the evolution rows. No pygame. |
| `charts.py` | Draws the bars, both in the window and as PNG files. |

The command-line arena (`web/arena.py`) still works as before for quick runs without a window.

## Tests

The tests use the web app's virtual environment, which has pytest:

```powershell
cd C:\Users\chris\SKAK\arena_app
..\web\.venv\Scripts\python -m pytest
```
