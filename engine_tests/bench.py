"""Speed of the move generator. Run from the repo root:

    python engine_tests/bench.py            # timings
    python engine_tests/bench.py --profile  # plus where the time goes (cProfile)

Compare the numbers before and after a change to Engine.py
(and run the tests to check the change is still correct).
"""
import cProfile
import os
import pstats
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from perft import POSITIONS, load_fen, perft  # noqa: E402

BENCH_DEPTH = {"start": 3, "kiwipete": 3, "endgame": 4, "middlegame": 3}
CALLS = 300


def time_valid_moves(gs):
    """Milliseconds per get_valid_moves() call."""
    n = len(gs.get_valid_moves())
    t = time.perf_counter()
    for _ in range(CALLS):
        gs.get_valid_moves()
    return (time.perf_counter() - t) / CALLS * 1000, n


def main():
    print(f"{'position':<12}{'moves':>6}{'ms/call':>10}{'perft':>8}{'nodes':>10}{'seconds':>9}{'nodes/s':>10}")
    total_nodes = total_time = 0
    for name, depth in BENCH_DEPTH.items():
        fen, counts = POSITIONS[name]
        ms, n = time_valid_moves(load_fen(fen))
        t = time.perf_counter()
        nodes = perft(load_fen(fen), depth)
        el = time.perf_counter() - t
        total_nodes += nodes
        total_time += el
        flag = "" if nodes == counts[depth] else "  WRONG COUNT!"
        print(f"{name:<12}{n:>6}{ms:>10.3f}{depth:>8}{nodes:>10}{el:>9.2f}{nodes / el:>10.0f}{flag}")
    print(f"{'total':<36}{total_nodes:>10}{total_time:>9.2f}{total_nodes / total_time:>10.0f}")


def profile():
    gs = load_fen(POSITIONS["kiwipete"][0])
    pr = cProfile.Profile()
    pr.enable()
    perft(gs, 3)
    pr.disable()
    print("\nWhere the time goes (perft 3 on kiwipete), sorted by own time:")
    pstats.Stats(pr).sort_stats("tottime").print_stats(15)


if __name__ == "__main__":
    main()
    if "--profile" in sys.argv:
        profile()
