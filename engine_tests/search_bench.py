"""How deep and how fast a bot searches. Run from the repo root:

    python engine_tests/search_bench.py Ingebot3                 # 1 s per position: depth reached
    python engine_tests/search_bench.py Ingebot3 --depth 4       # fixed depth: nodes + time
    python engine_tests/search_bench.py Ingebot2 Ingebot3 --depth 4   # compare versions
    python engine_tests/search_bench.py Ingebot3 --depth 4 --profile  # + where the time goes

Two ways to measure:

  --time T   Every position gets T seconds, like a game. Shows the depth reached:
             what you play with, but it jumps in whole plies, so small speedups don't show.
  --depth N  Every position is searched to depth N, no time limit. Shows nodes and time:
             the better number while working on the search.
               * fewer nodes  = better pruning / move ordering
               * more nodes/s = cheaper nodes (move generation, eval, make/undo)
             Pure alpha-beta and move-ordering changes must not change the score at a
             fixed depth: a different score means a bug (or a pruning trick, like
             null move or LMR, which is allowed to change it).

Nothing in models/ has to change. The bench only uses what the bots already have:
  find_best_move(gs, valid_moves, time_limit)   the search
  MAX_DEPTH                                     set to N for --depth N
  search_root(gs, moves, depth, ...)            depth / score per iteration (optional)
  negamax / quiescence / minimax                counted as nodes (whichever exist)
Recursive calls go through the module's globals, so wrapping them counts every node.
A node function with another name isn't counted: add it to NODE_FUNCTIONS.

random is seeded per position, so runs are repeatable (Ingebot3 shuffles moves).
"""
import argparse
import contextlib
import cProfile
import importlib
import io
import os
import pstats
import random
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for path in (HERE, ROOT, os.path.join(ROOT, "models"), os.path.join(ROOT, "web")):
    if path not in sys.path:
        sys.path.insert(0, path)

from perft import POSITIONS as PERFT_POSITIONS, load_fen  # noqa: E402

# Openings, middlegames, tactics and endgames. Keep the list fixed once you have numbers
# to compare with, or old and new runs stop being comparable.
POSITIONS = {
    "start": PERFT_POSITIONS["start"][0],
    "italian": "r1bqkb1r/pppp1ppp/2n2n2/4p3/2B1P3/5N2/PPPP1PPP/RNBQK2R w KQkq -",
    "middlegame": PERFT_POSITIONS["middlegame"][0],
    "kiwipete": PERFT_POSITIONS["kiwipete"][0],
    "tricky": PERFT_POSITIONS["tricky"][0],
    "promotions": PERFT_POSITIONS["promotions"][0],
    "endgame": PERFT_POSITIONS["endgame"][0],
    "KQ vs K": "8/8/8/4k3/8/8/8/4K2Q w - -",
}

# name -> counted as. Main search nodes and quiescence nodes are shown apart.
NODE_FUNCTIONS = {"negamax": "main", "minimax": "main", "alphabeta": "main", "pvs": "main",
                  "quiescence": "qs", "qsearch": "qs"}


class Instrumented:
    """Wraps a bot module's search functions to count nodes and record iterations."""

    def __init__(self, module):
        self.module = module
        self.counts = {"main": 0, "qs": 0}
        self.iterations = []          # (depth, finished, score)
        self._originals = {}

    def __enter__(self):
        for name, kind in NODE_FUNCTIONS.items():
            fn = getattr(self.module, name, None)
            if callable(fn):
                self._originals[name] = fn
                setattr(self.module, name, self._counter(fn, kind))
        root = getattr(self.module, "search_root", None)
        if callable(root):
            self._originals["search_root"] = root
            setattr(self.module, "search_root", self._root(root))
        return self

    def __exit__(self, *exc):
        for name, fn in self._originals.items():
            setattr(self.module, name, fn)

    def _counter(self, fn, kind):
        counts = self.counts

        def counted(*args, **kwargs):
            counts[kind] += 1
            return fn(*args, **kwargs)
        return counted

    def _root(self, fn):
        def recorded(*args, **kwargs):
            depth = args[2] if len(args) > 2 else kwargs.get("depth")
            try:
                result = fn(*args, **kwargs)
            except BaseException:
                self.iterations.append((depth, False, None))     # ran out of time inside it
                raise
            if isinstance(result, tuple) and len(result) >= 3:   # (move, score, finished)
                self.iterations.append((depth, bool(result[2]), result[1]))
            else:                                                # just a move (Ingebot)
                self.iterations.append((depth, True, None))
            return result
        return recorded

    def reset(self):
        self.counts["main"] = self.counts["qs"] = 0
        self.iterations = []


def load_bot(name):
    module = importlib.import_module(name)
    if not callable(getattr(module, "find_best_move", None)):
        raise SystemExit(f"{name}.py has no find_best_move(gs, valid_moves, time_limit)")
    return module


def move_name(move):
    if move is None:
        return "-"
    s = move.get_chess_notation()
    return s + move.promotion_choice.lower() if move.is_pawn_promotion else s


def format_score(score, module):
    if score is None:
        return ""
    mate = getattr(module, "CHECKMATE", None)
    if mate and abs(score) >= mate:
        return "mate" if score > 0 else "-mate"
    return f"{score:.0f}"


def run_position(bot, inst, fen, depth, time_limit, verbose):
    """Searches one position. Returns a dict with nodes, seconds, depth, move, score."""
    gs = load_fen(fen)
    moves = gs.get_valid_moves()
    random.seed(0)
    inst.reset()
    out = io.StringIO()
    old_depth = getattr(bot, "MAX_DEPTH", None)
    if depth is not None:
        bot.MAX_DEPTH = depth
    try:
        with contextlib.redirect_stdout(sys.stdout if verbose else out):
            t = time.perf_counter()
            move = bot.find_best_move(gs, moves, 10**6 if depth is not None else time_limit)
            seconds = time.perf_counter() - t
    finally:
        if old_depth is not None:
            bot.MAX_DEPTH = old_depth
    done = [it for it in inst.iterations if it[1]]
    return {"main": inst.counts["main"], "qs": inst.counts["qs"], "seconds": seconds,
            "depth": done[-1][0] if done else 0, "score": done[-1][2] if done else None,
            "move": move_name(move)}


def bench(name, positions, depth, time_limit, verbose):
    bot = load_bot(name)
    mode = f"depth {depth}" if depth is not None else f"{time_limit:g} s per position"
    print(f"\n{name}  ({mode})")
    print(f"{'position':<12}{'depth':>6}{'move':>7}{'score':>8}{'nodes':>10}{'qs %':>6}"
          f"{'seconds':>9}{'nodes/s':>9}")
    rows = []
    with Instrumented(bot) as inst:
        if not inst._originals.keys() & NODE_FUNCTIONS.keys():
            print("  (no negamax / quiescence / minimax found: nodes are not counted)")
        for pos_name, fen in positions.items():
            r = run_position(bot, inst, fen, depth, time_limit, verbose)
            nodes = r["main"] + r["qs"]
            r["position"] = pos_name
            rows.append(r)
            print(f"{pos_name:<12}{r['depth']:>6}{r['move']:>7}{format_score(r['score'], bot):>8}"
                  f"{nodes:>10}{100 * r['qs'] / max(nodes, 1):>6.0f}"
                  f"{r['seconds']:>9.2f}{nodes / max(r['seconds'], 1e-9):>9.0f}")
    nodes = sum(r["main"] + r["qs"] for r in rows)
    seconds = sum(r["seconds"] for r in rows)
    avg_depth = sum(r["depth"] for r in rows) / len(rows)
    print(f"{'total':<12}{avg_depth:>6.1f}{'':>15}{nodes:>10}"
          f"{100 * sum(r['qs'] for r in rows) / max(nodes, 1):>6.0f}"
          f"{seconds:>9.2f}{nodes / max(seconds, 1e-9):>9.0f}")
    return {"name": name, "nodes": nodes, "seconds": seconds, "depth": avg_depth, "rows": rows}


def compare(results, fixed_depth):
    base = results[0]
    print(f"\nCompared with {base['name']}:")
    for r in results[1:]:
        if fixed_depth:
            print(f"  {r['name']}: {r['nodes'] / max(base['nodes'], 1):.2f}x the nodes, "
                  f"{r['seconds'] / max(base['seconds'], 1e-9):.2f}x the time, "
                  f"{(r['nodes'] / r['seconds']) / max(base['nodes'] / base['seconds'], 1e-9):.2f}x "
                  f"the nodes/s")
            diff = [a["position"] for a, b in zip(base["rows"], r["rows"])
                    if a["score"] is not None and b["score"] is not None and a["score"] != b["score"]]
            if diff:
                print(f"    different score in: {', '.join(diff)} "
                      f"(fine if the eval or pruning changed, a bug if only move ordering did)")
        else:
            print(f"  {r['name']}: average depth {r['depth']:.1f} vs {base['depth']:.1f}")


def profile(name, positions, depth, time_limit):
    bot = load_bot(name)
    pr = cProfile.Profile()
    with Instrumented(bot) as inst:
        pr.enable()
        for fen in positions.values():
            run_position(bot, inst, fen, depth, time_limit, False)
        pr.disable()
    print(f"\nWhere {name}'s time goes, sorted by own time (the 'counted' lines are the bench):")
    pstats.Stats(pr).sort_stats("tottime").print_stats(20)


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("bots", nargs="+", help="module names in models/, e.g. Ingebot3")
    parser.add_argument("--depth", type=int, help="search every position to this depth")
    parser.add_argument("--time", type=float, default=1.0, help="seconds per position (default 1)")
    parser.add_argument("--positions", help="comma-separated subset, e.g. start,kiwipete")
    parser.add_argument("--profile", action="store_true", help="cProfile the first bot afterwards")
    parser.add_argument("-v", "--verbose", action="store_true", help="show the bots' own prints")
    args = parser.parse_args()

    positions = POSITIONS
    if args.positions:
        wanted = [p.strip() for p in args.positions.split(",")]
        unknown = [p for p in wanted if p not in POSITIONS]
        if unknown:
            raise SystemExit(f"unknown position(s): {', '.join(unknown)}. "
                             f"Known: {', '.join(POSITIONS)}")
        positions = {p: POSITIONS[p] for p in wanted}

    results = [bench(b, positions, args.depth, args.time, args.verbose) for b in args.bots]
    if len(results) > 1:
        compare(results, args.depth is not None)
    if args.profile:
        profile(args.bots[0], positions, args.depth, args.time)


if __name__ == "__main__":
    main()
