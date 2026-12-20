# SKAK

Skak is Danish for chess. This is my chess project in Python: the rules, a window to play in, and bots
that I try to make stronger. The goal is a bot that searches deep and still moves fast.

I write the engine and the bots myself to learn how it works. The graphics, the web version and the
arena are mostly vibecoded.

## Play

You need Python, pygame and numpy.

```
python -m pip install pygame numpy
python main.py
```

Run it from this folder, or it can't find the pictures. You play white against Ingebot2.
Change it at the top of `main.py`:

```python
WHITE_IS_HUMAN = True
BLACK_IS_HUMAN = False   # both True = two players, both False = the computer plays itself
AI_TIME_LIMIT = 5        # seconds per computer move
```

Drag the pieces or click them. **Z** = undo, **M** = sound on/off, **P** = switch piece set.

## The bots

They are in `models/`:

- **ai_random**: plays a random legal move. Easy to beat.
- **Ingebot**: the first real one, looks 2 moves ahead (one each). The others are measured against her.
- **Ingebot2**: the newest. Negamax with alpha-beta, and iterative deepening, so she searches deeper
  until the time runs out.

To make a new bot, copy the newest one and change the copy. It needs a `choose_move(game, time_limit)`.

## Bot against bot

```
python arena_app/app.py
```

Pick two bots and watch them play. A standard match is 100 games with 1 s per move, and the results are
saved, so I can see if a new version really is better. More in [arena_app/README.md](arena_app/README.md).

## Play with friends in the browser

There is also a web version for friends on the same Wi-Fi, with accounts, clock, chat and ratings.
How to start it is in [web/README.md](web/README.md).

Set `DEV_ADMIN_BYPASS = False` in `web/config.py` before others connect. If not, anyone can log in as admin
without a password.

## What is where

| | |
|---|---|
| `Engine.py` | The rules: legal moves, check, castling, en passant, promotion, draw by repetition |
| `main.py` | The game window |
| `vibecode_ui.py` | How the window looks, and the sounds |
| `models/` | The bots |
| `arena_app/` | Bot against bot |
| `web/` | The browser version |
| `engine_tests/` | Checks that the engine is right, and how fast it is. See [its README](engine_tests/README.md) |
| `News.txt` | What is new in each version |
| `TODO.py` | What I want to do next |

## Still missing

- The 50 move rule
- Draw by insufficient material
