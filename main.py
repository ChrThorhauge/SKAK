import copy
import os
import random
import sys
import traceback

import pygame as p
import Engine
import vibecode_ui  # VIBECODE

_HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(_HERE, "web"))      # adapter.py, which Ingebot uses
sys.path.insert(0, os.path.join(_HERE, "models"))   # the AIs
import Ingebot2  # noqa: E402  (lives in models/)

# Who plays which colour: True = you (mouse), False = Ingebot.
WHITE_IS_HUMAN = False
BLACK_IS_HUMAN = False
AI_TIME_LIMIT = 5   # seconds per computer move


WIDTH = 1200  # VIBECODE: was 1024
HEIGHT = 720  # VIBECODE: was 512
DIMENSION = 8
SQUARE_SIZE = 80  # VIBECODE: was HEIGHT // DIMENSION (board no longer fills the window height)
MAX_FPS = 60  # VIBECODE: was 15, raised so dragging pieces is smooth

#hello

piece_images = {}



## global variable to store images of pieces

def load_images():
    pieces = ["bB", "bK", "bN", "bQ", "bR", "bp", "wB", "wK", "wN", "wQ", "wR", "wp"]
    for piece in pieces:
        piece_images[piece] = p.transform.scale(p.image.load("images_classic/" + piece + ".png"), (SQUARE_SIZE, SQUARE_SIZE))


## main driver

def main(): 
    p.init()
    screen = p.display.set_mode((WIDTH, HEIGHT))
    screen.fill(p.Color("white"))
   
    clock = p.time.Clock()
    gs = Engine.Game_state()

    load_images()
    vibecode_ui.setup(piece_images, SQUARE_SIZE, WIDTH, HEIGHT)  # VIBECODE
    running = True

    square_selected = () # no square is selected initially
    player_clicks = []
    
    valid_moves = gs.get_valid_moves()
    move_made = False 

    while running:
        human_turn = WHITE_IS_HUMAN if gs.white_to_move else BLACK_IS_HUMAN
        for e in p.event.get():
            vibecode_ui.handle_event(e, square_selected)  # VIBECODE: dragging, scrolling, P / M keys
            if e.type == p.QUIT:
                running = False

            elif vibecode_ui.is_play_again_click(e, gs):  # before the next check: works in AI vs AI too
                gs = Engine.Game_state()
                valid_moves = gs.get_valid_moves()
                square_selected = ()
                player_clicks = []
                move_made = False
                vibecode_ui.new_game()
                print("New game")
                break  # the rest of this frame's events belong to the old game

            elif not human_turn and (e.type == p.MOUSEBUTTONDOWN or vibecode_ui.is_drop(e)):
                continue  # the computer is to move: ignore clicks on the board

            elif e.type == p.MOUSEBUTTONDOWN or vibecode_ui.is_drop(e):  # VIBECODE: dropping a dragged piece counts as the 2nd click
                if not vibecode_ui.is_board_click(e):  # VIBECODE: ignore clicks on the side panel
                    continue  # VIBECODE
                location = vibecode_ui.to_board(e.pos)  # VIBECODE: was p.mouse.get_pos() (the board now sits inside a margin)
                col = location[0] // SQUARE_SIZE
                row = location[1] // SQUARE_SIZE
                if square_selected == (row, col) and e.type == p.MOUSEBUTTONUP:  # VIBECODE: deselect on release (was: on press) so a selected piece can still be dragged
                    square_selected = ()
                    player_clicks = []
                else:
                    square_selected = (row, col)
                    player_clicks.append(square_selected)
                if len(player_clicks) == 2:
                    move = Engine.Move(player_clicks[0], player_clicks[1], gs.board)
                    for valid in valid_moves:
                        if move == valid:
                            if valid.is_pawn_promotion:
                                valid.promotion_choice = vibecode_ui.choose_promotion(screen, clock, gs, valid)  # VIBECODE: was choose_promotion(screen, clock, valid.piece_moved[0])
                            gs.make_move(valid)  # play the engine's move so flags like en passant are kept
                            vibecode_ui.on_move(gs, valid, valid_moves)  # VIBECODE: move list name + queue sound
                            move_made = True
                            print(valid.get_chess_notation())
                            square_selected = ()
                            player_clicks = []
                            break
                    else:
                        player_clicks = [square_selected]
                vibecode_ui.start_drag(gs, square_selected, e)  # VIBECODE: pick up the selected piece

            elif e.type == p.KEYDOWN:
                if e.key == p.K_z:
                    gs.undo_move()
                    # vs the computer: also take back its move, so it's your turn again
                    is_human = WHITE_IS_HUMAN if gs.white_to_move else BLACK_IS_HUMAN
                    if not is_human and (WHITE_IS_HUMAN or BLACK_IS_HUMAN) and gs.move_log:
                        gs.undo_move()
                    move_made = True
                    square_selected = ()  # VIBECODE: clear the selection on undo
                    player_clicks = []  # VIBECODE

        if move_made:
            move_made = False
            valid_moves = gs.get_valid_moves()
            if gs.draw_by_repetition:
                valid_moves = []  # game over: no more moves (Z still undoes)
            vibecode_ui.on_position_changed(gs)  # VIBECODE: check status + sounds

            if gs.checkmate:
                print("Black wins" if gs.white_to_move else "White wins")
            elif gs.stalemate:
                print("Stalemate!")
            elif gs.draw_by_repetition:
                print("Draw by repetition")

        human_turn = WHITE_IS_HUMAN if gs.white_to_move else BLACK_IS_HUMAN
        if not human_turn and valid_moves and not move_made:
            vibecode_ui.draw(screen, gs, square_selected, valid_moves)  # show your move before it thinks
            p.display.flip()
            ai_move = computer_move(gs, valid_moves)
            gs.make_move(ai_move)
            vibecode_ui.on_move(gs, ai_move, valid_moves)
            print(ai_move.get_chess_notation())
            move_made = True
            p.event.clear([p.MOUSEBUTTONDOWN, p.MOUSEBUTTONUP])  # drop clicks made while it was thinking
            continue


        clock.tick(MAX_FPS)
        vibecode_ui.draw(screen, gs, square_selected, valid_moves)  # VIBECODE: was draw_game_state(screen, gs)
        p.display.flip()


def computer_move(gs, valid_moves):
    """Ingebot's move for the position in gs. It searches on a copy, so the real game
    can't be changed by the search; a crash or no answer falls back to a random move."""
    try:
        best = Ingebot2.find_best_move(copy.deepcopy(gs), list(valid_moves), AI_TIME_LIMIT)
    except Exception:
        traceback.print_exc()
        best = None
    for valid in valid_moves:          # use the real game's Move object (moves compare by id)
        if best is not None and valid == best:
            return valid
    return random.choice(valid_moves)


def choose_promotion(screen, clock, color):
    """Shows Q, R, B, N to the right of the board and waits until one is clicked.
    Returns the letter of the chosen piece."""
    options = ["Q", "R", "B", "N"]
    gap = 16
    panel = p.Rect(DIMENSION*SQUARE_SIZE, 0, WIDTH - DIMENSION*SQUARE_SIZE, HEIGHT) # empty area right of the board
    row_width = len(options)*SQUARE_SIZE + (len(options)-1)*gap
    start_x = panel.left + (panel.width - row_width)//2
    y = HEIGHT//2 - SQUARE_SIZE//2
    boxes = [p.Rect(start_x + i*(SQUARE_SIZE + gap), y, SQUARE_SIZE, SQUARE_SIZE) for i in range(len(options))]

    font = p.font.SysFont("Arial", 28, True)
    title = font.render("Promote to:", True, p.Color("black"))

    while True:
        for e in p.event.get():
            if e.type == p.QUIT:
                p.quit()
                raise SystemExit
            elif e.type == p.MOUSEBUTTONDOWN:
                for box, piece in zip(boxes, options):
                    if box.collidepoint(e.pos):
                        p.draw.rect(screen, p.Color("white"), panel) # remove the menu again
                        return piece

        mouse = p.mouse.get_pos()
        p.draw.rect(screen, p.Color("white"), panel)
        screen.blit(title, (panel.centerx - title.get_width()//2, y - 60))
        for box, piece in zip(boxes, options):
            box_color = (186, 202, 68) if box.collidepoint(mouse) else (238, 238, 210) # highlight on hover
            p.draw.rect(screen, box_color, box, border_radius=8)
            screen.blit(piece_images[color + piece], box)
        p.display.flip()
        clock.tick(MAX_FPS)


def draw_game_state(screen, gs):
    draw_board(screen)
    draw_pieces(screen, gs.board)



def draw_board(screen):
    colors = [p.Color((238, 238, 210)), p.Color((118, 150, 86))]
    for r in range(DIMENSION):
        for c in range(DIMENSION):
            color = colors[((r+c)%2)]
            p.draw.rect(screen, color, p.Rect(c*SQUARE_SIZE, r*SQUARE_SIZE, SQUARE_SIZE, SQUARE_SIZE))



def draw_pieces(screen, board):
    for r in range(DIMENSION):
        for c in range(DIMENSION):
            piece = board[r][c]
            if piece != "--":
                screen.blit(piece_images[piece], p.Rect(c*SQUARE_SIZE, r*SQUARE_SIZE, SQUARE_SIZE, SQUARE_SIZE))



main()
print("hello")
