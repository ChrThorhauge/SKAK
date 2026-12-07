"""The simplest possible opponent: a random legal move. A baseline for arena.py.

Any module with a choose_move(game, time_limit) like this one can play in the
arena (and later be picked as the computer's version in the menu)."""

import random

import adapter


def choose_move(game, time_limit=1.5):
    return random.choice(adapter.legal_moves(game))
