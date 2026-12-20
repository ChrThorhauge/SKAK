# Engine tests

Checks that `Engine.py` still plays by the rules, and how fast it finds the moves.
Run them every time you change the engine, especially when you try to make it faster.

## Run the tests

```
cd engine_tests
..\web\.venv\Scripts\python -m pytest
```

Passed = good. Failed = something broke. Skipped = it did not run, so check the function name.

- **test_perft.py**: counts all legal moves a few moves deep, from six positions. The right numbers
  are known ([Perft Results](https://www.chessprogramming.org/Perft_Results)), so a wrong number means
  a move is missing, an illegal move got through, or undo is broken.
  Also checks checkmate, stalemate and in check.
- **test_attacks.py**: small positions for `is_square_attacked(r, c, by_color)`, one piece at a time.
  Also checks that it agrees with `in_check()`.

## Perft fails, which move is wrong?

```
python engine_tests/perft.py kiwipete 3
```

Run it from the main folder. It shows the count for each first move. Compare with Stockfish
(`position fen <fen>`, then `go perft 3`). Find the move with a different number, play it, and do the
same one move deeper. Keep going until you find the bad move.

## How fast is it?

```
python engine_tests/bench.py            # ms per get_valid_moves() and positions per second
python engine_tests/bench.py --profile  # also shows where the time goes
```

Run it before and after a change, on the same PC. If it says WRONG COUNT!, the speed does not matter,
fix the bug first.

## Note

The engine only makes queen promotions, the player picks the piece in `main.py`.
Perft counts all four, so `perft.py` turns each promotion into Q, R, B and N.
