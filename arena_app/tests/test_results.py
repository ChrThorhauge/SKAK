"""results.py: bots list, scores, orientation, saving, the evolution rows."""

import datetime

import results


def finished_match(a, b, w, d, l, games=None, time_limit=1.0, complete=True, when=None):
    m = results.new_match(a, b, games if games is not None else w + d + l, time_limit, workers=1,
                          now=when or datetime.datetime(2026, 12, 17, 12, 0, 0))
    m.update(wins=w, draws=d, losses=l, complete=complete,
             standard=results.is_standard(m["games_planned"], time_limit))
    return m


def test_list_bots_finds_choose_move_in_natural_order(tmp_path):
    for name in ("Ingebot10", "Ingebot2", "Ingebot"):
        (tmp_path / f"{name}.py").write_text("def choose_move(game, time_limit):\n    pass\n")
    (tmp_path / "helpers.py").write_text("def something():\n    pass\n")
    (tmp_path / "_private.py").write_text("def choose_move(game, time_limit):\n    pass\n")
    assert results.list_bots(str(tmp_path)) == ["Ingebot", "Ingebot2", "Ingebot10"]


def test_real_models_folder_has_the_baseline():
    assert results.BASELINE in results.list_bots()


def test_standard_format():
    assert results.is_standard(100, 1.0)
    assert not results.is_standard(100, 0.5)
    assert not results.is_standard(50, 1.0)


def test_add_game_counts_from_a_and_sums_think_time():
    m = results.new_match("X", "Y", 3, 1.0, 1)
    think = {"a": {"total": 2.0, "moves": 4, "max": 0.9}, "b": {"total": 1.0, "moves": 4, "max": 0.4}}
    for a_score in (1, 0.5, 0):
        results.add_game(m, {"a_score": a_score, "think": think})
    assert (m["wins"], m["draws"], m["losses"]) == (1, 1, 1)
    assert m["think"]["a"] == {"total": 6.0, "moves": 12, "max": 0.9}
    assert results.think_summary(m["think"]["a"]) == (0.5, 0.9)


def test_stronger_bot_goes_left():
    assert results.oriented(finished_match("New", "Old", 60, 20, 20))[:2] == ("New", "Old")
    left, right, w, d, l = results.oriented(finished_match("New", "Old", 10, 20, 70))
    assert (left, right, w, d, l) == ("Old", "New", 70, 20, 10)     # counts flipped with it


def test_elo_and_margin():
    elo, low, high = results.elo_with_margin(40, 20, 40)
    assert elo == 0 and low < 0 < high and abs(low + high) < 1e-6
    assert results.elo_with_margin(100, 0, 0)[0] is None              # can't put a number on 100 %
    assert results.elo_difference(0.75) > 190


def test_save_and_load_roundtrip(tmp_path):
    path = str(tmp_path / "results" / "results.json")
    assert results.load(path) == []
    m = finished_match("A", "B", 1, 0, 0)
    results.save_match(m, path)
    m["wins"] = 5
    saved = results.save_match(m, path)                               # same id: replaced, not added
    assert len(saved) == 1 and results.load(path)[0]["wins"] == 5


def test_games_are_not_saved_only_the_counts(tmp_path):
    path = str(tmp_path / "results.json")
    m = results.new_match("X", "Y", 1, 1.0, 1)
    think = {"total": 1.0, "moves": 1, "max": 1.0}
    results.add_game(m, {"a_score": 1, "moves": ["e2e4"], "think": {"a": think, "b": think}})
    results.save_match(m, path)
    saved = results.load(path)[0]
    assert "games" not in saved
    assert (saved["wins"], saved["draws"], saved["losses"]) == (1, 0, 0)
    assert len(m["games"]) == 1                                       # the running match keeps them


def test_baseline_is_saved_and_kept_when_matches_are_saved(tmp_path):
    path = str(tmp_path / "results.json")
    assert results.get_baseline(path) == results.BASELINE           # nothing saved yet
    results.set_baseline("Ingebot2", path)
    results.save_match(finished_match("Ingebot3", "Ingebot2", 1, 0, 0), path)
    assert results.get_baseline(path) == "Ingebot2"
    assert len(results.load(path)) == 1


def test_switching_baseline_keeps_every_match_and_old_chart():
    t = datetime.datetime(2026, 12, 17)
    matches = [
        finished_match("Ingebot2", "Ingebot", 60, 20, 20, when=t),
        finished_match("Ingebot3", "Ingebot2", 55, 25, 20, when=t + datetime.timedelta(1)),
        finished_match("Ingebot2", "Ingebot4", 30, 20, 50, when=t + datetime.timedelta(2)),
    ]
    assert [r["bot"] for r in results.evolution(matches, "Ingebot")] == ["Ingebot2"]
    new = results.evolution(matches, "Ingebot2")      # the old baseline becomes the first row
    assert [(r["bot"], r["wins"], r["losses"]) for r in new] == [
        ("Ingebot", 20, 60), ("Ingebot3", 55, 20), ("Ingebot4", 50, 30)]


def test_evolution_uses_complete_standard_matches_from_the_versions_view():
    base = results.BASELINE
    t = datetime.datetime(2026, 12, 17)
    matches = [
        finished_match("Ingebot2", base, 55, 20, 25, when=t),
        finished_match(base, "Ingebot3", 20, 10, 70, when=t + datetime.timedelta(1)),  # baseline was A
        finished_match("Ingebot4", base, 5, 0, 5),                                     # custom: 10 games
        finished_match("Ingebot5", base, 50, 0, 0, games=100, complete=False),         # stopped early
        finished_match(base, base, 30, 40, 30),                                        # self-play
        finished_match("Ingebot2", "ai_random", 100, 0, 0),                            # no baseline
    ]
    rows = results.evolution(matches)
    assert [(r["bot"], r["wins"], r["draws"], r["losses"]) for r in rows] == [
        ("Ingebot2", 55, 20, 25),
        ("Ingebot3", 70, 10, 20),
    ]
