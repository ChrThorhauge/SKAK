"""Play two AIs against each other, e.g. a new version of Ingebot.py against an old one.

    .venv\\Scripts\\python arena.py Ingebot ai_random
    .venv\\Scripts\\python arena.py Ingebot Ingebot_v1 --games 20 --time 0.5
    .venv\\Scripts\\python arena.py Ingebot Ingebot --games 50 --record selfplay.jsonl

The two arguments are module names: any .py file in models/ (next to Engine.py)
with a choose_move(game, time_limit) function, the same one the server calls. To
keep an old version, copy Ingebot.py to e.g. Ingebot_v1.py before you change it.

Colours alternate every game. An AI that crashes or returns an illegal move
loses that game, and its error is printed. Games longer than --max-plies
half-moves count as a draw (the engine has no 50-move rule yet).

--record writes one JSON line per position, for training a network:
    {"game": 3, "ply": 0, "fen": "...", "move": "e2e4", "result": 1}
"result" is White's score in that game: 1 win, 0.5 draw, 0 loss.

Only talks to the engine through adapter.py, like the rest of web/."""

import argparse
import importlib
import json
import math
import time
import traceback

import adapter

SCORES = {"white": 1, "black": 0, None: 0.5}


class Player:
    def __init__(self, module_name):
        self.name = module_name
        self.module = importlib.import_module(module_name)
        if not callable(getattr(self.module, "choose_move", None)):
            raise SystemExit(f"{module_name}.py has no choose_move(game, time_limit)")
        self.think_times = []

    def move(self, game, time_limit):
        start = time.monotonic()
        try:
            return self.module.choose_move(adapter.copy_game(game), time_limit)
        finally:
            self.think_times.append(time.monotonic() - start)


def play_game(white, black, time_limit, max_plies=300, on_move=None):
    """Plays one game. Returns (winner, how it ended, positions) where winner is
    "white" / "black" / None and positions is [(fen, move), ...].
    on_move(color, move), if given, is called after every legal move (the
    arena window uses it to show the game while it is played)."""
    game = adapter.new_game()
    players = {"white": white, "black": black}
    positions = []
    while not adapter.is_over(game):
        if len(game.moves) >= max_plies:
            return None, "move limit", positions
        color = adapter.turn(game)
        fen = adapter.to_fen(game)
        move = None
        try:
            move = players[color].move(game, time_limit)
            adapter.make_move(game, move)
        except adapter.IllegalMoveError:
            print(f"  {players[color].name} ({color}) played an illegal move: {move!r}")
            return _other(color), "illegal move", positions
        except Exception:
            print(f"  {players[color].name} ({color}) crashed:")
            traceback.print_exc()
            return _other(color), "crash", positions
        positions.append((fen, move))
        if on_move:
            on_move(color, move)
    return adapter.winner(game), adapter.status(game), positions


def _other(color):
    return "black" if color == "white" else "white"


def elo_difference(score):
    """Rating difference that this score suggests (score between 0 and 1)."""
    if score <= 0 or score >= 1:
        return None
    return -400 * math.log10(1 / score - 1)


def run(name_a, name_b, games=10, time_limit=0.5, max_plies=300, record=None):
    a, b = Player(name_a), Player(name_b)
    wins = draws = losses = 0
    out = open(record, "a", encoding="utf-8") if record else None
    try:
        for i in range(games):
            white, black = (a, b) if i % 2 == 0 else (b, a)     # swap colours every game
            started = time.monotonic()
            winner, how, positions = play_game(white, black, time_limit, max_plies)
            a_color = "white" if white is a else "black"
            if winner is None:
                draws += 1
                verdict = "draw"
            elif winner == a_color:
                wins += 1
                verdict = f"{a.name} wins"
            else:
                losses += 1
                verdict = f"{b.name} wins"
            print(f"game {i + 1:>3}: {white.name} (W) vs {black.name} (B)  ->  {verdict:<16} "
                  f"{how}, {len(positions)} plies, {time.monotonic() - started:.1f} s")
            if out:
                result = SCORES[winner]
                for ply, (fen, move) in enumerate(positions):
                    out.write(json.dumps({"game": i, "ply": ply, "fen": fen,
                                          "move": move, "result": result}) + "\n")
    finally:
        if out:
            out.close()

    played = wins + draws + losses
    score = (wins + 0.5 * draws) / played if played else 0
    print()
    print(f"{a.name} vs {b.name}:  +{wins} ={draws} -{losses}   score {score:.0%}", end="")
    diff = elo_difference(score)
    print(f"   (about {diff:+.0f} Elo)" if diff is not None else "")
    for p in (a, b):
        if p.think_times:
            avg = sum(p.think_times) / len(p.think_times)
            print(f"  {p.name}: {avg:.3f} s/move on average, slowest {max(p.think_times):.3f} s")
    if record:
        print(f"positions written to {record}")
    return wins, draws, losses


def main():
    parser = argparse.ArgumentParser(description="Play two AIs against each other.")
    parser.add_argument("a", help="module name, e.g. Ingebot")
    parser.add_argument("b", help="module name, e.g. ai_random")
    parser.add_argument("--games", type=int, default=10)
    parser.add_argument("--time", type=float, default=0.5, help="seconds per move (time_limit)")
    parser.add_argument("--max-plies", type=int, default=300, help="draw after this many half-moves")
    parser.add_argument("--record", metavar="FILE.jsonl", help="append every position to this file")
    args = parser.parse_args()
    run(args.a, args.b, args.games, args.time, args.max_plies, args.record)


if __name__ == "__main__":
    main()
