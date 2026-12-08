

import random
import time
import traceback


import adapter

PIECE_VALUES = {"K": 0, "Q": 900, "R": 500, "B": 330, "N": 320, "p": 100}   # centipawns
CHECKMATE = 1000000
STALEMATE = 0

MAX_DEPTH = 2


class OutOfTime(Exception):
    """Raise this inside the search when time.monotonic() passes the deadline.
    find_best_move() catches it and keeps the move from the last depth that
    finished completely."""


# ---------------------------------------------------------------- called by the server

def choose_move(game, time_limit=10):
    gs = adapter.engine_state(game)          # `game` is already a copy: safe to change
    valid_moves = gs.get_valid_moves()
    if not valid_moves:
        raise ValueError("no legal moves: the game is over")

    try:
         best = find_best_move(gs, valid_moves, time_limit)
    except Exception:
        traceback.print_exc()
        best = None

    if best not in valid_moves:
        best = random_move(gs, valid_moves, time_limit)
    return adapter.move_to_str(best)


# ---------------------------------------------------------------- yours to write

def random_move(gs, valid_moves, time_limit):
    return random.choice(valid_moves)


def find_best_move(gs, valid_moves, time_limit):
    best_move = None
    turn = 1 if gs.white_to_move else -1
    best_score = -10**20


    random.shuffle(valid_moves)          # shuffles in place (returns None)
    for move in valid_moves:
        gs.make_move(move)
        score = -negamax(gs, MAX_DEPTH -1, -turn)
        gs.undo_move()

        if score > best_score:
            best_score = score
            best_move = move
    return best_move



def negamax(gs, depth, turn):
    valid_moves = gs.get_valid_moves()
    
    if not valid_moves:
        if gs.checkmate: 
            return -CHECKMATE
        else:
            return STALEMATE
    
    if depth == 0:
        return score_board(gs.board) * turn

    best = -CHECKMATE
    for move in valid_moves:
        gs.make_move(move)
        score = -negamax(gs, depth-1, -turn)
        gs.undo_move()
        best = max(best, score)
    return best



def score_board(board):
    score = 0
    for row in board:
        for square in row:
            if square[0] == 'w':
                score += PIECE_VALUES[square[1]]
            elif square[0] == 'b':
                score -= PIECE_VALUES[square[1]]
    return score
