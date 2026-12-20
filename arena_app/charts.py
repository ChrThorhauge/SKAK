"""The result bars, drawn with pygame: the same pictures in the window and in
the PNG files in arena_app/results/.

    match_card(match, width)        one match: stronger bot left, weaker right
    evolution_card(rows, width)     every version against the baseline
    export(match, matches)          writes <match id>.png and evolution.png

Green = wins, grey = draws, red = losses, always from the LEFT bot's view.
"""

import datetime
import os

import pygame as p

import results

BG = (38, 36, 33)              # same dark panel colours as vibecode_ui.py
CARD = (52, 49, 45)
CARD_ALT = (46, 43, 40)
TEXT = (238, 236, 230)
MUTED = (150, 146, 138)
WIN = (129, 182, 76)
DRAW = (128, 124, 118)
LOSS = (224, 86, 70)

_fonts = {}
_texts = {}


def font(size, bold=False):
    if not p.font.get_init():
        p.font.init()
    key = (size, bold)
    if key not in _fonts:
        _fonts[key] = p.font.SysFont("segoeui,helveticaneue,arial", size, bold)
    return _fonts[key]


def text(s, size, color=TEXT, bold=False):
    key = (s, size, color, bold)
    surf = _texts.get(key)
    if surf is None:
        if len(_texts) > 600:
            _texts.clear()
        surf = _texts[key] = font(size, bold).render(s, True, color)
    return surf


def fmt_time(seconds):
    return f"{seconds:g} s"


def fmt_date(iso):
    try:
        return datetime.datetime.fromisoformat(iso).strftime("%d %b %Y").lstrip("0")
    except (TypeError, ValueError):
        return iso or ""


def fmt_elo(w, d, l):
    elo, low, high = results.elo_with_margin(w, d, l)
    s = results.score(w, d, l)
    if s is None:
        return ""
    if elo is None:
        return "won every game" if s >= 1 else "lost every game"
    if low is None or high is None:
        return f"about {elo:+.0f} Elo"
    return f"about {elo:+.0f} Elo  (likely {low:+.0f} to {high:+.0f})"


def draw_bar(surf, rect, w, d, l, numbers=True, size=15):
    """The green / grey / red bar, with rounded ends and the counts inside."""
    rect = p.Rect(rect)
    total = w + d + l
    bar = p.Surface(rect.size, p.SRCALPHA)
    bar.fill(CARD_ALT)
    if total:
        edges, run = [0], 0
        for count in (w, d, l):
            run += count
            edges.append(round(rect.width * run / total))
        for (x0, x1), count, color in zip(zip(edges, edges[1:]), (w, d, l), (WIN, DRAW, LOSS)):
            if x1 <= x0:
                continue
            p.draw.rect(bar, color, (x0, 0, x1 - x0, rect.height))
            label = text(str(count), size, (20, 20, 20) if color == WIN else TEXT, True)
            if numbers and label.get_width() + 8 <= x1 - x0:
                bar.blit(label, label.get_rect(center=((x0 + x1) // 2, rect.height // 2)))
    mask = p.Surface(rect.size, p.SRCALPHA)
    p.draw.rect(mask, (255, 255, 255, 255), mask.get_rect(), border_radius=min(8, rect.height // 2))
    bar.blit(mask, (0, 0), special_flags=p.BLEND_RGBA_MIN)
    surf.blit(bar, rect)


def _card(width, height):
    surf = p.Surface((width, height))
    surf.fill(BG)
    p.draw.rect(surf, CARD, surf.get_rect(), border_radius=12)
    return surf


def match_card(match, width):
    """One match: "<stronger> vs <weaker>", the bar, the score and Elo."""
    left, right, w, d, l = results.oriented(match)
    played = w + d + l
    pad = 18
    surf = _card(width, 168)
    surf.blit(text(f"{left}  vs  {right}", 22, TEXT, True), (pad, 12))
    sub = f"{played} games  ·  {fmt_time(match['time_limit'])} per move  ·  {fmt_date(match['date'])}"
    if not match.get("complete"):
        sub += f"  ·  stopped after {played} of {match['games_planned']}"
    surf.blit(text(sub, 14, MUTED), (pad, 44))
    names_y, bar_y = 76, 100
    surf.blit(text(left, 15, TEXT, True), (pad, names_y))
    right_label = text(right, 15, TEXT, True)
    surf.blit(right_label, (width - pad - right_label.get_width(), names_y))
    draw_bar(surf, (pad, bar_y, width - 2 * pad, 30), w, d, l)
    s = results.score(w, d, l)
    if s is not None:
        line = f"{left} scored {s:.0%}  ·  {fmt_elo(w, d, l)}"
        surf.blit(text(line, 14, MUTED), (pad, bar_y + 38))
    return surf


EVOLUTION_ROW = 46


def evolution_height(n_rows):
    return 96 + max(n_rows, 1) * EVOLUTION_ROW + 30


def evolution_card(rows, width, max_rows=None, baseline=results.BASELINE):
    """Every standard match against the baseline, oldest at the top, from the
    version's point of view. More green further down = the bots get stronger."""
    hidden = 0
    if max_rows is not None and len(rows) > max_rows:
        hidden, rows = len(rows) - max_rows, rows[-max_rows:]
    pad, name_w, pct_w = 18, 150, 58
    surf = _card(width, evolution_height(len(rows)))
    surf.blit(text(f"Evolution against {baseline}", 22, TEXT, True), (pad, 12))
    surf.blit(text(f"Standard matches: {results.STANDARD_GAMES} games, "
                   f"{fmt_time(results.STANDARD_TIME)} per move  ·  oldest at the top", 14, MUTED),
              (pad, 44))
    y = 76
    if not rows:
        surf.blit(text(f"No standard matches against {baseline} yet.", 15, MUTED), (pad, y + 12))
    current_base = results.code_hash(baseline)
    edited = False
    for row in rows:
        name = row["bot"]
        if current_base and row.get("baseline_code") and row["baseline_code"] != current_base:
            name += " *"
            edited = True
        surf.blit(text(name, 15, TEXT, True), (pad, y + 2))
        surf.blit(text(fmt_date(row["date"]), 12, MUTED), (pad, y + 22))
        bar = p.Rect(pad + name_w, y + 6, width - 2 * pad - name_w - pct_w, 28)
        draw_bar(surf, bar, row["wins"], row["draws"], row["losses"], size=13)
        s = results.score(row["wins"], row["draws"], row["losses"])
        pct = text(f"{s:.0%}" if s is not None else "", 16, TEXT, True)
        surf.blit(pct, (width - pad - pct.get_width(), y + 10))
        y += EVOLUTION_ROW
    legend_y = y + 8
    x = pad
    for label, color in (("win", WIN), ("draw", DRAW), ("loss", LOSS)):
        p.draw.rect(surf, color, (x, legend_y + 4, 12, 12), border_radius=3)
        t = text(label, 13, MUTED)
        surf.blit(t, (x + 18, legend_y))
        x += 18 + t.get_width() + 16
    note = f"for the version, vs {baseline}"
    if hidden:
        note += f"  ·  {hidden} older not shown"
    if edited:
        note += f"  ·  * against an older {baseline}.py"
    surf.blit(text(note, 13, MUTED), (x, legend_y))
    return surf


def save_png(surface, path):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    p.image.save(surface, path)
    return path


def export_evolution(matches, baseline, folder=None, width=900):
    """evolution.png (the current baseline) and evolution_<baseline>.png, so the
    chart of every baseline you have used stays in the folder."""
    folder = folder or results.RESULTS_DIR
    surf = evolution_card(results.evolution(matches, baseline), width, baseline=baseline)
    return [save_png(surf, os.path.join(folder, "evolution.png")),
            save_png(surf, os.path.join(folder, f"evolution_{baseline}.png"))]


def export(match, matches, baseline, folder=None, width=900):
    """Writes the match's bar and the updated evolution charts. Returns the paths."""
    folder = folder or results.RESULTS_DIR
    paths = [save_png(match_card(match, width), os.path.join(folder, match["id"] + ".png"))]
    return paths + export_evolution(matches, baseline, folder, width)
