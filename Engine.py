
import numpy as np


class Game_state():
    def __init__(self):
        self.board = [
            ["bR", "bN", "bB", "bQ", "bK", "bB", "bN", "bR"],
            ["bp", "bp", "bp", "bp", "bp", "bp", "bp", "bp"],
            ["--", "--", "--", "--", "--", "--", "--", "--"],
            ["--", "--", "--", "--", "--", "--", "--", "--"],
            ["--", "--", "--", "--", "--", "--", "--", "--"],
            ["--", "--", "--", "--", "--", "--", "--", "--"],
            ["wp", "wp", "wp", "wp", "wp", "wp", "wp", "wp"],
            ["wR", "wN", "wB", "wQ", "wK", "wB", "wN", "wR"]
            ]
        self.white_to_move = True
        self.move_log = []

        self.checkmate = False
        self.stalemate = False
        self.en_passant_possible = () ## coordinates of possible en_passant capture
        self.current_castle_rights = CastleRights(True, True, True, True)
        self.castle_rights_log = [CastleRights(self.current_castle_rights.wks, self.current_castle_rights.wqs,
                                  self.current_castle_rights.bks, self.current_castle_rights.bqs)]

        self.white_king_location = (7,4)
        self.black_king_location = (0,4)

        self.move_functions = {"p": self.get_pawn_moves, "R": self.get_rook_moves, "N": self.get_knight_moves,
                               "B": self.get_bishop_moves, "Q": self.get_queen_moves, "K": self.get_king_moves}

        self.draw_by_repetition = False
        self.position_log = [self.position_key()]   # the starting position counts too

    def position_key(self):
        cr = self.current_castle_rights
        return (tuple(tuple(row) for row in self.board),
            self.white_to_move,
            (cr.wks, cr.wqs, cr.bks, cr.bqs),
            self.en_passant_possible)




    def make_move(self, move):
        move.prev_en_passant = self.en_passant_possible

        self.board[move.start_row][move.start_col] = "--"
        self.board[move.end_row][move.end_col] = move.piece_moved
        self.move_log.append(move)
        self.white_to_move = not self.white_to_move

        #Where are the kings
        if move.piece_moved == "wK":
            self.white_king_location = (move.end_row, move.end_col)
        elif move.piece_moved == "bK":
            self.black_king_location = (move.end_row, move.end_col)

        #En passant
        if move.is_en_passant_move:
            self.board[move.start_row][move.end_col] = "--"

        #Pawn promotion
        if move.is_pawn_promotion:
            self.board[move.end_row][move.end_col] = move.piece_moved[0] + move.promotion_choice

        #update possible en_passant_moves
        if move.piece_moved[1] == "p" and abs(move.start_row - move.end_row) == 2:
            self.en_passant_possible = ((move.start_row + move.end_row)//2, move.end_col)
        else:
            self.en_passant_possible = ()

        # Castle move
        if move.is_castle_move:
            if move.end_col - move.start_col == 2: #kingside
                self.board[move.end_row][move.end_col -1] = self.board[move.end_row][move.end_col +1]
                self.board[move.end_row][move.end_col +1] = "--"
            else: #queenside 
                self.board[move.end_row][move.end_col + 1] = self.board[move.end_row][move.end_col -2]
                self.board[move.end_row][move.end_col -2] = "--"

        
        ##update castling rights
        self.update_castle_rights(move)
        self.castle_rights_log.append(CastleRights(self.current_castle_rights.wks, self.current_castle_rights.wqs,
                                  self.current_castle_rights.bks, self.current_castle_rights.bqs))

        self.position_log.append(self.position_key())

    def undo_move(self):
        if len(self.move_log) != 0:
            self.position_log.pop()
            move = self.move_log.pop()
            self.board[move.start_row][move.start_col] = move.piece_moved
            self.board[move.end_row][move.end_col] = move.piece_captured
            self.white_to_move = not self.white_to_move

            if move.piece_moved == "wK":
                self.white_king_location = (move.start_row, move.start_col)
            elif move.piece_moved == "bK":
                self.black_king_location = (move.start_row, move.start_col)

            if move.is_en_passant_move:
                self.board[move.end_row][move.end_col] = "--"
                self.board[move.start_row][move.end_col] = move.piece_captured

            self.en_passant_possible = move.prev_en_passant

            ##Undo castle rights
            self.castle_rights_log.pop()
            last = self.castle_rights_log[-1]
            self.current_castle_rights = CastleRights(last.wks, last.wqs, last.bks, last.bqs)
            
            #undo castle move
            if move.is_castle_move:
                if move.end_col - move.start_col == 2: #kingside
                    self.board[move.end_row][move.end_col + 1] = self.board[move.end_row][move.end_col -1] #restore rook
                    self.board[move.end_row][move.end_col - 1] = "--" #remove rook
                else: #queenside
                    self.board[move.end_row][move.end_col - 2] = self.board[move.end_row][move.end_col +1]
                    self.board[move.end_row][move.end_col + 1] = "--"


    def update_castle_rights(self, move):
        if move.piece_moved == "wK":
            self.current_castle_rights.wks = False
            self.current_castle_rights.wqs = False
        elif move.piece_moved == "bK":
            self.current_castle_rights.bks = False
            self.current_castle_rights.bqs = False
        # A rook leaving its starting corner
        if move.piece_moved == "wR" and (move.start_row, move.start_col) == (7, 0):
            self.current_castle_rights.wqs = False
        elif move.piece_moved == "wR" and (move.start_row, move.start_col) == (7, 7):
            self.current_castle_rights.wks = False
        elif move.piece_moved == "bR" and (move.start_row, move.start_col) == (0, 0):
            self.current_castle_rights.bqs = False
        elif move.piece_moved == "bR" and (move.start_row, move.start_col) == (0, 7):
            self.current_castle_rights.bks = False
        # A rook captured on its starting corner
        if move.piece_captured == "wR":
            if (move.end_row, move.end_col) == (7, 0):
                self.current_castle_rights.wqs = False
            elif (move.end_row, move.end_col) == (7, 7):
                self.current_castle_rights.wks = False
        elif move.piece_captured == "bR":
            if (move.end_row, move.end_col) == (0, 0):
                self.current_castle_rights.bqs = False
            elif (move.end_row, move.end_col) == (0, 7):
                self.current_castle_rights.bks = False

        


    def in_check(self):
        if self.white_to_move:
            r, c = self.white_king_location
            attacker = "b"
        else:
            r, c = self.black_king_location
            attacker = "w"
        return self.is_square_attacked(r, c, attacker)


    def get_valid_moves(self):

        moves, in_check = self.legal_moves(self.get_all_moves())
        king_row, king_col = self.white_king_location if self.white_to_move else self.black_king_location

        self.get_castle_moves(king_row, king_col, moves)

        if len(moves) == 0:
            if in_check:
                self.checkmate = True
            else:
                self.stalemate = True
        else:

            self.checkmate = False
            self.stalemate = False

        self.draw_by_repetition = self.position_log.count(self.position_log[-1]) >= 3

        return moves


    # Takes candidate moves (all moves, or only captures) and keeps the legal ones,
    # using pins and checks. No castling and no game flags: get_valid_moves does those.
    def legal_moves(self, candidates):

        pins, checks, in_check = self.get_checks_and_pins()
        king_row, king_col = self.white_king_location if self.white_to_move else self.black_king_location 

        pinned = {(r, c): (dr, dc) for r, c, dr, dc in pins}   

        if len(checks) == 1:
            check_row, check_col, dr, dc = checks[0]
            if self.board[check_row][check_col][1] in "pN":
                valid_squares = {(check_row, check_col)}
            else:
                valid_squares = []
                for i in range(0,8):
                    sq = (king_row+i*dr, king_col+i*dc)
                    valid_squares.append(sq)
                    if sq == (check_row, check_col):
                        break    
       
        moves = []
        for move in candidates:

            if move.piece_moved[1] == "K":
                if self.is_legal(move):
                    moves.append(move)
                continue 

            if len(checks) >= 2:
                continue

            if move.is_en_passant_move:
                if self.is_legal(move):
                    moves.append(move)
                continue

            start_sqaure = (move.start_row, move.start_col)
            if start_sqaure in pinned:
                dr, dc = pinned[start_sqaure]
                mr = move.end_row - move.start_row
                mc = move.end_col - move.start_col
                if mr*dc != mc*dr:
                    continue

            if len(checks) == 1 and (move.end_row, move.end_col) not in valid_squares:
                continue

            moves.append(move)

        return moves, in_check


    def is_legal(self, move):
        start_row = move.start_row
        start_col = move.start_col
        end_row = move.end_row
        end_col = move.end_col

        self.board[start_row][start_col] = "--"
        self.board[end_row][end_col] = move.piece_moved

        if move.is_en_passant_move:
            self.board[start_row][end_col] = "--"

        if self.white_to_move:
            attacker = "b"
            if move.piece_moved == "wK":
                r = end_row
                c = end_col               
            else:
                r, c = self.white_king_location
        else:
            attacker = "w"
            if move.piece_moved == "bK":
                r = end_row
                c = end_col
            else:   
                r, c = self.black_king_location

        attacked = self.is_square_attacked(r, c, attacker)

        self.board[start_row][start_col] = move.piece_moved

        if move.is_en_passant_move:
            self.board[end_row][end_col] = "--"
            self.board[start_row][end_col] = move.piece_captured

        else:
            self.board[end_row][end_col] = move.piece_captured 
        return not attacked

        
    def get_checks_and_pins(self):

        rook_directions = ((-1,0),(1,0),(0,-1),(0,1))
        bishop_directions = ((-1,-1),(-1,1),(1,-1),(1,1))
        knight_directions = ( (-2,-1), (-2,1), (-1,2), (-1,-2), (2,-1), (2,1), (1,2), (1,-2) )

        pins = []
        checks = []
        in_check = False

        if self.white_to_move:
            ally, enemy = "w", "b"
            king_row, king_col = self.white_king_location
        else:
            ally, enemy = "b", "w"
            king_row, king_col = self.black_king_location

        slider_rays = [(d, "RQ") for d in rook_directions] + [(d, "BQ") for d in bishop_directions]

        for d, attackers in slider_rays:
            possible_pin = None

            for i in range(1,8):
                end_row = king_row + i*d[0]
                end_col = king_col + i*d[1]
                if 0 <= end_row <= 7 and 0 <= end_col <= 7:
                    piece = self.board[end_row][end_col]
                    if piece == "--":
                        continue
                    elif piece[0] == ally:
                        if possible_pin is None:
                            possible_pin = (end_row, end_col, d[0], d[1])
                        else:
                            break
                    elif piece[0] == enemy:
                        if piece[1] in attackers:
                            if possible_pin is None:
                                in_check = True
                                checks.append((end_row, end_col, d[0], d[1]))
                            else:
                                pins.append(possible_pin)                

                        break

        for d in knight_directions:
            end_row = king_row + d[0]
            end_col = king_col + d[1]
            if 0 <= end_row <= 7 and 0 <= end_col <= 7:
                piece = self.board[end_row][end_col]
                if piece[0] == enemy and piece[1] == "N":
                    in_check = True
                    checks.append((end_row, end_col, d[0], d[1]))
                        
        target_row = king_row+1 if enemy == "w" else king_row-1
        for d in (1,-1):
            end_row = target_row
            end_col = king_col + d
            if 0 <= end_row <= 7 and 0 <= end_col <= 7:
                piece = self.board[end_row][end_col]
                if piece[0] == enemy and piece[1] == "p":
                    in_check = True
                    checks.append((end_row, end_col, target_row - king_row, d))
                        
        

        return pins, checks, in_check

    def get_capture_moves(self):
        moves, in_check = self.legal_moves(self.get_all_moves(captures_only=True))
        return moves, in_check

    


    def is_square_attacked(self, r, c, by_color):
        
        rook_directions = ((-1,0),(1,0),(0,-1),(0,1))
        bishop_directions = ((-1,-1),(-1,1),(1,-1),(1,1))
        knight_directions = ( (-2,-1), (-2,1), (-1,2), (-1,-2), (2,-1), (2,1), (1,2), (1,-2) )

        # Rook directions: walk outwards until we hit a piece or the edge
        for d in rook_directions:
            for i in range(1,8):
                end_row = r + i*d[0]
                end_col = c + i*d[1]
                if 0 <= end_row <= 7 and 0 <= end_col <= 7:
                    piece = self.board[end_row][end_col]
                    if piece == "--":
                        continue        # empty: look at the next square
                    if piece[0] == by_color and piece[1] in "RQ":
                        return True
                    break               # any other piece blocks the ray
                else:
                    break               # off the board

        for d in bishop_directions:
            for i in range(1,8):
                end_row = r + i*d[0]
                end_col = c + i*d[1]
                if 0 <= end_row <= 7 and 0 <= end_col <= 7:
                    piece = self.board[end_row][end_col]
                    if piece == "--":
                        continue        # empty: look at the next square
                    if piece[0] == by_color and piece[1] in "BQ":
                        return True
                    break               # any other piece blocks the ray
                else:
                    break               # off the board

        for d in knight_directions:
            end_row = r + d[0]
            end_col = c + d[1]
            if 0 <= end_row <= 7 and 0 <= end_col <= 7:
                piece = self.board[end_row][end_col]
                if piece[0] == by_color and piece[1] == "N":
                    return True

        for d in rook_directions + bishop_directions:
            end_row = r + d[0]
            end_col = c + d[1]
            if 0 <= end_row <= 7 and 0 <= end_col <= 7:
                piece = self.board[end_row][end_col]
                if piece[0] == by_color and piece[1] == "K":
                    return True

        #pawns

        target_row = r+1 if by_color == "w" else r-1
        for d in (1,-1):
            end_row = target_row
            end_col = c + d
            if 0 <= end_row <= 7 and 0 <= end_col <= 7:
                piece = self.board[end_row][end_col]
                if piece[0] == by_color and piece[1] == "p":
                    return True

        

        return False







    def get_all_moves(self, captures_only=False):
        moves = []
        for r in range(len(self.board)):    
            for c in range(len(self.board[r])):
                turn = self.board[r][c][0]
                if (turn == "w" and self.white_to_move) or (turn == "b" and not self.white_to_move):
                    piece = self.board[r][c][1]
                    self.move_functions[piece](r, c, moves, captures_only)

        return moves

    def get_pawn_moves(self, r, c, moves, captures_only = False):
        if self.white_to_move:
            if self.board[r-1][c] == "--":
                if not captures_only or r-1 == 0:   # a promotion push counts as a capture move
                    moves.append(Move((r,c),(r-1,c), self.board))
                if r == 6 and self.board[r-2][c] == "--":
                    if not captures_only:
                        moves.append(Move((r,c),(r-2,c), self.board))

            if c-1 >= 0: #Capture to the left
                if self.board[r-1][c-1][0] == "b":
                    moves.append(Move((r,c),(r-1,c-1), self.board))

                elif (r-1,c-1) == self.en_passant_possible:
                    moves.append(Move((r,c),(r-1,c-1), self.board, is_en_passant_move=True))


            if c+1 <= 7: #Capture to the right
                if self.board[r-1][c+1][0] == "b":
                    moves.append(Move((r,c),(r-1,c+1), self.board))

                elif (r-1,c+1) == self.en_passant_possible:
                    moves.append(Move((r,c),(r-1,c+1), self.board, is_en_passant_move=True))


        if self.white_to_move == False:
            if self.board[r+1][c] == "--":
                if not captures_only or r+1 == 7:   # a promotion push counts as a capture move
                    moves.append(Move((r,c),(r+1,c), self.board))
                if r == 1 and self.board[r+2][c] == "--":
                    if not captures_only:
                        moves.append(Move((r,c),(r+2,c), self.board))


            if c-1 >= 0: #Capture to the left (from white perspec)
                if self.board[r+1][c-1][0] == "w":
                    moves.append(Move((r,c),(r+1,c-1), self.board))

                elif (r+1,c-1) == self.en_passant_possible:
                    moves.append(Move((r,c),(r+1,c-1), self.board, is_en_passant_move=True))

            if c+1 <= 7: #Capture to the right (from white perspec)
                if self.board[r+1][c+1][0] == "w":
                    moves.append(Move((r,c),(r+1,c+1), self.board))

                elif (r+1,c+1) == self.en_passant_possible:
                    moves.append(Move((r,c),(r+1,c+1), self.board, is_en_passant_move=True))




    def get_rook_moves(self, r, c, moves, captures_only = False):
        directions = ((-1,0),(1,0),(0,-1),(0,1))
        enemy_color = "b" if self.white_to_move else "w"
        for d in directions:
            for i in range(1,8):
                end_row = r + i*d[0]
                end_col = c + i*d[1]
                if 0 <= end_row <= 7 and 0 <= end_col <= 7:
                    end_piece = self.board[end_row][end_col]
                    if end_piece == "--" :
                        if not captures_only:
                            moves.append(Move((r,c), (end_row, end_col), self.board))
                    elif end_piece[0] == enemy_color:
                        moves.append(Move((r,c), (end_row, end_col), self.board))
                        break
                    else:
                        break
                else:
                    break                  


          
    def get_knight_moves(self, r, c, moves, captures_only = False):
        directions = ( (-2,-1), (-2,1), (-1,2), (-1,-2), (2,-1), (2,1), (1,2), (1,-2) )
        enemy_color = "b" if self.white_to_move else "w"
        for d in directions:
            end_row = r + d[0]
            end_col = c + d[1]
            if 0 <= end_row <= 7 and 0 <= end_col <= 7:
                end_piece = self.board[end_row][end_col]
                if end_piece == "--":
                    if not captures_only:
                        moves.append(Move((r,c), (end_row, end_col), self.board))
                elif end_piece[0] == enemy_color:
                    moves.append(Move((r,c), (end_row, end_col), self.board))
                                  
                                


    def get_bishop_moves(self, r, c, moves, captures_only = False):
        directions = ((-1,-1),(-1,1),(1,-1),(1,1))
        enemy_color = "b" if self.white_to_move else "w"
        for d in directions:
            for i in range(1,8):
                end_row = r + i*d[0]
                end_col = c + i*d[1]
                if 0 <= end_row <= 7 and 0 <= end_col <= 7:
                    end_piece = self.board[end_row][end_col]
                    if end_piece == "--":
                        if not captures_only:
                            moves.append(Move((r,c), (end_row, end_col), self.board))
                    elif end_piece[0] == enemy_color:
                        moves.append(Move((r,c), (end_row, end_col), self.board))
                        break
                    else:
                        break
                else:
                    break                  


    def get_queen_moves(self, r, c, moves, captures_only = False):
        self.get_rook_moves(r,c,moves, captures_only)
        self.get_bishop_moves(r,c,moves, captures_only)

    
    
    
    def get_king_moves(self, r, c, moves, captures_only = False):
        directions = ((0,1),(0,-1),(1,0),(-1,0),(1,1),(1,-1),(-1,1),(-1,-1))
        enemy_color = "b" if self.white_to_move else "w"
        for d in directions:
            end_row = r + d[0]
            end_col = c + d[1]
            if 0 <= end_row <= 7 and 0 <= end_col <= 7:
                end_piece = self.board[end_row][end_col]
                if end_piece == "--":
                    if not captures_only:
                        moves.append(Move((r,c), (end_row, end_col), self.board))
                elif end_piece[0] == enemy_color:
                    moves.append(Move((r,c), (end_row, end_col), self.board))
        

    def get_castle_moves(self, r, c, moves):
        if self.in_check():
            return
        if (self.white_to_move and self.current_castle_rights.wks) or (not self.white_to_move and self.current_castle_rights.bks):
            self.get_kingside_castle_moves(r, c, moves)
        if (self.white_to_move and self.current_castle_rights.wqs) or (not self.white_to_move and self.current_castle_rights.bqs):
            self.get_queenside_castle_moves(r, c, moves)
        

    # `moves` already holds only legal moves here, so a one-step king move being
    # in the list means the king can stand on that square = it isn't attacked.
    def get_kingside_castle_moves(self, r, c, moves):
        if self.board[r][c+1] == "--" and self.board[r][c+2] == "--":
            if Move((r,c),(r,c+1), self.board) in moves:   # passing square (f) is safe
                castle = Move((r,c),(r,c+2), self.board, is_castle_move = True)
                if self.is_legal(castle):                  # landing square (g) is safe
                    moves.append(castle)


    def get_queenside_castle_moves(self, r, c, moves):
        if self.board[r][c-1] == "--" and self.board[r][c-2] == "--" and self.board[r][c-3] == "--":
            if Move((r,c),(r,c-1), self.board) in moves:   # passing square (d) is safe
                castle = Move((r,c),(r,c-2), self.board, is_castle_move = True)
                if self.is_legal(castle):                  # landing square (c) is safe
                    moves.append(castle)


 
class CastleRights():
    def __init__(self, wks, wqs, bks, bqs):
        self.wks = wks
        self.wqs = wqs
        self.bks = bks
        self.bqs = bqs


                    



class Move():

    ranks_to_rows = {"1": 7, "2": 6, "3": 5, "4": 4,
                     "5": 3, "6":2, "7": 1, "8": 0}
    rows_to_ranks = {v: k for k, v in ranks_to_rows.items()}

    files_to_cols = {"a": 0, "b": 1, "c":2, "d": 3, "e": 4,
                     "f": 5, "g": 6, "h": 7}
    cols_to_files = {v: k for k, v in files_to_cols.items()}



    def __init__(self, start_sq, end_sq, board, is_en_passant_move = False, is_castle_move = False):
        self.start_row = start_sq[0]
        self.start_col = start_sq[1]
        self.end_row = end_sq[0]
        self.end_col = end_sq[1]
        self.piece_moved = board[self.start_row][self.start_col]
        self.piece_captured = board[self.end_row][self.end_col]
        self.move_id = self.start_row*1000 + self.start_col*100 + self.end_row*10 + self.end_col
        self.is_en_passant_move = is_en_passant_move
        if is_en_passant_move:
            self.piece_captured = "wp" if self.piece_moved == "bp" else "bp"

        self.is_pawn_promotion = (self.piece_moved == "wp" and self.end_row == 0) or \
                                 (self.piece_moved == "bp" and self.end_row == 7)
        self.promotion_choice = "Q" # main.py changes this when the player picks another piece

        #Castle stuff
        self.is_castle_move = is_castle_move
        
        
    def __eq__(self, other):
        if isinstance(other, Move):
            return self.move_id == other.move_id

    def get_rank_file(self, r, c):
        return self.cols_to_files[c] + self.rows_to_ranks[r]

    def get_chess_notation(self):
        return self.get_rank_file(self.start_row, self.start_col) + self.get_rank_file(self.end_row, self.end_col)