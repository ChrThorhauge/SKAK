#PHASE I
# 50 move rule, maybe insufficient material. 


## PHASE II##
# picture?

# not undo but just see the latest moves wiht arrow, througgout the whole project 
#obs på om det ændrer min engine,py??????

 






## ENGINE: FASTER + STRONGER (goal: depth 5, or equal strength, in max 1 s per move)
# Measured 2026-12-10: ~1,000 nodes/s, depth 4 = 2.6-9.9 s, depth 5 = 10-64 s (12k-75k nodes).
# 97% of the time is get_valid_moves -> is_legal -> check_checker (6.5M Move objects per search,
# ~95% thrown away). score_board is only ~1%. (Re-measure with cProfile on find_best_move at depth 4.)


# [ ] Iterative deepening with time limit (1 s): depth 1, 2, 3... keep best move of last finished depth,
#     search previous best move first. Use the OutOfTime class + check the clock every N nodes.
#     NB: at today's speed it only reaches depth 2-3 in 1 s -> do the speed fixes (stage 2 A+B) first.
# [ ] Transposition table (+ Zobrist hashing later). Can start with gs.position_log[-1] (position_key) as key.
#     Store EXACT / LOWER / UPPER bound + depth, only use entries with stored depth >= depth.
#     Mate scores need ply adjustment. Repetition is not part of the key. Clear or cap the table.
# [ ] PyPy: probably 3-8x faster, not tested yet. Remove unused "import numpy" from Engine.py.
#     Run the web server on PyPy (Flask is fine), desktop pygame can stay on normal Python.
#     numpy (web/sounds.py) and pygame on PyPy may be a hassle. JIT is slow for the first moves.
# [ ] Quiescence search: at depth 0 keep searching captures (+ promotions) until quiet, with stand-pat.
#     Biggest strength gain (fixes horizon blunders), but 1.5-3x more nodes -> after the speed fixes.
#     Careful with positions in check (no stand-pat), en passant and promotions.



# [ ] B. check_checker -> square_attacked(row, col, by_color) that scans the board directly
#        (no Move objects, stop at first attacker). ~2-3x on top of A. Verify with perft tests.
# [ ] C. Lighter make/undo in is_legal (skip position_key + castle rights log). ~10-15%.
# [ ] D. Killer moves / history heuristic for quiet moves. ~20-40% fewer nodes.
#        (checks-first ordering tested: only ~10% faster)
# [ ] E. Mate distance: return -CHECKMATE + ply (or - depth) so faster mates score higher,
#        and keep INFINITY bigger than CHECKMATE. Fixes "won't finish 2 rooks vs king".
# [ ] F. Richer evaluation (piece-square tables) - eval is only 1% of the time, so it's almost free.
#     Skip for now: integers instead of strings (lots of work, small gain).

### Suggested order
# A -> B (+ perft) -> iterative deepening -> quiescence -> TT + killers -> PyPy (measure anytime). E fits anywhere.


## known errors:
# 
#
#