# Engine tests

Checks that `Engine.py` follows the rules of chess, and measures how fast it generates moves.
Run the tests after every change to the engine, and especially after speed-ups.

## Run the tests

```
cd engine_tests
..\web\.venv\Scripts\python -m pytest
```

- **test_perft.py**: perft counts every legal move sequence to a fixed depth from six
  standard positions (start, kiwipete, endgame, promotions, tricky, middlegame). The correct
  counts are known ([chessprogramming.org/Perft_Results](https://www.chessprogramming.org/Perft_Results)),
  so a wrong count means a missing move, an illegal move allowed, or an undo that doesn't restore
  the position. It also checks the checkmate, stalemate and in-check flags.
- **test_attacks.py**: tests for `is_square_attacked(row, col, by_color)`. They are skipped until
  that method exists in `Game_state`.

## Find the wrong move when perft fails

```
python engine_tests/perft.py kiwipete 3
```

This prints the count below every first move ("divide"). Compare it with a known-good engine
(e.g. Stockfish: `position fen <fen>` then `go perft 3`), go into the move whose count differs,
and repeat one level deeper until you find the bad move.

## Measure speed

```
python engine_tests/bench.py            # ms per get_valid_moves() call and perft nodes/s
python engine_tests/bench.py --profile  # plus the functions that take the most time
```

Numbers depend on the PC, so compare before and after on the same machine.

Promotions: the engine only generates queen promotions (the player picks the piece in `main.py`).
Perft counts all four, so `perft.py` expands each promotion into Q, R, B and N.
