import pygame as p
import Engine


WIDTH = 1024
HEIGHT = 512
DIMENSION = 8
SQUARE_SIZE = HEIGHT // DIMENSION
MAX_FPS = 15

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
    running = True

    square_selected = () # no square is selected initially
    player_clicks = []
    
    valid_moves = gs.get_valid_moves()
    move_made = False 

    while running:
        for e in p.event.get():
            if e.type == p.QUIT:
                running = False
            
            elif e.type == p.MOUSEBUTTONDOWN:
                location = p.mouse.get_pos()
                col = location[0] // SQUARE_SIZE
                row = location[1] // SQUARE_SIZE
                if square_selected == (row, col):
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
                                valid.promotion_choice = choose_promotion(screen, clock, valid.piece_moved[0])
                            gs.make_move(valid)  # play the engine's move so flags like en passant are kept
                            move_made = True
                            print(valid.get_chess_notation())
                            square_selected = ()
                            player_clicks = []
                            break
                    else:
                        player_clicks = [square_selected]

            elif e.type == p.KEYDOWN:
                if e.key == p.K_z:
                    gs.undo_move()
                    move_made = True

        if move_made:
            move_made = False
            valid_moves = gs.get_valid_moves()

            if gs.checkmate:
                print("Black wins" if gs.white_to_move else "White wins")
            elif gs.stalemate:
                print("Stalemate!")


        clock.tick(MAX_FPS)
        draw_game_state(screen, gs)
        p.display.flip()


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
