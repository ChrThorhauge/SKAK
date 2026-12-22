

import random
import time
import traceback

import adapter

PIECE_VALUES = {"K": 0, "Q": 900, "R": 500, "B": 330, "N": 320, "p": 100}  
PIECE_VALUES_NO_QUEEN = {"K": 0, "Q": 0, "R": 500, "B": 330, "N": 320, "p": 100}  # centipawns
CHECKMATE = 10**20
STALEMATE = 0

MAX_DEPTH = 10


class OutOfTime(Exception):
    """Raise this inside the search when time.monotonic() passes the deadline.
    find_best_move() catches it and keeps the move from the last depth that
    finished completely."""


# ---------------------------------------------------------------- called by the server

def choose_move(game, time_limit=2):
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


# ---------------------------------------------------------------- logic

def random_move(gs, valid_moves, time_limit):
    return random.choice(valid_moves)


def find_best_move(gs, valid_moves, time_limit):
    deadline = time.monotonic() + time_limit*0.9
    
    best_move = None
    best_score = -float("inf")

    turn = 1 if gs.white_to_move else -1

    move_ordering(valid_moves)          # shuffles in place (returns None)
    for depth in range(1, MAX_DEPTH +1):
        move, score, finished = search_root(gs, valid_moves, depth, turn, deadline)

        if move is not None:
            best_move = move
            best_score = score
            print(depth, adapter.move_to_str(best_move), best_score, finished)

        if best_score >= CHECKMATE:
            break

        if not finished:
            break
        
        valid_moves.remove(best_move)
        valid_moves.insert(0, best_move)
     
    return best_move
        


def search_root(gs, valid_moves, depth, turn, deadline):
    
    alpha = -float("inf")
    beta = float("inf")

    best_move = None
    best_score = -float("inf")

    finished = False

    try:
        for move in valid_moves:
            gs.make_move(move)
            score = -negamax(gs, depth -1, -beta, -alpha, -turn, deadline)
            gs.undo_move()

            if score > best_score:
                best_score = score
                best_move = move
    
            alpha = max(alpha, score)
        finished = True
    except OutOfTime:
        pass

    return best_move, best_score, finished




def negamax(gs, depth, alpha, beta, turn, deadline):
    
    if time.monotonic() > deadline:
        raise OutOfTime
    
    if depth == 0:
        return quiescence(gs, alpha, beta, turn, deadline)
 
    valid_moves = gs.get_valid_moves()

    if gs.draw_by_repetition:
        return STALEMATE
    
    if not valid_moves:
        if gs.checkmate: 
            return -(CHECKMATE + depth)
        else:
            return STALEMATE
    

    best = -float("inf")

    move_ordering(valid_moves)
    for move in valid_moves:
        gs.make_move(move)
        score = -negamax(gs, depth-1, -beta, -alpha, -turn, deadline)
        gs.undo_move()
        best = max(best, score)

        alpha = max(alpha, score)
        if alpha >= beta:
            break

    return best

def quiescence(gs, alpha, beta, turn, deadline):

    if time.monotonic() > deadline:
        raise OutOfTime

    best = score_board(gs) * turn
    if best >= beta:
        return best
    alpha = max(alpha, best)

    valid_moves = gs.get_valid_moves()
    moves = noisy_moves(valid_moves)

    move_ordering(moves)
    for move in moves:
        gs.make_move(move)
        score = -quiescence(gs, -beta, -alpha, -turn, deadline)
        gs.undo_move()
        best = max(best, score)

        alpha = max(alpha, score)
        if alpha >= beta:
            break

    return best
    
def noisy_moves(valid_moves):
    noisy = []
    for move in valid_moves:
        if move.is_pawn_promotion or move.piece_captured != "--" or is_push_to_7th(move):
            noisy.append(move)
    return noisy

def is_push_to_7th(move):
    """A pawn move to its 7th rank (row 1 for White, row 6 for Black): one step from queening."""
    return (move.piece_moved == "wp" and move.end_row == 1) or \
           (move.piece_moved == "bp" and move.end_row == 6)
    





CENTER_FILES = (3, 4)              # d and e
CENTER_PAWN_BONUS = {1: 10, 2: 25, 3: 25}   # steps from the start row -> bonus (centipawns)
CASTLE_BONUS = 25 
WHITE_CASTLED_SQUARES = ((7, 6), (7, 2))   # g1, c1
BLACK_CASTLED_SQUARES = ((0, 6), (0, 2))   # g8, c8
LATE_PAWN_BONUS = {1: 10, 2: 25, 3: 40, 4: 60, 5: 200}
SEVENTH_RANK_BONUS = 200    # pawn one step from queening, its square free (any phase)
KING_CHASE_MARGIN = 400     # endgame + ahead by at least this much material -> chase the enemy king
KING_CHASE_BONUS = 10       # per square the kings are closer (Manhattan distance, at most 14)

def score_board(gs):
    """From White's point of view: White's pieces count plus, Black's minus."""
    board = gs.board
    score = 0
    material = 0                  # White's material minus Black's, for the king chase below
    is_endgame = score_material_no_queen(board) < 2500     # once per call, not once per pawn
    for r in range(8):
        for c in range(8):
            square = board[r][c]
            if square == "--":
                continue

            value = PIECE_VALUES[square[1]]
            if square[1] == "p" and c in CENTER_FILES:
                if square[0] == "w":
                    steps = 6 - r          # White pawns start on row 6
                else:
                    steps = r - 1          # Black pawns start on row 1
                value += CENTER_PAWN_BONUS.get(steps, 0)

            if square[1] == "p" and is_endgame:
                if square[0] == "w":
                    steps = 6 - r          # White pawns start on row 6
                else:
                    steps = r - 1 
                value += LATE_PAWN_BONUS.get(steps, 0)

            # pawn on its 7th rank (White row 1, Black row 6) with the queening square free:
            # one move from a queen, in every phase of the game (stacks with LATE_PAWN_BONUS)
            if square[1] == "p":
                if (square[0] == "w" and r == 1 and board[0][c] == "--") or \
                   (square[0] == "b" and r == 6 and board[7][c] == "--"):
                    value += SEVENTH_RANK_BONUS

            if square[1] in ("B", "N"):
                if (square[0] == "w" and r != 7) or (square[0] == "b" and r !=0):
                    value += 20

            if square[0] == "w":
                score += value
                material += PIECE_VALUES[square[1]]
            else:
                score -= value
                material -= PIECE_VALUES[square[1]]

    # endgame and clearly ahead (e.g. K+Q vs K): the stronger side wants its king close to
    # the enemy king, it is needed to give mate
    if is_endgame and abs(material) >= KING_CHASE_MARGIN:
        (wr, wc), (br, bc) = gs.white_king_location, gs.black_king_location
        closeness = 14 - (abs(wr - br) + abs(wc - bc))
        if material > 0:
            score += KING_CHASE_BONUS * closeness
        else:
            score -= KING_CHASE_BONUS * closeness

    # king on g1/c1 (g8/c8): almost always means that side has castled
    if gs.white_king_location in WHITE_CASTLED_SQUARES:
        score += CASTLE_BONUS
    if gs.black_king_location in BLACK_CASTLED_SQUARES:
        score -= CASTLE_BONUS
    return score

def score_material(board):
    score = 0
    for row in board:
        for square in row:
            if square[0] == 'w':
                score += PIECE_VALUES[square[1]]
            elif square[0] == 'b':
                score += PIECE_VALUES[square[1]]
    return score

def score_material_no_queen(board):
    score = 0
    for row in board:
        for square in row:
            if square[0] == 'w':
                score += PIECE_VALUES_NO_QUEEN[square[1]]
            elif square[0] == 'b':
                score += PIECE_VALUES_NO_QUEEN[square[1]]
    return score




def move_ordering(valid_moves):
    random.shuffle(valid_moves)
    valid_moves.sort(key=move_score, reverse = True)
    return valid_moves

def move_score(move):
    score = 0
    if move.piece_captured == "--":
        if move.piece_moved[1] == "Q":
            score += 5
        elif move.piece_moved[1] == "R":
            score +=4
        elif move.piece_moved[1] in ("B", "N"):
            score += 3
        else:
            score += 0   
         
    if move.is_pawn_promotion:
        score +=100

    if move.is_castle_move:
        score +=10



    if move.piece_captured != "--":
        victim = PIECE_VALUES[move.piece_captured[1]]
        attacker = PIECE_VALUES[move.piece_moved[1]]
        score += 10*victim - attacker + 10**5
    return score