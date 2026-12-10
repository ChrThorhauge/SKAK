# =============================================================================
#  VIBECODE
#
#  Everything in this file is vibe-coded UI polish:
#    - square highlights (selected piece, last move, legal moves, check)
#    - move / capture / castle / check / game-over sounds (generated in code)
#    - drag-and-drop moves
#    - side panel: players, captured pieces, status, move list, key hints
#    - promotion picker drawn on the board
#    - piece-set switch (P) and mute (M)
#
#  It only READS the engine (Game_state, Move) and never changes the rules.
#  main.py calls into it from lines marked "# VIBECODE"; remove those lines
#  and the game runs the way it did before.
# =============================================================================

import os

import numpy as np
import pygame as p


# --- VIBECODE: colours -------------------------------------------------------
LIGHT = (238, 238, 210)          # same board colours as main.py
DARK = (118, 150, 86)
HIGHLIGHT = (246, 246, 105)      # last move / selected square
CHECK_RED = (235, 50, 40)

PANEL_BG = (38, 36, 33)
CARD_BG = (52, 49, 45)
CARD_ALT = (46, 43, 40)
TEXT = (238, 236, 230)
MUTED = (150, 146, 138)
ACCENT = (129, 182, 76)
DANGER = (224, 86, 70)

PIECE_VALUES = {"p": 1, "N": 3, "B": 3, "R": 5, "Q": 9, "K": 0}
CAPTURE_ORDER = {"p": 0, "N": 1, "B": 2, "R": 3, "Q": 4}


# --- VIBECODE: shared UI state -----------------------------------------------
class _State:
    square = 64
    board_px = 512
    width = 1024
    height = 512
    origin = (0, 0)              # top-left of the board on the screen
    panel_rect = None            # the side panel card
    background = None            # pre-rendered window background
    board_shadow = None
    board_surf = None            # the board is drawn here, then blitted at `origin`
    piece_images = None          # the dict from main.py, refilled in place on P
    piece_folder = "images_classic"
    sounds = {}
    builtin = set()              # sounds generated in code (no file found)
    sound_on = True
    drag_from = None             # (row, col) of the piece being dragged
    drag_was_selected = False    # that piece was already selected before this press
    selected_before_press = ()
    mouse = (0, 0)
    in_check = False             # refreshed after every move / undo
    pending_move = None          # move just played, waiting for its sound
    scroll = 0                   # first visible row in the move list
    max_scroll = 0
    follow = True                # move list sticks to the newest move
    moves_rect = None
    fonts = {}
    text_cache = {}
    small_icons = {}
    overlays = {}


S = _State()


# =============================================================================
#  VIBECODE: setup
# =============================================================================
def setup(piece_images, square_size, width, height, piece_folder="images_classic"):
    """Call once after load_images(). Keeps a reference to main.py's piece dict."""
    S.piece_images = piece_images
    S.square = square_size
    S.board_px = square_size * 8
    S.width, S.height = width, height
    margin = (height - S.board_px) // 2          # same space above, below and left of the board
    S.origin = (margin, margin)
    panel_x = margin + S.board_px + 28
    S.panel_rect = p.Rect(panel_x, margin, width - panel_x - margin, S.board_px)
    S.board_surf = p.Surface((S.board_px, S.board_px)).convert()
    p.display.set_caption("SKAK")
    _load_piece_set(piece_folder)    # reload with smooth scaling, looks less jagged
    _build_overlays()
    _build_background()
    _init_sound()


def to_board(pos):
    """Screen position -> position relative to the board's top-left corner."""
    return pos[0] - S.origin[0], pos[1] - S.origin[1]


def _build_background():
    """Dark warm gradient, soft light behind the board, a little grain."""
    w, h = S.width, S.height
    x = np.linspace(0, 1, w)[:, None]
    y = np.linspace(0, 1, h)[None, :]
    top, bottom = np.array([44, 41, 37]), np.array([22, 21, 19])
    base = np.broadcast_to(top * (1 - y[..., None]) + bottom * y[..., None], (w, h, 3)).copy()

    cx = (S.origin[0] + S.board_px / 2) / w        # light centred on the board
    cy = (S.origin[1] + S.board_px / 2) / h
    d = np.sqrt(((x - cx) * w / h) ** 2 + (y - cy) ** 2)
    base += (np.clip(1 - d / 0.9, 0, 1) ** 2 * 16)[..., None]

    rng = np.random.default_rng(7)
    base += rng.normal(0, 1.6, (w, h))[..., None]
    S.background = p.surfarray.make_surface(np.clip(base, 0, 255).astype(np.uint8)).convert()

    # soft shadows under the board and the panel are baked into the background
    for rect, radius in ((p.Rect(*S.origin, S.board_px, S.board_px), 6), (S.panel_rect, 14)):
        S.background.blit(_soft_shadow(rect.size, radius), rect.move(-24, -14).topleft)

    # thin frame around the board
    frame = p.Rect(*S.origin, S.board_px, S.board_px).inflate(10, 10)
    p.draw.rect(S.background, (60, 56, 51), frame, border_radius=8)
    p.draw.rect(S.background, (78, 73, 66), frame, width=1, border_radius=8)


def _soft_shadow(size, radius, blur=24, alpha=120):
    """A blurred dark rounded rect, `blur` px bigger on every side (offset down a bit)."""
    w, h = size[0] + 2 * blur, size[1] + 2 * blur + 4
    sharp = p.Surface((w, h), p.SRCALPHA)
    p.draw.rect(sharp, (0, 0, 0, alpha), (blur, blur + 4, size[0], size[1]), border_radius=radius)
    small = p.transform.smoothscale(sharp, (max(1, w // 12), max(1, h // 12)))
    return p.transform.smoothscale(small, (w, h))


def _load_piece_set(folder):
    S.piece_folder = folder
    for name in list(S.piece_images):
        img = p.image.load(f"{folder}/{name}.png").convert_alpha()
        S.piece_images[name] = p.transform.smoothscale(img, (S.square, S.square))
    S.small_icons.clear()


def _switch_piece_set():
    _load_piece_set("images" if S.piece_folder == "images_classic" else "images_classic")


# =============================================================================
#  VIBECODE: input (drag-and-drop, scrolling, P / M keys)
# =============================================================================
def handle_event(e, square_selected):
    """Call for every event at the top of the event loop (before main's own handling)."""
    if e.type == p.MOUSEBUTTONDOWN:
        S.selected_before_press = square_selected
    elif e.type == p.MOUSEMOTION:
        S.mouse = e.pos
    elif e.type == p.MOUSEWHEEL:
        if S.moves_rect and S.moves_rect.collidepoint(p.mouse.get_pos()):
            S.scroll = max(0, min(S.max_scroll, S.scroll - e.y))
            S.follow = S.scroll >= S.max_scroll
    elif e.type == p.KEYDOWN:
        if e.key == p.K_p:
            _switch_piece_set()
        elif e.key == p.K_m:
            S.sound_on = not S.sound_on


def is_board_click(e):
    """True for a left click (or drop) on the board. Clicks on the panel are ignored."""
    if getattr(e, "button", 1) != 1:
        return False
    x, y = to_board(e.pos)
    return 0 <= x < S.board_px and 0 <= y < S.board_px


def start_drag(gs, square_selected, e):
    """After a mouse press: if one of your own pieces is now selected, pick it up."""
    if e.type != p.MOUSEBUTTONDOWN or not square_selected:
        return
    r, c = square_selected
    piece = gs.board[r][c]
    if piece != "--" and piece[0] == ("w" if gs.white_to_move else "b"):
        S.drag_from = (r, c)
        S.drag_was_selected = S.selected_before_press == (r, c)
        S.mouse = e.pos


def is_drop(e):
    """True when releasing the mouse should count as a click in main.py:
      - a dragged piece released on another square   -> the move
      - a piece that was ALREADY selected, pressed and released on the same
        square without moving it                     -> deselect it
    Pressing a selected piece no longer deselects it right away, so you can
    still drag it."""
    if e.type != p.MOUSEBUTTONUP or getattr(e, "button", 0) != 1 or S.drag_from is None:
        return False
    origin, S.drag_from = S.drag_from, None
    x, y = to_board(e.pos)
    if not (0 <= x < S.board_px and 0 <= y < S.board_px):
        return False
    released_on = (y // S.square, x // S.square)
    return released_on != origin or S.drag_was_selected


# =============================================================================
#  VIBECODE: move bookkeeping + sounds
# =============================================================================
def on_move(gs, move, legal_moves_before):
    """Call right after gs.make_move(move). Stores a readable name for the move list."""
    move.vibe_san = _san(move, legal_moves_before)
    S.pending_move = move
    S.follow = True


def on_position_changed(gs):
    """Call after valid_moves is recalculated (after a move or an undo)."""
    S.in_check = gs.in_check()
    S.drag_from = None
    S.follow = True
    move, S.pending_move = S.pending_move, None
    if move is None:            # undo: nothing to play
        return
    base = "capture" if move.piece_captured != "--" else "castle" if move.is_castle_move else "move"
    extra = None
    if gs.checkmate:
        move.vibe_san += "#"
        extra = "game_end"
    elif gs.stalemate or gs.draw_by_repetition:
        extra = "draw"
    elif S.in_check:
        move.vibe_san += "+"
        extra = "check"
    if extra in S.builtin:      # built-in check / game-end sounds already contain a click
        _play(extra)
    else:                       # sound files: the move click, then the extra sound if there is one
        _play(base)
        if extra:
            _play(extra)


def _san(move, legal_moves):
    """Standard notation like Nf3, exd5, O-O, e8=Q (+ and # are added later)."""
    if move.is_castle_move:
        return "O-O" if move.end_col > move.start_col else "O-O-O"
    piece = move.piece_moved[1]
    target = move.get_rank_file(move.end_row, move.end_col)
    capture = move.piece_captured != "--"
    file = move.cols_to_files[move.start_col]
    rank = move.rows_to_ranks[move.start_row]
    if piece == "p":
        text = (file + "x" if capture else "") + target
        if move.is_pawn_promotion:
            text += "=" + move.promotion_choice
        return text
    # Two knights (or rooks...) that can reach the same square need a hint
    rivals = [m for m in legal_moves
              if m.piece_moved == move.piece_moved
              and (m.end_row, m.end_col) == (move.end_row, move.end_col)
              and (m.start_row, m.start_col) != (move.start_row, move.start_col)]
    hint = ""
    if rivals:
        if all(m.start_col != move.start_col for m in rivals):
            hint = file
        elif all(m.start_row != move.start_row for m in rivals):
            hint = rank
        else:
            hint = file + rank
    return piece + hint + ("x" if capture else "") + target


def _play(name):
    if S.sound_on and name in S.sounds:
        S.sounds[name].play()


# Drop your own sound files in the sounds/ folder and they replace the built-in
# ones. File names are tried in order (any of .ogg / .mp3 / .wav); the names
# match Lichess's sound packs, so their files work as-is.
SOUND_DIR = "sounds"
SOUND_FILES = {
    "move":     ["Move"],
    "capture":  ["Capture"],
    "castle":   ["Castle", "Move"],
    "check":    ["Check"],
    "game_end": ["Checkmate", "GenericNotify", "Victory"],
    "draw":     ["Draw", "GenericNotify"],
}


def _init_sound():
    try:
        p.mixer.quit()
        p.mixer.init(frequency=44100, size=-16, channels=1, buffer=512)
        rate, _, channels = p.mixer.get_init()
        recipes = {"move": _snd_move, "capture": _snd_capture, "castle": _snd_castle,
                   "check": _snd_check, "game_end": _snd_game_end, "draw": _snd_game_end}
        S.sounds, S.builtin = {}, set()
        using_files = _load_sound_file("move") is not None
        for name, make in recipes.items():
            sound = _load_sound_file(name)
            if sound is None and name == "check" and using_files:
                continue        # Lichess style: no extra sound on check, just the move click
            if sound is None:
                sound = _to_sound(make(rate), channels)
                S.builtin.add(name)
            S.sounds[name] = sound
    except Exception as err:            # no audio device etc. -> play silently
        print("vibecode: sound disabled:", err)
        S.sounds = {}


def _load_sound_file(name):
    for base in SOUND_FILES[name]:
        for ext in (".ogg", ".mp3", ".wav"):
            path = os.path.join(SOUND_DIR, base + ext)
            # files under ~100 bytes are git-symlink stubs (e.g. Lichess's Check.ogg), not audio
            if os.path.exists(path) and os.path.getsize(path) > 100:
                try:
                    return p.mixer.Sound(path)
                except p.error as err:
                    print(f"vibecode: could not load {path}: {err}")
    return None


def _to_sound(samples, channels):
    peak = np.max(np.abs(samples)) or 1.0
    data = (samples / peak * 0.85 * 32767).astype(np.int16)
    if channels > 1:
        data = np.repeat(data[:, None], channels, axis=1)
    return p.sndarray.make_sound(np.ascontiguousarray(data))


def _band_noise(rate, n, low, high, seed):
    """White noise with everything outside low..high Hz removed."""
    spectrum = np.fft.rfft(np.random.default_rng(seed).uniform(-1, 1, n))
    freqs = np.fft.rfftfreq(n, 1 / rate)
    spectrum[(freqs < low) | (freqs > high)] = 0
    return np.fft.irfft(spectrum, n)


def _click(rate, pitch=1.0, length=0.07, seed=1, snap=1.0):
    """A wooden piece snapping onto a board: a very short filtered noise burst
    (the 'tick') plus a few fast-dying resonances (the 'wood')."""
    n = int(rate * length)
    t = np.arange(n) / rate
    tick = _band_noise(rate, n, 1200 * pitch, 6000 * pitch, seed)
    tick = tick / (np.max(np.abs(tick)) or 1) * np.exp(-t / 0.0022) * snap
    wood = (1.00 * np.sin(2 * np.pi * 1050 * pitch * t) * np.exp(-t / 0.009)
            + 0.70 * np.sin(2 * np.pi * 1720 * pitch * t + 1.1) * np.exp(-t / 0.006)
            + 0.45 * np.sin(2 * np.pi * 2650 * pitch * t + 2.3) * np.exp(-t / 0.004)
            + 0.55 * np.sin(2 * np.pi * 420 * pitch * t) * np.exp(-t / 0.012))
    return (tick + 0.55 * wood) * np.minimum(1.0, t / 0.0003)


def _bell(rate, freq, length, decay):
    t = np.arange(int(rate * length)) / rate
    tone = np.sin(2 * np.pi * freq * t) + 0.3 * np.sin(2 * np.pi * freq * 2.01 * t)
    return tone * np.exp(-t / decay) * np.minimum(1.0, t / 0.004)


def _mix(rate, length, *parts):
    """parts = (start_seconds, samples, volume)"""
    out = np.zeros(int(rate * length))
    for start, samples, vol in parts:
        i = int(rate * start)
        n = min(samples.size, out.size - i)
        out[i:i + n] += samples[:n] * vol
    return out


def _snd_move(rate):
    return _click(rate)


def _snd_capture(rate):
    # a harder "clack": the captured piece being knocked plus the new piece landing
    return _mix(rate, 0.10,
                (0.0, _click(rate, pitch=0.85, seed=2, snap=1.4), 1.0),
                (0.011, _click(rate, pitch=1.2, seed=3, snap=1.2), 0.8))


def _snd_castle(rate):
    return _mix(rate, 0.16,
                (0.0, _click(rate, seed=5), 1.0),
                (0.075, _click(rate, pitch=1.08, seed=6), 0.8))


def _snd_check(rate):
    return _mix(rate, 0.40,
                (0.0, _click(rate, seed=7), 1.0),
                (0.025, _bell(rate, 1318.5, 0.35, 0.08), 0.22))


def _snd_game_end(rate):
    return _mix(rate, 1.1,
                (0.0, _click(rate, seed=8), 1.0),
                (0.06, _bell(rate, 523.25, 1.0, 0.35), 0.3),   # C
                (0.16, _bell(rate, 659.25, 0.9, 0.35), 0.3),   # E
                (0.26, _bell(rate, 783.99, 0.8, 0.40), 0.3))   # G


# =============================================================================
#  VIBECODE: drawing helpers
# =============================================================================
def _font(size, bold=False):
    key = (size, bold)
    if key not in S.fonts:
        S.fonts[key] = p.font.SysFont("segoeui,helveticaneue,arial", size, bold)
    return S.fonts[key]


def _text(text, size, color=TEXT, bold=False):
    key = (text, size, color, bold)
    surf = S.text_cache.get(key)
    if surf is None:
        if len(S.text_cache) > 400:
            S.text_cache.clear()
        surf = S.text_cache[key] = _font(size, bold).render(text, True, color)
    return surf


def _smooth_shape(draw_fn):
    """Draw at 4x size and scale down = anti-aliased edges."""
    n = S.square * 4
    big = p.Surface((n, n), p.SRCALPHA)
    draw_fn(big, n)
    return p.transform.smoothscale(big, (S.square, S.square))


def _build_overlays():
    sq = S.square

    def tint(rgb, alpha):
        surf = p.Surface((sq, sq), p.SRCALPHA)
        surf.fill((*rgb, alpha))
        return surf

    glow = p.Surface((sq, sq), p.SRCALPHA)
    half = sq / 2
    for y in range(sq):
        for x in range(sq):
            d = (((x + 0.5 - half) ** 2 + (y + 0.5 - half) ** 2) ** 0.5) / (half * 1.05)
            if d < 1:
                glow.set_at((x, y), (*CHECK_RED, int(235 * (1 - d) ** 1.3)))

    S.overlays = {
        "last": tint(HIGHLIGHT, 110),
        "selected": tint(HIGHLIGHT, 160),
        "check": glow,
        "dot": _smooth_shape(lambda s, n: p.draw.circle(s, (0, 0, 0, 40), (n // 2, n // 2), int(n * 0.16))),
        "ring": _smooth_shape(lambda s, n: p.draw.circle(s, (0, 0, 0, 40), (n // 2, n // 2), n // 2, int(n * 0.09))),
        "hover": _smooth_shape(lambda s, n: p.draw.rect(s, (255, 255, 255, 190), s.get_rect(), int(n * 0.05))),
    }


def _small_icon(piece, size=24):
    key = (piece, size)
    if key not in S.small_icons:
        S.small_icons[key] = p.transform.smoothscale(S.piece_images[piece], (size, size))
    return S.small_icons[key]


def _own_selected(gs, square_selected):
    if not square_selected:
        return None
    r, c = square_selected
    piece = gs.board[r][c]
    if piece != "--" and piece[0] == ("w" if gs.white_to_move else "b"):
        return (r, c)
    return None


# =============================================================================
#  VIBECODE: main draw call (replaces draw_game_state in the loop)
# =============================================================================
def draw(screen, gs, square_selected, valid_moves):
    screen.blit(S.background, (0, 0))
    _draw_board(S.board_surf, gs, square_selected, valid_moves)
    screen.blit(S.board_surf, S.origin)
    _draw_panel(screen, gs)

    # piece in hand follows the mouse (drawn on the screen so it can leave the board)
    if S.drag_from:
        r, c = S.drag_from
        mx, my = S.mouse
        screen.blit(S.piece_images[gs.board[r][c]], (mx - S.square // 2, my - S.square // 2))


def _draw_board(screen, gs, square_selected, valid_moves):
    sq = S.square
    board = gs.board
    last = gs.move_log[-1] if gs.move_log else None
    last_squares = {(last.start_row, last.start_col), (last.end_row, last.end_col)} if last else set()
    selected = _own_selected(gs, square_selected)

    # squares + highlights
    for r in range(8):
        for c in range(8):
            pos = (c * sq, r * sq)
            screen.fill(LIGHT if (r + c) % 2 == 0 else DARK, (*pos, sq, sq))
            if (r, c) in last_squares:
                screen.blit(S.overlays["last"], pos)
            if (r, c) == selected:
                screen.blit(S.overlays["selected"], pos)
    _draw_coordinates(screen)

    # red glow under a king in check
    if S.in_check:
        kr, kc = gs.white_king_location if gs.white_to_move else gs.black_king_location
        screen.blit(S.overlays["check"], (kc * sq, kr * sq))

    # pieces (a dragged piece leaves a faint ghost behind)
    for r in range(8):
        for c in range(8):
            piece = board[r][c]
            if piece == "--":
                continue
            img = S.piece_images[piece]
            if (r, c) == S.drag_from:
                img = img.copy()
                img.set_alpha(80)
            screen.blit(img, (c * sq, r * sq))

    # legal move dots / capture rings
    if selected:
        for m in valid_moves:
            if (m.start_row, m.start_col) == selected:
                mark = "ring" if board[m.end_row][m.end_col] != "--" else "dot"
                screen.blit(S.overlays[mark], (m.end_col * sq, m.end_row * sq))

    if gs.checkmate or gs.stalemate or gs.draw_by_repetition:
        _draw_game_over(screen, gs)

    # outline on the square under a dragged piece
    if S.drag_from:
        mx, my = to_board(S.mouse)
        if 0 <= mx < S.board_px and 0 <= my < S.board_px:
            screen.blit(S.overlays["hover"], ((mx // sq) * sq, (my // sq) * sq))


def _draw_coordinates(screen):
    sq = S.square
    for i in range(8):
        # ranks on the left edge, files along the bottom edge
        rank = _text(str(8 - i), 12, DARK if i % 2 == 0 else LIGHT, True)
        screen.blit(rank, (3, i * sq + 2))
        file = _text("abcdefgh"[i], 12, LIGHT if i % 2 == 0 else DARK, True)
        screen.blit(file, ((i + 1) * sq - file.get_width() - 3, S.board_px - file.get_height() - 1))


def _draw_game_over(screen, gs):
    dim = p.Surface((S.board_px, S.board_px), p.SRCALPHA)
    dim.fill((0, 0, 0, 70))
    screen.blit(dim, (0, 0))
    if gs.checkmate:
        title, sub = "Checkmate", ("Black wins" if gs.white_to_move else "White wins")
    elif gs.stalemate:
        title, sub = "Stalemate", "Draw"
    else:
        title, sub = "Draw", "Threefold repetition"
    card = _game_over_card()
    shadow = p.Surface(card.inflate(16, 16).size, p.SRCALPHA)
    p.draw.rect(shadow, (0, 0, 0, 90), shadow.get_rect(), border_radius=18)
    screen.blit(shadow, card.inflate(16, 16).move(0, 4))
    p.draw.rect(screen, PANEL_BG, card, border_radius=14)
    t = _text(title, 34, TEXT, True)
    s = _text(sub, 20, ACCENT if gs.checkmate else MUTED, True)
    screen.blit(t, (card.centerx - t.get_width() // 2, card.y + 14))
    screen.blit(s, (card.centerx - s.get_width() // 2, card.y + 62))

    button = _play_again_button()
    hover = button.collidepoint(to_board(S.mouse))
    p.draw.rect(screen, (150, 204, 96) if hover else ACCENT, button, border_radius=10)
    b = _text("Play again", 17, PANEL_BG, True)
    screen.blit(b, (button.centerx - b.get_width() // 2, button.centery - b.get_height() // 2))

    h = _text("Z to undo", 14, MUTED)
    screen.blit(h, (card.centerx - h.get_width() // 2, card.y + 156))


def _game_over_card():
    card = p.Rect(0, 0, 280, 184)
    card.center = (S.board_px // 2, S.board_px // 2)
    return card


def _play_again_button():
    """In board coordinates, like everything drawn on the board."""
    card = _game_over_card()
    button = p.Rect(0, 0, 170, 42)
    button.midtop = (card.centerx, card.y + 102)
    return button


def is_play_again_click(e, gs):
    """True for a left click on the "Play again" button (only shown when the game is over)."""
    if e.type != p.MOUSEBUTTONDOWN or e.button != 1:
        return False
    if not (gs.checkmate or gs.stalemate or gs.draw_by_repetition):
        return False
    return _play_again_button().collidepoint(to_board(e.pos))


def new_game():
    """Call when main.py starts a fresh Game_state: clears the move list scroll, check glow, etc."""
    S.drag_from = None
    S.pending_move = None
    S.in_check = False
    S.scroll = 0
    S.max_scroll = 0
    S.follow = True


# =============================================================================
#  VIBECODE: side panel
# =============================================================================
def _draw_panel(screen, gs):
    panel = S.panel_rect
    p.draw.rect(screen, PANEL_BG, panel, border_radius=14)
    p.draw.rect(screen, (60, 56, 51), panel, width=1, border_radius=14)
    pad = 18
    x, w = panel.x + pad, panel.width - 2 * pad
    top = panel.y + pad

    taken = {"w": [], "b": []}             # pieces each side has captured
    for m in gs.move_log:
        if m.piece_captured != "--":
            taken[m.piece_moved[0]].append(m.piece_captured)
    material = {"w": 0, "b": 0}
    for row in gs.board:
        for sq in row:
            if sq != "--":
                material[sq[0]] += PIECE_VALUES[sq[1]]
    lead = material["w"] - material["b"]

    game_over = gs.checkmate or gs.stalemate or gs.draw_by_repetition
    hints_y = panel.bottom - pad - 24
    white_card = p.Rect(x, hints_y - 16 - 60, w, 60)

    _player_card(screen, p.Rect(x, top, w, 60), "Black", "b", taken["b"], -lead,
                 active=not gs.white_to_move and not game_over)
    _status_pill(screen, p.Rect(x, top + 72, w, 40), gs)
    list_top = top + 124
    _move_list(screen, p.Rect(x, list_top, w, white_card.y - 12 - list_top), gs)
    _player_card(screen, white_card, "White", "w", taken["w"], lead,
                 active=gs.white_to_move and not game_over)
    _key_hints(screen, x, hints_y)


def _player_card(screen, rect, name, color, captured, lead, active):
    p.draw.rect(screen, CARD_BG, rect, border_radius=10)
    if active:
        p.draw.rect(screen, ACCENT, rect, width=2, border_radius=10)

    cy = rect.centery
    fill = (245, 245, 240) if color == "w" else (20, 20, 20)
    p.draw.circle(screen, fill, (rect.x + 26, cy), 11)
    p.draw.circle(screen, MUTED, (rect.x + 26, cy), 11, 1)
    label = _text(name, 19, TEXT, True)
    screen.blit(label, (rect.x + 46, cy - label.get_height() // 2))

    # captured pieces, grouped by type, right-aligned
    size = 24
    pieces = sorted(captured, key=lambda pc: CAPTURE_ORDER.get(pc[1], 5))
    widths, prev = [], None
    for pc in pieces:
        widths.append(size if prev is None else (13 if pc == prev else size + 2))
        prev = pc
    lead_surf = _text(f"+{lead}", 15, MUTED, True) if lead > 0 else None
    total = sum(widths[1:]) + size if widths else 0
    cx = rect.right - 14 - total - (lead_surf.get_width() + 8 if lead_surf else 0)
    if pieces and pieces[0][0] == "b":     # dark pieces need a light backing to be visible
        p.draw.rect(screen, (196, 192, 182), (cx - 5, cy - size // 2 - 3, total + 10, size + 6), border_radius=7)
    for i, pc in enumerate(pieces):
        if i:
            cx += widths[i]
        screen.blit(_small_icon(pc, size), (cx, cy - size // 2))
    if lead_surf:
        screen.blit(lead_surf, (rect.right - 14 - lead_surf.get_width(), cy - lead_surf.get_height() // 2))


def _status_pill(screen, rect, gs):
    side = "White" if gs.white_to_move else "Black"
    if gs.checkmate:
        text, color = f"Checkmate  ·  {'Black' if gs.white_to_move else 'White'} wins", ACCENT
    elif gs.stalemate:
        text, color = "Stalemate  ·  draw", MUTED
    elif gs.draw_by_repetition:
        text, color = "Draw  ·  repetition", MUTED
    else:                       # check is shown on the board (red glow), not here
        text, color = f"{side} to move", TEXT
    p.draw.rect(screen, CARD_ALT, rect, border_radius=19)
    p.draw.circle(screen, color, (rect.x + 20, rect.centery), 5)
    label = _text(text, 16, color, True)
    screen.blit(label, (rect.x + 34, rect.centery - label.get_height() // 2))
    n = _text(f"Move {len(gs.move_log) // 2 + 1}", 13, MUTED)
    screen.blit(n, (rect.right - 16 - n.get_width(), rect.centery - n.get_height() // 2))


def _move_list(screen, rect, gs):
    S.moves_rect = rect
    p.draw.rect(screen, CARD_BG, rect, border_radius=10)
    screen.blit(_text("MOVES", 12, MUTED, True), (rect.x + 16, rect.y + 10))

    names = [getattr(m, "vibe_san", None) or m.get_chess_notation() for m in gs.move_log]
    rows = [names[i:i + 2] for i in range(0, len(names), 2)]
    row_h, top = 26, rect.y + 34
    visible = max(1, (rect.bottom - 8 - top) // row_h)
    S.max_scroll = max(0, len(rows) - visible)
    S.scroll = S.max_scroll if S.follow else min(S.scroll, S.max_scroll)

    if not rows:
        empty = _text("No moves yet", 15, MUTED)
        screen.blit(empty, (rect.centerx - empty.get_width() // 2, rect.centery - empty.get_height() // 2))
        return

    col_w, col_b = rect.x + 64, rect.x + 64 + (rect.width - 80) // 2
    last_index = len(names) - 1
    for i in range(S.scroll, min(len(rows), S.scroll + visible)):
        y = top + (i - S.scroll) * row_h
        if i % 2 == 1:
            p.draw.rect(screen, CARD_ALT, (rect.x + 6, y, rect.width - 12, row_h), border_radius=6)
        num = _text(f"{i + 1}.", 15, MUTED)
        screen.blit(num, (rect.x + 16, y + (row_h - num.get_height()) // 2))
        for j, name in enumerate(rows[i]):
            cx = col_w if j == 0 else col_b
            label = _text(name, 16, TEXT, True)
            ly = y + (row_h - label.get_height()) // 2
            if i * 2 + j == last_index:
                chip = p.Rect(cx - 8, y + 3, label.get_width() + 16, row_h - 6)
                p.draw.rect(screen, (74, 92, 56), chip, border_radius=5)
            screen.blit(label, (cx, ly))

    if S.max_scroll:            # little scrollbar
        track = p.Rect(rect.right - 7, top, 3, visible * row_h)
        thumb_h = max(18, track.height * visible // len(rows))
        thumb_y = track.y + (track.height - thumb_h) * S.scroll // S.max_scroll
        p.draw.rect(screen, CARD_ALT, track, border_radius=2)
        p.draw.rect(screen, MUTED, (track.x, thumb_y, 3, thumb_h), border_radius=2)


def _key_hints(screen, x, y):
    hints = [("Z", "Undo"), ("P", "Pieces"), ("M", "Sound on" if S.sound_on else "Sound off")]
    for key, label in hints:
        cap = p.Rect(x, y, 24, 24)
        p.draw.rect(screen, CARD_BG, cap, border_radius=5)
        p.draw.rect(screen, (70, 66, 61), cap, width=1, border_radius=5)
        k = _text(key, 13, TEXT, True)
        screen.blit(k, (cap.centerx - k.get_width() // 2, cap.centery - k.get_height() // 2))
        t = _text(label, 14, MUTED)
        screen.blit(t, (cap.right + 8, cap.centery - t.get_height() // 2))
        x = cap.right + 8 + t.get_width() + 22


# =============================================================================
#  VIBECODE: promotion picker on the board (replaces the panel menu)
# =============================================================================
def choose_promotion(screen, clock, gs, move):
    """Shows Q, R, B, N in a column on the promotion square. Returns the letter."""
    sq = S.square
    color = move.piece_moved[0]
    options = ["Q", "R", "B", "N"]
    step = 1 if move.end_row == 0 else -1
    ox, oy = S.origin
    boxes = [p.Rect(ox + move.end_col * sq, oy + (move.end_row + i * step) * sq, sq, sq) for i in range(4)]
    column = boxes[0].union(boxes[-1])

    S.drag_from = None
    draw(screen, gs, (), [])
    backdrop = screen.copy()
    dim = p.Surface((S.board_px, S.board_px), p.SRCALPHA)
    dim.fill((0, 0, 0, 120))

    while True:
        for e in p.event.get():
            if e.type == p.QUIT:
                p.quit()
                raise SystemExit
            if e.type == p.MOUSEBUTTONDOWN and e.button == 1:
                for box, piece in zip(boxes, options):
                    if box.collidepoint(e.pos):
                        return piece

        screen.blit(backdrop, (0, 0))
        screen.blit(dim, S.origin)
        shadow = p.Surface(column.inflate(12, 12).size, p.SRCALPHA)
        p.draw.rect(shadow, (0, 0, 0, 110), shadow.get_rect(), border_radius=12)
        screen.blit(shadow, column.inflate(12, 12).move(0, 3))
        p.draw.rect(screen, (245, 245, 240), column, border_radius=8)
        mouse = p.mouse.get_pos()
        for box, piece in zip(boxes, options):
            if box.collidepoint(mouse):
                p.draw.rect(screen, (214, 228, 170), box.inflate(-4, -4), border_radius=8)
            screen.blit(S.piece_images[color + piece], box)
        p.display.flip()
        clock.tick(60)
