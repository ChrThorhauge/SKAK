"""The arena window: pick two bots, play a match, watch the games and see the
results. Start it from the SKAK folder with

    python arena_app/app.py

See arena_app/README.md for how it works.
"""

import os
import sys
import time

os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")    # no pygame banner from every worker

import pygame as p  # noqa: E402

import runner       # noqa: E402  (first: puts web/, models/ and Engine.py on the path)
import results      # noqa: E402
import charts       # noqa: E402
import adapter      # noqa: E402
from vibecode_ui import LIGHT, DARK, HIGHLIGHT, CHECK_RED, PANEL_BG, CARD_BG, CARD_ALT, \
    TEXT, MUTED, ACCENT, DANGER  # noqa: E402  (same look as main.py)

WIDTH, HEIGHT = 1240, 790
FPS = 30
SQ = 76                                    # board square size
BOARD_X, BOARD_Y = 24, 78
BOARD = 8 * SQ
PANEL_X = BOARD_X + BOARD + 28
PANEL_W = WIDTH - PANEL_X - 24

GAME_OPTIONS = [2, 4, 10, 20, 50, 100, 200]
TIME_OPTIONS = [0.1, 0.2, 0.5, 1.0, 2.0, 5.0]
SWITCH_AFTER = 2.5           # seconds a finished game stays on the board before the next one
OVER_LIMIT = 1.10            # slowest move above 110 % of the limit is shown in red

text = charts.text


def square_of(name):
    """"e2" -> (row, col) on the engine's board (row 0 = rank 8)."""
    return 8 - int(name[1]), ord(name[0]) - ord("a")


def fmt_duration(seconds):
    seconds = int(seconds)
    if seconds >= 3600:
        return f"{seconds // 3600} h {seconds % 3600 // 60} min"
    if seconds >= 60:
        return f"{seconds // 60} min"
    return f"{seconds} s"


class App:
    def __init__(self):
        p.init()
        p.display.set_caption("SKAK arena")
        self.screen = p.display.set_mode((WIDTH, HEIGHT))
        self.clock = p.time.Clock()
        self.pieces = {}
        for piece in ["bB", "bK", "bN", "bQ", "bR", "bp", "wB", "wK", "wN", "wQ", "wR", "wp"]:
            image = p.image.load(os.path.join(results.ROOT, "images_classic", piece + ".png"))
            self.pieces[piece] = p.transform.smoothscale(image.convert_alpha(), (SQ, SQ))
        self.start_board = adapter.new_game().state.board

        self.bots = results.list_bots()
        if not self.bots:
            raise SystemExit("No bots in models/ (a .py file with def choose_move(game, time_limit)).")
        self.a = "Ingebot2" if "Ingebot2" in self.bots else self.bots[-1]
        self.baseline = results.get_baseline()       # what the evolution chart measures against
        self.b = self.baseline if self.baseline in self.bots else self.bots[0]
        self.games = results.STANDARD_GAMES
        self.time_limit = results.STANDARD_TIME
        self.workers = runner.default_workers()

        self.tab = "match"
        self.run = None              # runner.MatchRun while the workers play
        self.state = None            # runner.MatchState of the current / last match
        self.watched = None          # index of the game on the board
        self.note = None             # what was saved where, after a match
        self.clicks = []             # (rect, action) of everything clickable, rebuilt every frame
        self.cards = {}              # cached result pictures
        self.matches = results.load()

    # ------------------------------------------------------------ main loop

    def loop(self):
        while True:
            for e in p.event.get():
                if e.type == p.QUIT:
                    self.quit()
                elif e.type == p.MOUSEBUTTONDOWN and e.button == 1:
                    for rect, action in reversed(self.clicks):
                        if rect.collidepoint(e.pos):
                            action()
                            break
                elif e.type == p.KEYDOWN:
                    if e.key in (p.K_LEFT, p.K_RIGHT):
                        self.cycle_watched(-1 if e.key == p.K_LEFT else 1)
                    elif e.key == p.K_TAB:
                        self.tab = "results" if self.tab == "match" else "match"
            self.update()
            self.draw()
            p.display.flip()
            self.clock.tick(FPS)

    def quit(self):
        if self.run:
            self.stop_match()            # saves the games that did finish
        p.quit()
        sys.exit()

    # ------------------------------------------------------------ the match

    def start_match(self, standard=False):
        if standard:
            self.games, self.time_limit = results.STANDARD_GAMES, results.STANDARD_TIME
        self.run = runner.MatchRun(self.a, self.b, self.games, self.time_limit, self.workers)
        self.state = runner.MatchState(self.run.record)
        self.watched, self.note, self.tab = None, None, "match"

    def stop_match(self):
        self.finish()

    def update(self):
        if self.run:
            for event in self.run.poll():
                self.apply(event)
            if self.state.done:
                self.finish()
            elif not self.run.workers_alive():
                for event in self.run.poll(budget=1.0):      # whatever is still on its way
                    self.apply(event)
                self.finish()
        self.pick_watched()

    def apply(self, event):
        if event[0] == "error":
            print(f"arena: error in game {event[1]}:\n{event[2]}", file=sys.stderr)
        self.state.apply(event)

    def finish(self):
        """The match is over (all games played, stopped, or the workers died): save it."""
        self.run.stop()
        self.run = None
        record = self.state.record
        if results.games_played(record) == 0:
            self.note = "No game finished, so nothing was saved."
            return
        self.matches = results.save_match(record)
        self.cards.clear()
        rel = os.path.relpath(results.RESULTS_DIR, results.ROOT)
        if record["standard"] and record["complete"]:
            charts.export(record, self.matches, self.baseline)
            self.note = f"Saved to {rel}: {record['id']}.png and evolution.png"
        elif record["standard"]:
            self.note = f"Stopped early: saved to {rel}\\results.json, not in the evolution chart."
        else:
            self.note = f"Saved to {rel}\\results.json (custom match, so no bar picture)."

    def new_match(self):
        self.state, self.watched, self.note = None, None, None

    # ------------------------------------------------------------ which game is on the board

    def pick_watched(self):
        if not self.state:
            return
        running = self.state.running()
        current = self.state.games.get(self.watched)
        if current is None:
            if running:
                self.watched = running[0].index
            elif self.state.finished():
                self.watched = self.state.finished()[0].index
        elif current.finished and running and time.monotonic() - current.ended_at > SWITCH_AFTER:
            self.watched = running[0].index

    def cycle_watched(self, step):
        if not self.state:
            return
        # the games being played; once the match is over, the finished ones
        indexes = [g.index for g in self.state.running()] or \
                  sorted(g.index for g in self.state.finished())
        if not indexes:
            return
        if self.watched in indexes:
            self.watched = indexes[(indexes.index(self.watched) + step) % len(indexes)]
        else:
            self.watched = indexes[0]

    def watch(self, index):
        self.watched = index

    # ------------------------------------------------------------ drawing helpers

    def button(self, rect, label, action, kind="normal", enabled=True, size=16):
        rect = p.Rect(rect)
        hover = enabled and rect.collidepoint(p.mouse.get_pos())
        colors = {"normal": CARD_BG, "primary": ACCENT, "danger": DANGER, "tab": CARD_ALT}
        color = colors[kind] if enabled else CARD_ALT
        if hover:
            color = tuple(min(255, c + 18) for c in color)
        p.draw.rect(self.screen, color, rect, border_radius=8)
        fg = (20, 20, 20) if kind == "primary" and enabled else (TEXT if enabled else MUTED)
        label_surf = text(label, size, fg, True)
        self.screen.blit(label_surf, label_surf.get_rect(center=rect.center))
        if enabled:
            self.clicks.append((rect, action))

    def selector(self, y, label, value, on_prev, on_next):
        """  Label            [<]  value  [>]  """
        self.screen.blit(text(label, 16, MUTED), (PANEL_X + 4, y + 9))
        right = PANEL_X + PANEL_W
        box = p.Rect(right - 44 - 230, y, 230, 38)
        self.button((box.x - 48, y, 40, 38), "<", on_prev)
        p.draw.rect(self.screen, CARD_ALT, box, border_radius=8)
        value_surf = text(value, 17, TEXT, True)
        self.screen.blit(value_surf, value_surf.get_rect(center=box.center))
        self.button((right - 40, y, 40, 38), ">", on_next)

    def card(self, key, make):
        if key not in self.cards:
            self.cards[key] = make()
        return self.cards[key]

    # ------------------------------------------------------------ drawing

    def draw(self):
        self.clicks = []
        self.screen.fill(PANEL_BG)
        self.draw_board_side()
        self.draw_tabs()
        if self.tab == "match":
            if self.state is None:
                self.draw_setup()
            else:
                self.draw_live()
        else:
            self.draw_results()

    def draw_board_side(self):
        live = self.state.games.get(self.watched) if self.state else None
        if live:
            game = live.game
            board, white, black = game.state.board, live.white, live.black
        else:
            game, board, white, black = None, self.start_board, self.a, self.b
        self.player_strip(BOARD_Y - 56, black, "b", live)
        self.player_strip(BOARD_Y + BOARD + 8, white, "w", live)

        last = set()
        if game and game.moves:
            uci = game.moves[-1]
            last = {square_of(uci[0:2]), square_of(uci[2:4])}
        check = None
        if game and game.state.in_check():
            check = game.state.white_king_location if game.state.white_to_move \
                else game.state.black_king_location
        coord_font = 12
        for r in range(8):
            for c in range(8):
                rect = p.Rect(BOARD_X + c * SQ, BOARD_Y + r * SQ, SQ, SQ)
                base = LIGHT if (r + c) % 2 == 0 else DARK
                if (r, c) in last:
                    base = tuple((a + b) // 2 for a, b in zip(base, HIGHLIGHT))
                p.draw.rect(self.screen, base, rect)
                if check == (r, c):
                    p.draw.circle(self.screen, CHECK_RED, rect.center, SQ // 2 - 4)
                piece = board[r][c]
                if piece != "--":
                    self.screen.blit(self.pieces[piece], rect)
                ink = DARK if (r + c) % 2 == 0 else LIGHT
                if c == 0:
                    self.screen.blit(text(str(8 - r), coord_font, ink, True), (rect.x + 3, rect.y + 2))
                if r == 7:
                    letter = text("abcdefgh"[c], coord_font, ink, True)
                    self.screen.blit(letter, (rect.right - letter.get_width() - 3, rect.bottom - 16))

        if live:
            planned = self.state.record["games_planned"]
            caption = f"Game {live.index + 1} of {planned}  ·  move {(len(game.moves) + 1) // 2}"
            if len(self.state.running()) > 1:
                caption += "  ·  ← → other games"
        else:
            caption = "Start a match to watch the games here."
        self.screen.blit(text(caption, 14, MUTED), (BOARD_X, HEIGHT - 26))

    def player_strip(self, y, name, color, live):
        rect = p.Rect(BOARD_X, y, BOARD, 48)
        p.draw.rect(self.screen, CARD_BG, rect, border_radius=10)
        dot = (245, 245, 240) if color == "w" else (20, 20, 20)
        p.draw.circle(self.screen, dot, (rect.x + 24, rect.centery), 10)
        p.draw.circle(self.screen, MUTED, (rect.x + 24, rect.centery), 10, 1)
        self.screen.blit(text(name, 18, TEXT, True), (rect.x + 44, rect.y + 11))
        status, status_color = "", MUTED
        if live and live.finished:
            winner = live.record["winner"]
            if winner is None:
                status = "draw  ·  " + live.record["how"]
            elif winner[0] == color:
                status, status_color = "won  ·  " + live.record["how"], ACCENT
            else:
                status = "lost"
        elif live and adapter.turn(live.game)[0] == color:
            status, status_color = "thinking ...", ACCENT
        if status:
            s = text(status, 15, status_color, True)
            self.screen.blit(s, (rect.right - s.get_width() - 16, rect.y + 14))

    def draw_tabs(self):
        y, w = 22, (PANEL_W - 8) // 2
        for i, (key, label) in enumerate((("match", "Match"), ("results", "Results"))):
            rect = (PANEL_X + i * (w + 8), y, w, 40)
            self.button(rect, label, lambda k=key: setattr(self, "tab", k),
                        "normal" if self.tab == key else "tab")

    def draw_setup(self):
        y = 90
        self.screen.blit(text("New match", 24, TEXT, True), (PANEL_X + 4, y))
        y += 48
        bots = self.bots

        def step(attr, options, delta):
            def go():
                current = getattr(self, attr)
                i = options.index(current) if current in options else 0
                setattr(self, attr, options[(i + delta) % len(options)])
            return go

        workers = list(range(1, (os.cpu_count() or 2) + 1))
        rows = [
            ("Bot A", self.a, "a", bots),
            ("Bot B", self.b, "b", bots),
            ("Games", str(self.games), "games", GAME_OPTIONS),
            ("Time per move", charts.fmt_time(self.time_limit), "time_limit", TIME_OPTIONS),
            ("Games at once", str(self.workers), "workers", workers),
        ]
        for label, value, attr, options in rows:
            self.selector(y, label, value, step(attr, options, -1), step(attr, options, 1))
            y += 50

        y += 6
        notes = [
            "Colours switch every game: A has white in games 1, 3, 5, ...",
            "A crash or an illegal move loses that game.",
            f"{results.MAX_PLIES} half-moves without a result counts as a draw.",
            f"About {runner.default_workers()} games at once suits this PC; more makes both bots slower.",
        ]
        for line in notes:
            self.screen.blit(text(line, 14, MUTED), (PANEL_X + 4, y))
            y += 22

        y = HEIGHT - 150
        self.button((PANEL_X, y, PANEL_W, 52),
                    f"Standard match  ·  {results.STANDARD_GAMES} games  ·  "
                    f"{charts.fmt_time(results.STANDARD_TIME)} per move",
                    lambda: self.start_match(standard=True), "primary", size=17)
        self.button((PANEL_X, y + 62, PANEL_W, 44),
                    f"Start custom match  ({self.games} games, {charts.fmt_time(self.time_limit)})",
                    lambda: self.start_match(standard=False))
        self.screen.blit(text("Only standard matches get a saved bar and go into the evolution chart.",
                              13, MUTED), (PANEL_X + 4, y + 116))

    def draw_live(self):
        rec, state = self.state.record, self.state
        x, y = PANEL_X + 4, 84
        self.screen.blit(text(f"{rec['a']}  vs  {rec['b']}", 24, TEXT, True), (x, y))
        sub = f"{rec['games_planned']} games  ·  {charts.fmt_time(rec['time_limit'])} per move" \
              f"  ·  {rec['workers']} at once" + ("  ·  standard" if rec["standard"] else "")
        self.screen.blit(text(sub, 14, MUTED), (x, y + 34))
        y += 66

        if self.run is None and results.games_played(rec):
            # finished or stopped: the same card as the saved picture (stronger bot on the left)
            key = ("match", rec["id"], results.games_played(rec))
            surf = self.card(key, lambda: charts.match_card(rec, PANEL_W))
            self.screen.blit(surf, (PANEL_X, y))
            y += surf.get_height() + 12
        else:
            for i, (label, value, color) in enumerate((("wins", rec["wins"], charts.WIN),
                                                      ("draws", rec["draws"], charts.DRAW),
                                                      ("losses", rec["losses"], charts.LOSS))):
                cx = PANEL_X + i * (PANEL_W // 3)
                self.screen.blit(text(str(value), 34, color, True), (cx + 4, y))
                self.screen.blit(text(label, 14, MUTED), (cx + 6, y + 44))
            self.screen.blit(text(f"for {rec['a']}", 13, MUTED), (PANEL_X + PANEL_W - 120, y + 46))
            y += 72
            charts.draw_bar(self.screen, (PANEL_X, y, PANEL_W, 26), rec["wins"], rec["draws"], rec["losses"])
            y += 36

            played, planned = results.games_played(rec), rec["games_planned"]
            line = f"{played} / {planned} games  ·  {len(state.running())} playing"
            if self.run and played:
                elapsed = time.monotonic() - self.run.started
                line += f"  ·  about {fmt_duration(elapsed / played * (planned - played))} left"
            self.screen.blit(text(line, 15, TEXT), (x, y))
            y += 30

            running = state.running()
            if running:
                self.screen.blit(text("Playing now", 15, MUTED, True), (x, y))
                y += 24
                for live in running[:6]:
                    rect = p.Rect(PANEL_X, y, PANEL_W, 28)
                    if live.index == self.watched:
                        p.draw.rect(self.screen, CARD_BG, rect, border_radius=6)
                    label = f"Game {live.index + 1}:  {live.white} (W)  –  {live.black} (B)"
                    self.screen.blit(text(label, 14, TEXT), (x + 6, y + 5))
                    moves = text(f"move {(len(live.game.moves) + 1) // 2}", 14, MUTED)
                    self.screen.blit(moves, (rect.right - moves.get_width() - 10, y + 5))
                    self.clicks.append((rect, lambda i=live.index: self.watch(i)))
                    y += 30
                if len(running) > 6:
                    self.screen.blit(text(f"+ {len(running) - 6} more (← →)", 13, MUTED), (x + 6, y))
                    y += 22
                y += 6

        # think times: does every bot keep to the limit?
        for role in ("a", "b"):
            avg, slowest = results.think_summary(rec["think"][role])
            if avg is None:
                continue
            over = slowest > rec["time_limit"] * OVER_LIMIT
            line = f"{rec[role]} ({role.upper()}):  {avg:.2f} s per move,  slowest {slowest:.2f} s"
            self.screen.blit(text(line + ("  over the limit!" if over else ""), 14,
                                  DANGER if over else MUTED), (x, y))
            y += 22
        y += 8

        bottom = HEIGHT - 70
        finished = state.finished()
        if finished and y < bottom - 40:
            self.screen.blit(text("Finished games", 15, MUTED, True), (x, y))
            y += 24
            for live in finished:
                if y > bottom - 34:
                    break
                g = live.record
                color = {1: charts.WIN, 0.5: charts.DRAW, 0: charts.LOSS}[g["a_score"]]
                rect = p.Rect(PANEL_X, y, PANEL_W, 26)
                if live.index == self.watched:
                    p.draw.rect(self.screen, CARD_BG, rect, border_radius=6)
                p.draw.circle(self.screen, color, (x + 10, y + 13), 6)
                result = "½–½" if g["winner"] is None else ("1–0" if g["winner"] == "white" else "0–1")
                label = f"Game {g['index'] + 1}:  {g['white']} – {g['black']}  {result}"
                self.screen.blit(text(label, 14, TEXT), (x + 24, y + 4))
                how = text(f"{g['how']}, {g['plies']} plies", 13, MUTED)
                self.screen.blit(how, (rect.right - how.get_width() - 10, y + 5))
                self.clicks.append((rect, lambda i=live.index: self.watch(i)))
                y += 28

        if state.errors:
            first = state.errors[-1].strip().splitlines()[-1][:80]
            self.screen.blit(text(f"Error (details in the terminal): {first}", 13, DANGER),
                             (x, bottom - 28))
        if self.run:
            self.button((PANEL_X, bottom, PANEL_W, 46), "Stop match (keeps the finished games)",
                        self.stop_match, "danger")
        else:
            if self.note:
                self.screen.blit(text(self.note, 13, MUTED), (x, bottom - 24))
            self.button((PANEL_X, bottom, PANEL_W, 46), "New match", self.new_match, "primary")

    def change_baseline(self, step):
        """Measure the evolution chart against another bot. Nothing is deleted:
        the chart shows the standard matches against the new baseline, and
        going back shows the old chart again."""
        bots = self.bots
        i = bots.index(self.baseline) if self.baseline in bots else 0
        self.baseline = bots[(i + step) % len(bots)]
        results.set_baseline(self.baseline)
        charts.export_evolution(self.matches, self.baseline)
        self.cards.clear()

    def draw_results(self):
        y = 84
        self.selector(y, "", self.baseline, lambda: self.change_baseline(-1), lambda: self.change_baseline(1))
        self.screen.blit(text("Baseline", 16, MUTED), (PANEL_X + 4, y + 1))
        self.screen.blit(text("switch any time, nothing is deleted", 12, MUTED), (PANEL_X + 4, y + 22))
        y += 50

        rows = results.evolution(self.matches, self.baseline)
        space = HEIGHT - y - 70 - 12 - 24 - 168 - 8      # leave room for the latest match card
        max_rows = max(1, (space - charts.evolution_height(0) + charts.EVOLUTION_ROW) // charts.EVOLUTION_ROW)
        key = ("evolution", self.baseline, len(self.matches), max_rows)
        surf = self.card(key, lambda: charts.evolution_card(rows, PANEL_W, max_rows=max_rows,
                                                            baseline=self.baseline))
        self.screen.blit(surf, (PANEL_X, y))
        y += surf.get_height() + 12

        standard = results.standard_matches(self.matches)
        if standard:
            latest = standard[-1]
            self.screen.blit(text("Latest standard match", 15, MUTED, True), (PANEL_X + 4, y))
            y += 24
            surf = self.card(("match", latest["id"], "latest"), lambda: charts.match_card(latest, PANEL_W))
            self.screen.blit(surf, (PANEL_X, y))

        self.button((PANEL_X, HEIGHT - 70, PANEL_W, 46), "Open the results folder",
                    self.open_results_folder)

    def open_results_folder(self):
        os.makedirs(results.RESULTS_DIR, exist_ok=True)
        if hasattr(os, "startfile"):
            os.startfile(results.RESULTS_DIR)          # Windows Explorer
        else:
            print(results.RESULTS_DIR)


def main():
    App().loop()


if __name__ == "__main__":
    main()
