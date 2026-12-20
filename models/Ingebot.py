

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
    deadline = time.monotonic() + time_limit*0.9
    best_move = None

    random.shuffle(valid_moves)          # shuffles in place (returns None)
    try:
        for depth in range(1, MAX_DEPTH +1):
            move = search_root(gs, valid_moves, depth, deadline)
            if move is not None:
                best_move = move
    except OutOfTime:
        pass                             # keep the move from the last finished depth

    return best_move


def search_root(gs, valid_moves, depth, deadline):
    best_move = None

    if gs.white_to_move:
        best_score = -CHECKMATE
    else: 
        best_score = CHECKMATE

    for move in valid_moves:
        gs.make_move(move)
        score = minimax(gs, depth -1, deadline)
        gs.undo_move()

        if gs.white_to_move and score > best_score:
            best_score = score
            best_move = move
        elif not gs.white_to_move and score < best_score:
            best_score = score
            best_move = move

    return best_move



def minimax(gs, depth, deadline):
    if time.monotonic() > deadline:
        raise OutOfTime

    valid_moves = gs.get_valid_moves()

    if not valid_moves:
        if gs.checkmate: 
            return -CHECKMATE if gs.white_to_move else CHECKMATE 
        else:
            return STALEMATE

    if depth == 0:
        return score_material(gs.board)

    if gs.white_to_move:
        score = -CHECKMATE

        for move in valid_moves:
            gs.make_move(move)
            score = max(score, minimax(gs, depth -1, deadline))
            gs.undo_move()
        return score
    else:
        score = CHECKMATE

        for move in valid_moves:
            gs.make_move(move)
            score = min(score, minimax(gs, depth -1, deadline))
            gs.undo_move()
        return score


def score_material(board):
    score = 0
    for row in board:
        for square in row:
            if square[0] == 'w':
                score += PIECE_VALUES[square[1]]
            elif square[0] == 'b':
                score -= PIECE_VALUES[square[1]]
    return score
