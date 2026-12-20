"""Saved arena results and the numbers behind the bars. No pygame in here.

Everything is kept in arena_app/results/results.json:

    {"baseline": "Ingebot",                 # what the evolution chart measures against
     "matches": [match, match, ...]}        # oldest first

A match is one run of N games between bot "a" and bot "b" (the two you picked),
with every count from a's point of view:

    {"id": "20261217-153012_Ingebot2_vs_Ingebot",
     "date": "2026-12-17T15:30:12", "a": "Ingebot2", "b": "Ingebot",
     "a_code": "3f2c...", "b_code": "91ab...",     # hash of the .py file, see code_hash()
     "games_planned": 100, "time_limit": 1.0, "max_plies": 300, "workers": 7,
     "standard": true, "complete": true,
     "wins": 61, "draws": 22, "losses": 17,
     "think": {"a": {"total": .., "moves": .., "max": ..}, "b": {...}}}

While a match runs it also has "games": [game, ...], but the games are not saved
to the file, only the counts. A game:
    {"index": 0, "white": "Ingebot2", "black": "Ingebot", "a_color": "white",
     "winner": "white" | "black" | null, "how": "checkmate", "plies": 87,
     "a_score": 1 | 0.5 | 0, "moves": ["e2e4", ...], "think": {"a": {..}, "b": {..}}}
"""

import datetime
import hashlib
import json
import math
import os
import re

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
MODELS_DIR = os.path.join(ROOT, "models")
RESULTS_DIR = os.path.join(HERE, "results")
RESULTS_FILE = os.path.join(RESULTS_DIR, "results.json")

BASELINE = "Ingebot"          # the first baseline; switch it in the window's Results tab
STANDARD_GAMES = 100          # the standard match format: 100 games ...
STANDARD_TIME = 1.0           # ... with 1 second per move
MAX_PLIES = 300               # longer games count as a draw (the engine has no 50-move rule)


# ---------------------------------------------------------------- bots

def _natural_key(name):
    """Ingebot, Ingebot2, Ingebot10 (not Ingebot, Ingebot10, Ingebot2)."""
    return [int(part) if part.isdigit() else part.lower() for part in re.split(r"(\d+)", name)]


def list_bots(models_dir=MODELS_DIR):
    """Module names in models/ that have a choose_move(game, time_limit)."""
    names = []
    for filename in os.listdir(models_dir):
        if not filename.endswith(".py") or filename.startswith("_"):
            continue
        try:
            with open(os.path.join(models_dir, filename), encoding="utf-8") as f:
                text = f.read()
        except OSError:
            continue
        if re.search(r"^def choose_move\(", text, re.MULTILINE):
            names.append(filename[:-3])
    return sorted(names, key=_natural_key)


def code_hash(name, models_dir=MODELS_DIR):
    """Short fingerprint of models/<name>.py, saved with every match. If you edit
    a bot after testing it, its new results have a different hash, so you can
    tell the two versions apart in results.json."""
    try:
        with open(os.path.join(models_dir, name + ".py"), "rb") as f:
            return hashlib.sha1(f.read()).hexdigest()[:10]
    except OSError:
        return None


# ---------------------------------------------------------------- scores

def is_standard(games, time_limit):
    return games == STANDARD_GAMES and abs(time_limit - STANDARD_TIME) < 1e-9


def score(wins, draws, losses):
    played = wins + draws + losses
    return (wins + 0.5 * draws) / played if played else None


def elo_difference(s):
    """Rating difference that a score between 0 and 1 suggests."""
    if s is None or s <= 0 or s >= 1:
        return None
    return -400 * math.log10(1 / s - 1)


def elo_with_margin(wins, draws, losses):
    """(elo, low, high): the estimate and a rough 95 % range around it. With 100
    games the range is often +-60 Elo, so small differences are just luck."""
    n = wins + draws + losses
    s = score(wins, draws, losses)
    if not n or s is None:
        return None, None, None
    mean_sq = (wins * 1 + draws * 0.25) / n
    sd = math.sqrt(max(mean_sq - s * s, 0.0))
    margin = 1.96 * sd / math.sqrt(n)
    low = elo_difference(max(s - margin, 0.001))
    high = elo_difference(min(s + margin, 0.999))
    return elo_difference(s), low, high


def oriented(match):
    """(left, right, wins, draws, losses) with the stronger bot on the left and
    the counts from the left bot's point of view. A tie keeps "a" on the left."""
    w, d, l = match["wins"], match["draws"], match["losses"]
    if (score(w, d, l) or 0.5) >= 0.5:
        return match["a"], match["b"], w, d, l
    return match["b"], match["a"], l, d, w


def think_summary(think):
    """{"total", "moves", "max"} -> (average seconds, slowest seconds)."""
    if not think or not think.get("moves"):
        return None, None
    return think["total"] / think["moves"], think["max"]


# ---------------------------------------------------------------- building a match

def new_match(a, b, games, time_limit, workers, max_plies=MAX_PLIES, now=None):
    now = now or datetime.datetime.now()
    return {
        "id": f"{now:%Y%m%d-%H%M%S}_{a}_vs_{b}",
        "date": now.isoformat(timespec="seconds"),
        "a": a, "b": b,
        "a_code": code_hash(a), "b_code": code_hash(b),
        "games_planned": games, "time_limit": time_limit,
        "max_plies": max_plies, "workers": workers,
        "standard": is_standard(games, time_limit),
        "complete": False,
        "wins": 0, "draws": 0, "losses": 0,
        "think": {"a": _empty_think(), "b": _empty_think()},
        "games": [],
    }


def _empty_think():
    return {"total": 0.0, "moves": 0, "max": 0.0}


def add_game(match, game):
    """Counts one finished game (see the module docstring for its fields)."""
    match["games"].append(game)
    if game["a_score"] == 1:
        match["wins"] += 1
    elif game["a_score"] == 0:
        match["losses"] += 1
    else:
        match["draws"] += 1
    for role in ("a", "b"):
        total, part = match["think"][role], game["think"][role]
        total["total"] += part["total"]
        total["moves"] += part["moves"]
        total["max"] = max(total["max"], part["max"])


def games_played(match):
    return match["wins"] + match["draws"] + match["losses"]


# ---------------------------------------------------------------- file

def _read(path):
    path = path or RESULTS_FILE
    if not os.path.exists(path):
        return {"matches": []}
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def _write(data, path):
    path = path or RESULTS_FILE
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=1)
    os.replace(tmp, path)            # never leaves a half-written results.json behind


def load(path=None):
    """All saved matches, oldest first. A missing file is just "no matches yet"."""
    return _read(path)["matches"]


def save_match(match, path=None):
    """Adds the match to the file (or replaces the one with the same id).
    Only the result is saved, not the games."""
    data = _read(path)
    saved = {key: value for key, value in match.items() if key != "games"}
    data["matches"] = [m for m in data["matches"] if m["id"] != match["id"]] + [saved]
    _write(data, path)
    return data["matches"]


def get_baseline(path=None):
    """The bot the evolution chart measures against: chosen in the Results tab
    and saved in results.json. BASELINE until you pick another one."""
    return _read(path).get("baseline", BASELINE)


def set_baseline(name, path=None):
    """Switches the evolution chart to another baseline. Nothing is deleted:
    the chart just shows the standard matches against `name` instead, and
    switching back shows the old chart again."""
    data = _read(path)
    data["baseline"] = name
    _write(data, path)


def standard_matches(matches):
    return [m for m in matches if m.get("standard") and m.get("complete")]


def evolution(matches, baseline=BASELINE):
    """One row per finished standard match against the baseline, oldest first,
    from the OTHER bot's point of view, so a better version shows more green.
    "baseline_code" lets the chart mark rows played against an edited baseline."""
    rows = []
    for m in standard_matches(matches):
        if m["a"] == m["b"] or baseline not in (m["a"], m["b"]):
            continue
        if m["b"] == baseline:
            bot, w, l, code, base_code = m["a"], m["wins"], m["losses"], m["a_code"], m["b_code"]
        else:
            bot, w, l, code, base_code = m["b"], m["losses"], m["wins"], m["b_code"], m["a_code"]
        rows.append({"bot": bot, "date": m["date"], "wins": w, "draws": m["draws"],
                     "losses": l, "code": code, "baseline_code": base_code, "id": m["id"]})
    return rows
