
def is_legal(self, move):
    self.make_move(move)

    if self.white_to_move:
        r, c = self.black_king_location
        attacker = "w"
    else:
        r, c = self.white_king_location
        attacker = "b"

    attacked = self.is_square_attacked(r, c, attacker)
    self.undo_move()

    return not attacked 



def get_valid_moves(self):
        
        king_row, king_col = self.white_king_location if self.white_to_move else self.black_king_location
        checked = self.in_check()
        moves = []

        for move in self.get_all_moves():
            dr = move.start_row - king_row
            dc = move.start_col - king_col
            on_line = (dr == 0) or (dc == 0) or (abs(dr)==abs(dc))

            must_test = checked or on_line or move.is_en_passant_move

            if not must_test:
                moves.append(move)
            elif must_test and self.is_legal(move):
                moves.append(move)

        self.get_castle_moves(king_row, king_col, moves)

        if len(moves) == 0:
            if checked:
                self.checkmate = True
            else:
                self.stalemate = True
        else:

            self.checkmate = False
            self.stalemate = False

        self.draw_by_repetition = self.position_log.count(self.position_log[-1]) >= 3

        return moves

        