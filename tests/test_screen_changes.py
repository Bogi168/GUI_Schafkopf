"""Nothing else may flash up between two pages before the match."""

import os
import threading
import time
from unittest.mock import MagicMock

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")

import pytest

from schafkopf_classes.match_journal import MatchJournal, SavedMatch
from schafkopf_classes.Schafkopf import Schafkopf
from system.gui.renderer import GUIRenderer
from system.gui.table_view import TableView


def _answer(renderer, pending, start_over):
    state = renderer.state
    answers = {
        "continue_match": lambda: not start_over,
        "player_name": lambda: "Anna",
        "games": lambda: frozenset(state.settings_barred_games),
        "prices": lambda: dict(state.settings_prices),
    }
    renderer._submit(answers[pending.kind]())


@pytest.mark.parametrize("saved_match", [None, "start over", "continue"])
def test_the_table_appears_only_when_the_match_begins(tmp_path, monkeypatch, saved_match):
    match_file = tmp_path / "match.json"
    if saved_match is not None:
        match = SavedMatch("Anna", [0] * 4, 0, 10, 20, 30, None, frozenset())
        MatchJournal(renderer=MagicMock(), path=match_file).begin_hand(match)

    # Usually the gap between two pages is as short as a frame or two.
    request = GUIRenderer._request

    def slow_request(self, *args, **kwargs):
        time.sleep(0.05)
        return request(self, *args, **kwargs)

    monkeypatch.setattr(GUIRenderer, "_request", slow_request)
    tables = []
    draw_table = TableView._draw_table

    def noticed(self, mouse_pos):
        tables.append(self.state.match_running)
        draw_table(self, mouse_pos)

    monkeypatch.setattr(TableView, "_draw_table", noticed)

    renderer = GUIRenderer()
    schafkopf = Schafkopf(
        renderer=renderer, base_price=10, call_price=20, alone_price=30, match_file=match_file
    )
    monkeypatch.setattr(renderer, "_main_loop", lambda: None)
    renderer.run(schafkopf.main)
    state = renderer.state
    answered = []
    deadline = time.time() + 20
    while not tables or not tables[-1]:
        assert time.time() < deadline, f"No match after {answered}"
        renderer.table_view.draw((0, 0))
        # The window waits between two pictures as well.
        time.sleep(0.002)
        pending = state.pending
        if pending is not None:
            answered.append(pending.kind)
            _answer(renderer, pending, start_over=saved_match == "start over")

    assert answered == {
        None: ["player_name", "games", "prices"],
        "start over": ["continue_match", "player_name", "games", "prices"],
        "continue": ["continue_match"],
    }[saved_match]
    assert False not in tables


def test_a_crash_between_two_pages_is_shown(monkeypatch):
    renderer = GUIRenderer()
    monkeypatch.setattr(renderer, "_main_loop", lambda: None)

    def crash():
        renderer.ask_player_name()
        raise ZeroDivisionError

    renderer.run(crash)
    deadline = time.time() + 20
    while renderer.state.game_error is None:
        assert time.time() < deadline
        if renderer.state.pending is not None:
            renderer._submit("Anna")
        time.sleep(0.002)

    assert not renderer.state.is_changing_screen


def test_quitting_between_two_pages_shows_the_farewell():
    renderer = GUIRenderer()
    renderer.state.is_changing_screen = True

    renderer.render_farewell("Bye")

    assert not renderer.state.is_changing_screen
