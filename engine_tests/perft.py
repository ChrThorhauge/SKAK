"""Perft helpers: count every legal move sequence to a fixed depth.

Known positions have known counts, so a wrong count means a rules bug
(a missed move, an illegal move allowed, or undo_move not restoring the board).

Run from the repo root to see the count per first move ("divide"), which is
how you find which move is wrong when a test fails:

    python engine_tests/perft.py kiwipete 3
    python engine_tests/perft.py "8/8/8/8/8/8/8/K6k w - -" 2
"""
import copy
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import Engine  # noqa: E402

PROMOTION_PIECES = "QRBN"

# name: (fen, {depth: count}) - counts from https://www.chessprogramming.org/Perft_Results
POSITIONS = {
    "start": ("rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq -",
              {1: 20, 2: 400, 3: 8902, 4: 197281}),
    "kiwipete": ("r3k2r/p1ppqpb1/bn2pnp1/3PN3/1p2P3/2N2Q1p/PPPBBPPP/R3K2R w KQkq -",
                 {1: 48, 2: 2039, 3: 97862}),
    "endgame": ("8/2p5/3p4/KP5r/1R3p1k/8/4P1P1/8 w - -",
                {1: 14, 2: 191, 3: 2812, 4: 43238, 5: 674624}),
    "promotions": ("r3k2r/Pppp1ppp/1b3nbN/nP6/BBP1P3/q4N2/Pp1P2PP/R2Q1RK1 w kq -",
                   {1: 6, 2: 264, 3: 9467}),
    "tricky": ("rnbq1k1r/pp1Pbppp/2p5/8/2B5/8/PPP1NnPP/RNBQK2R w KQ -",
               {1: 44, 2: 1486, 3: 62379}),
    "middlegame": ("r4rk1/1pp1qppp/p1np1n2/2b1p1B1/2B1P1b1/P1NP1N2/1PP1QPPP/R4RK1 w - -",
                   {1: 46, 2: 2079, 3: 89890}),
}


def load_fen(fen):
    """Game_state set up from a FEN string (move counters are ignored)."""
    gs = Engine.Game_state()
    rows, side, castle, ep = fen.split()[:4]
    board = []
    for fen_row in rows.split("/"):
        row = []
        for ch in fen_row:
            if ch.isdigit():
                row += ["--"] * int(ch)
            else:
                colour = "w" if ch.isupper() else "b"
                piece = "p" if ch.lower() == "p" else ch.upper()
                row.append(colour + piece)
        board.append(row)
    gs.board = board
    gs.white_to_move = side == "w"

    cr = gs.current_castle_rights
    cr.wks, cr.wqs, cr.bks, cr.bqs = ("K" in castle, "Q" in castle, "k" in castle, "q" in castle)
    gs.castle_rights_log = [Engine.CastleRights(cr.wks, cr.wqs, cr.bks, cr.bqs)]

    for r in range(8):
        for c in range(8):
            if board[r][c] == "wK":
                gs.white_king_location = (r, c)
            elif board[r][c] == "bK":
                gs.black_king_location = (r, c)

    gs.en_passant_possible = () if ep == "-" else (8 - int(ep[1]), "abcdefgh".index(ep[0]))
    gs.position_log = [gs.position_key()]
    return gs


def expand_promotions(moves):
    """The engine only generates queen promotions. Perft counts all four pieces,
    so each promotion becomes four moves (same move, different promotion_choice)."""
    for m in moves:
        if m.is_pawn_promotion:
            for piece in PROMOTION_PIECES:
                p = copy.copy(m)
                p.promotion_choice = piece
                yield p
        else:
            yield m


def perft(gs, depth):
    if depth == 0:
        return 1
    moves = gs.get_valid_moves()
    if depth == 1:
        return sum(4 if m.is_pawn_promotion else 1 for m in moves)
    total = 0
    for m in expand_promotions(moves):
        gs.make_move(m)
        total += perft(gs, depth - 1)
        gs.undo_move()
    return total


def divide(gs, depth):
    """{move name: perft count below it} for every first move."""
    result = {}
    for m in expand_promotions(gs.get_valid_moves()):
        name = m.get_chess_notation() + (m.promotion_choice.lower() if m.is_pawn_promotion else "")
        gs.make_move(m)
        result[name] = perft(gs, depth - 1)
        gs.undo_move()
    return result


if __name__ == "__main__":
    if len(sys.argv) != 3:
        print(__doc__)
        print("Positions:", ", ".join(POSITIONS))
        sys.exit(1)
    arg, depth = sys.argv[1], int(sys.argv[2])
    fen, known = POSITIONS.get(arg, (arg, {}))
    counts = divide(load_fen(fen), depth)
    for name in sorted(counts):
        print(f"{name}: {counts[name]}")
    total = sum(counts.values())
    want = known.get(depth)
    print(f"\nTotal: {total}" + (f"   (correct: {want}) {'OK' if total == want else 'WRONG'}" if want else ""))
