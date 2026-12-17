"""Plays a match in background worker processes and keeps track of it.

No pygame in here: the workers start quickly and this can be tested without
a window. The games themselves are played by web/arena.py (the same rules as
the command-line arena: colours alternate, a crash or illegal move loses,
MAX_PLIES half-moves is a draw).

    run = MatchRun("Ingebot2", "Ingebot", games=100, time_limit=1.0, workers=6)
    state = MatchState(run.record)
    every frame:  for event in run.poll(): state.apply(event)

Each worker is its own process, so a bot that thinks for a second only uses
its own CPU core: the window keeps running and several games play at once.
"""

import contextlib
import io
import multiprocessing as mp
import os
import queue
import sys
import time
import traceback

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
WEB_DIR = os.path.join(ROOT, "web")
if WEB_DIR not in sys.path:
    sys.path.insert(0, WEB_DIR)          # adapter.py (puts Engine.py and models/ on the path) + arena.py

import adapter  # noqa: E402
import arena    # noqa: E402

import results  # noqa: E402


def default_workers():
    """Parallel games: about one per physical core, minus one for the window.
    More than that and the bots get slower (both of them, but still)."""
    return max(1, (os.cpu_count() or 2) // 2 - 1)


class QuietPlayer(arena.Player):
    """arena.Player that hides what the bot prints (e.g. Ingebot2's line per
    depth), which would flood the terminal over 100 games. Errors still show."""

    def move(self, game, time_limit):
        with contextlib.redirect_stdout(io.StringIO()):
            return super().move(game, time_limit)


def _think(times):
    return {"total": sum(times), "moves": len(times), "max": max(times, default=0.0)}


def play_one(index, a, b, time_limit, max_plies=results.MAX_PLIES, on_move=None):
    """Game number `index` of the match: "a" has white in even games, black in
    odd ones. Returns the game record that results.add_game() counts."""
    white, black = (a, b) if index % 2 == 0 else (b, a)
    marks = {"a": len(a.think_times), "b": len(b.think_times)}
    winner, how, positions = arena.play_game(white, black, time_limit, max_plies, on_move=on_move)
    a_color = "white" if white is a else "black"
    a_score = 0.5 if winner is None else (1 if winner == a_color else 0)
    return {
        "index": index, "white": white.name, "black": black.name, "a_color": a_color,
        "winner": winner, "how": how, "plies": len(positions), "a_score": a_score,
        "moves": [move for _, move in positions],
        "think": {"a": _think(a.think_times[marks["a"]:]), "b": _think(b.think_times[marks["b"]:])},
    }


def worker(name_a, name_b, time_limit, max_plies, tasks, events):
    """Runs in its own process: takes game numbers from `tasks` until it gets
    None, and reports ("start" | "move" | "end" | "error", index, data)."""
    try:
        a, b = QuietPlayer(name_a), QuietPlayer(name_b)       # two players even for X vs X
    except BaseException as e:                                 # no choose_move, import error, ...
        events.put(("error", None, f"Could not load the bots: {e}"))
        return
    while True:
        index = tasks.get()
        if index is None:
            return
        white, black = (name_a, name_b) if index % 2 == 0 else (name_b, name_a)
        events.put(("start", index, {"white": white, "black": black}))
        try:
            record = play_one(index, a, b, time_limit, max_plies,
                              on_move=lambda color, move: events.put(("move", index, move)))
        except Exception:                                      # a bug outside the bots
            events.put(("error", index, traceback.format_exc()))
            continue
        events.put(("end", index, record))


class MatchRun:
    """The worker processes of one match. Call poll() often and stop() at the end."""

    def __init__(self, name_a, name_b, games, time_limit, workers, max_plies=results.MAX_PLIES):
        workers = max(1, min(workers, games))
        self.record = results.new_match(name_a, name_b, games, time_limit, workers, max_plies)
        ctx = mp.get_context("spawn")            # what Windows always uses; same on every OS
        self.tasks, self.events = ctx.Queue(), ctx.Queue()
        for i in range(games):
            self.tasks.put(i)
        for _ in range(workers):
            self.tasks.put(None)                 # one "stop" per worker
        self.procs = [ctx.Process(target=worker, daemon=True,
                                  args=(name_a, name_b, time_limit, max_plies, self.tasks, self.events))
                      for _ in range(workers)]
        for proc in self.procs:
            proc.start()
        self.started = time.monotonic()

    def poll(self, budget=0.03):
        """Events that arrived since the last call (at most `budget` seconds of
        them, so a flood of fast moves can't freeze the window)."""
        out, end = [], time.monotonic() + budget
        while time.monotonic() < end:
            try:
                out.append(self.events.get_nowait())
            except queue.Empty:
                break
        return out

    def workers_alive(self):
        return any(proc.is_alive() for proc in self.procs)

    def stop(self):
        """Ends the match now. Games still being played are dropped."""
        for proc in self.procs:
            if proc.is_alive():
                proc.terminate()
        for proc in self.procs:
            proc.join(timeout=2)
        for q in (self.tasks, self.events):
            q.cancel_join_thread()       # don't hang on exit over game numbers nobody will read


class LiveGame:
    """One game as the window sees it: replayed move by move from the events."""

    def __init__(self, index, white, black):
        self.index, self.white, self.black = index, white, black
        self.game = adapter.new_game()
        self.record = None              # set when the game is over
        self.ended_at = None

    @property
    def finished(self):
        return self.record is not None


class MatchState:
    """Everything the window shows about a match, built from the worker events."""

    def __init__(self, record):
        self.record = record
        self.games = {}                 # index -> LiveGame (running and finished)
        self.errors = []

    def apply(self, event, now=None):
        kind, index, data = event
        if kind == "start":
            self.games[index] = LiveGame(index, data["white"], data["black"])
        elif kind == "move":
            adapter.make_move(self.games[index].game, data)
        elif kind == "end":
            live = self.games.get(index)
            if live is None:            # missed the start: build it from the record
                live = self.games[index] = LiveGame(index, data["white"], data["black"])
                for move in data["moves"]:
                    adapter.make_move(live.game, move)
            live.record, live.ended_at = data, now if now is not None else time.monotonic()
            results.add_game(self.record, data)
            if self.played >= self.record["games_planned"]:
                self.record["complete"] = True
        elif kind == "error":
            self.errors.append(data)

    @property
    def played(self):
        return results.games_played(self.record)

    @property
    def done(self):
        return self.record["complete"]

    def running(self):
        return sorted((g for g in self.games.values() if not g.finished), key=lambda g: g.index)

    def finished(self):
        """Finished games, the most recent first."""
        return sorted((g for g in self.games.values() if g.finished),
                      key=lambda g: g.ended_at, reverse=True)
