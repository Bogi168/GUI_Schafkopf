"""Starting a new match from the menu while a hand is being played."""

import os
import threading
import time

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")

import pytest

from player_classes import game_evaluation, lookahead
from schafkopf_classes.Schafkopf import Schafkopf
from system.custom_exceptions import MatchAbandonedError
from system.gui import renderer as gui
from system.gui.renderer import GUIRenderer
from system.gui.state import PendingRequest
from system.Renderer import PlayAgainDecision, YesNoKind
from system.translations import Language


@pytest.fixture
def renderer(players) -> GUIRenderer:
    gui_renderer = GUIRenderer()
    gui_renderer.set_players(players)
    return gui_renderer


def _menu(renderer):
    renderer.state.menu_open = True
    renderer.table_view.draw((0, 0))
    return {b.value: b for b in renderer.table_view.hit_test().menu_buttons}


def test_the_menu_offers_a_new_match_only_during_a_match(renderer):
    assert list(_menu(renderer)) == ["resume", "design", "quit"]

    renderer.state.match_running = True
    assert list(_menu(renderer)) == ["resume", "design", "new_match", "quit"]


def test_the_match_runs_from_the_first_shuffle_to_the_next_settings(
    renderer, monkeypatch
):
    monkeypatch.setattr(GUIRenderer, "_pause", lambda *_args: None)
    monkeypatch.setattr(renderer, "_request", lambda **_kwargs: frozenset())

    renderer.render_shuffle_cards()
    assert renderer.state.match_running
    renderer.ask_barred_games([], frozenset())
    assert not renderer.state.match_running

    renderer.render_shuffle_cards()
    renderer.render_farewell("Bye")
    assert not renderer.state.match_running


def test_a_new_match_cuts_a_pause_short(renderer):
    renderer.state.match_running = True
    renderer._handle_click(_menu(renderer)["new_match"].rect.center)
    assert not renderer.state.menu_open

    started = time.time()
    with pytest.raises(MatchAbandonedError):
        renderer._pause(30)

    assert time.time() - started < 5
    # Only the match that was running is left.
    renderer._pause(0)


@pytest.mark.parametrize("answer", ["resume", "new_match"])
def test_the_game_stands_still_while_the_menu_is_open(renderer, answer):
    renderer.state.match_running = True
    buttons = _menu(renderer)
    ended = []

    def play():
        try:
            renderer._pause(0)
            ended.append("resume")
        except MatchAbandonedError:
            ended.append("new_match")

    thread = threading.Thread(target=play, daemon=True)
    thread.start()
    thread.join(timeout=0.3)
    assert thread.is_alive()

    renderer._handle_click(buttons[answer].rect.center)
    thread.join(timeout=5)
    assert ended == [answer]


def test_a_new_match_ends_an_open_question_and_clears_the_table(renderer, player_1):
    state = renderer.state
    state.match_running = True
    state.language = Language.ENGLISH
    state.current_game_mode = "Solo"
    state.doubler_seats = {1}
    names = list(state.seat_names)
    raised = []

    def ask():
        try:
            renderer.ask_yes_no(player=player_1, kind=YesNoKind.SHOOT)
        except MatchAbandonedError as error:
            raised.append(error)

    thread = threading.Thread(target=ask, daemon=True)
    thread.start()
    _wait_for(lambda: state.pending is not None)
    renderer._handle_click(_menu(renderer)["new_match"].rect.center)
    thread.join(timeout=5)

    assert len(raised) == 1
    assert state.pending is None
    assert state.current_game_mode is None
    assert state.doubler_seats == set()
    assert state.language is Language.ENGLISH
    assert state.seat_names == names


def test_nothing_is_abandoned_without_a_match(renderer):
    renderer._abandon_match()

    renderer._pause(0)


def _wait_for(condition):
    deadline = time.time() + 20
    while not condition():
        assert time.time() < deadline, "The game thread is stuck."
        time.sleep(0.002)


def _answer(renderer, pending: PendingRequest):
    """Something legal for every question."""

    state = renderer.state
    answers = {
        "player_name": lambda: "Anna",
        "games": lambda: frozenset(state.settings_barred_games),
        "prices": lambda: dict(state.settings_prices),
        "card": lambda: pending.legal_mask.index(True),
        "play_again": lambda: PlayAgainDecision.QUIT,
    }
    renderer._submit(
        answers[pending.kind]() if pending.kind in answers else pending.options[-1][1]
    )


@pytest.mark.parametrize("moment", ["dealing", "yes_no", "card", "play_again"])
def test_a_whole_match_can_be_played_after_an_abandoned_one(moment, monkeypatch):
    """The real game on its own thread, abandoned at different moments."""

    for name in dir(gui):
        if name.endswith(("_DURATION", "_DELAY", "_HIGHLIGHT")):
            monkeypatch.setattr(gui, name, 0.002)
    monkeypatch.setattr(gui.random, "uniform", lambda *_args: 0.0)
    monkeypatch.setattr(lookahead, "_IMAGINED_HANDS", 4)
    monkeypatch.setattr(game_evaluation, "_IMAGINED_DEALS", 4)
    renderer = GUIRenderer()
    state = renderer.state
    schafkopf = Schafkopf(renderer=renderer, base_price=10, call_price=20, alone_price=30)
    errors = []

    def play():
        try:
            schafkopf.main()
        except BaseException as error:
            errors.append(error)

    thread = threading.Thread(target=play, daemon=True)
    thread.start()
    seen = []
    abandoned = False
    deadline = time.time() + 60
    while thread.is_alive():
        assert time.time() < deadline, f"The game thread is stuck after {seen}."
        with renderer.lock:
            pending = state.pending
            is_dealing = state.dealing_card is not None
            is_moment = moment == "dealing" and is_dealing
            is_moment |= pending is not None and pending.kind == moment
            if is_moment and not abandoned:
                abandoned = True
                for player in schafkopf.players:
                    player.money = 70
                renderer._abandon_match()
                seen.append("abandoned")
                continue
            if pending is not None and not renderer._match_abandoned.is_set():
                seen.append(pending.kind)
                if abandoned and pending.kind == "games":
                    assert [player.money for player in schafkopf.players] == [0] * 4
                    assert state.hand_sizes == [0] * 4
                    assert state.center_cards == []
                if not abandoned and pending.kind == "play_again":
                    # Nobody played, so the moment is yet to come.
                    renderer._submit(PlayAgainDecision.PLAY_AGAIN)
                else:
                    _answer(renderer, pending)
        time.sleep(0.0005)

    assert not errors
    # The new match starts with the games, not with the name, and goes on to the end.
    after = seen[seen.index("abandoned") + 1 :]
    assert after[0] == "games"
    assert after[-1] == "play_again"
    assert "player_name" not in after
    assert sum(player.money for player in schafkopf.players) == 0
