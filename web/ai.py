"""
The computer opponent for "Player vs AI".

The server calls exactly one function:

    choose_move(game) -> str        e.g. "e2e4" or "e7e8q"

`game` is the adapter's Game handle. The returned string MUST be one of
adapter.legal_moves(game); the server checks it and plays it. That is the
whole contract, so you can swap the body for anything you like.

Right now it just picks a random legal move.

------------------------------------------------------------------------------
Replacing it with your own search (PHASE III in TODO.py)
------------------------------------------------------------------------------
Write your search in your own engine code, working on Engine.Game_state and
returning an Engine.Move, e.g. in a new file next to Engine.py:

    def find_best_move(gs, valid_moves): ...  -> Engine.Move

Then add a tiny bridge in web/adapter.py (the only web file allowed to touch
the engine):

    def engine_choose_move(game):
        from YourSearchFile import find_best_move
        valid = game.state.get_valid_moves()
        m = find_best_move(game.state, valid)
        game._refresh()                       # your search may have moved/undone moves
        s = m.get_chess_notation()
        return s + m.promotion_choice.lower() if m.is_pawn_promotion else s

and change choose_move below to:

    def choose_move(game):
        return adapter.engine_choose_move(game)

Note: choose_move runs inside the web request, so keep it to a few seconds.
"""

import random

import adapter


def choose_move(game):
    moves = adapter.legal_moves(game)
    if not moves:
        raise ValueError("no legal moves: the game is over")
    return random.choice(moves)
