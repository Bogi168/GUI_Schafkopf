"""The layout of the Android app. It is chosen when the GUI is imported, so
these tests run in a process of their own, together with those that hold for
every layout."""

import os
import subprocess
import sys
import threading
from pathlib import Path

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")

import pygame
import pytest

from system.gui import constants as c
from system.gui import renderer as renderer_module
from system.gui.renderer import GUIRenderer
from system.gui.state import CardSlideAnimation, PendingRequest
from tests.test_translations import _SCREENS

on_phone = pytest.mark.skipif(not c.IS_PHONE, reason="runs in the phone layout")

_TESTS_OF_EVERY_LAYOUT = ("test_phone.py", "test_gui_panels.py", "test_translations.py")


@pytest.mark.skipif(c.IS_PHONE, reason="this is the process it starts")
def test_the_phone_layout():
    tests = Path(__file__).parent
    result = subprocess.run(
        [sys.executable, "-m", "pytest", "-q", *(tests / t for t in _TESTS_OF_EVERY_LAYOUT)],
        env={**os.environ, c.PHONE_VARIABLE: "1"},
        cwd=tests.parent,
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, result.stdout[-4000:]


@pytest.fixture
def renderer(players) -> GUIRenderer:
    gui_renderer = GUIRenderer()
    gui_renderer.set_players(players)
    return gui_renderer


@pytest.mark.parametrize("screen", [(2712, 1220), (1220, 2712)])
@on_phone
def test_a_screen_that_nearly_fits_the_canvas_is_not_scaled(screen):
    assert renderer_module._android_window_size(screen) == (2712, 1220)


@pytest.mark.parametrize("screen", [(2400, 1080), (1920, 1080), (2360, 1640), (3200, 1440)])
@on_phone
def test_the_window_holds_the_canvas_and_has_the_shape_of_the_screen(screen):
    width, height = renderer_module._android_window_size(screen)

    assert width >= c.WINDOW_WIDTH * c.RENDER_SCALE
    assert height >= c.WINDOW_HEIGHT * c.RENDER_SCALE
    assert width / height == pytest.approx(screen[0] / screen[1], abs=0.01)


@on_phone
@pytest.mark.parametrize("screen", _SCREENS)
def test_all_buttons_lie_side_by_side_on_the_screen(
    renderer, players, team_two_players_1, screen, monkeypatch
):
    monkeypatch.setattr(GUIRenderer, "_pause", lambda *_args: None)
    _SCREENS[screen](renderer, players, team_two_players_1)

    renderer.table_view.draw((-1, -1))

    targets = renderer.table_view.hit_test()
    dialog = targets.menu_buttons + (
        targets.name_editor_buttons or targets.design_buttons
    )
    if not dialog:
        single = (targets.menu_button, targets.previous_round_button)
        dialog = targets.buttons + [button for button in single if button is not None]
    rects = [button.rect for button in dialog + targets.language_buttons]
    window = pygame.Rect(0, 0, c.WINDOW_WIDTH, c.WINDOW_HEIGHT)
    for index, rect in enumerate(rects):
        assert window.contains(rect)
        assert rect.collidelist(rects[index + 1 :]) == -1


@on_phone
@pytest.mark.parametrize("screen", ["DOUBLE_GAME_VALUE", "game mode", "color SAU"])
def test_questions_leave_the_cards_visible(
    renderer, players, team_two_players_1, screen
):
    _SCREENS[screen](renderer, players, team_two_players_1)

    renderer.table_view.draw((-1, -1))

    for button in renderer.table_view.hit_test().buttons:
        # The frame of the slate ends 36 units below its last button.
        assert button.rect.bottom + 36 < c.HAND_TOP


@on_phone
@pytest.mark.parametrize("screen", ["player_name", "name editor", "name of a bot"])
def test_names_are_written_above_the_keyboard(
    renderer, players, team_two_players_1, screen
):
    _SCREENS[screen](renderer, players, team_two_players_1)
    renderer.table_view.draw((-1, -1))

    targets = renderer.table_view.hit_test()
    for button in targets.buttons + targets.name_editor_buttons:
        assert button.rect.bottom < c.WINDOW_HEIGHT * 0.42


@on_phone
def test_a_finger_is_nowhere_once_it_let_go(renderer, monkeypatch):
    monkeypatch.setattr(pygame.mouse, "get_pos", lambda: (300, 200))

    monkeypatch.setattr(pygame.mouse, "get_pressed", lambda: (True, False, False))
    assert renderer._pointer_position() == (300, 200)

    monkeypatch.setattr(pygame.mouse, "get_pressed", lambda: (False, False, False))
    assert renderer._pointer_position() == (-1, -1)


@on_phone
def test_the_keyboard_writes_words_and_keys_only_control(renderer):
    renderer.state.pending = PendingRequest(kind="player_name")

    def key(key, unicode=""):
        renderer._handle_key(pygame.event.Event(pygame.KEYDOWN, key=key, unicode=unicode))

    # Android announces the same letter twice.
    key(pygame.K_r, "r")
    for text in ("r", "eserl", "x", "\n"):
        renderer._handle_key(pygame.event.Event(pygame.TEXTINPUT, text=text))
    key(pygame.K_BACKSPACE)
    assert renderer.table_view.text_input_value == "Reserl"

    key(pygame.K_RETURN, "\r")
    assert renderer._input_result == "Reserl"


@on_phone
def test_text_never_plays_a_card_or_opens_the_menu(renderer):
    renderer.state.pending = PendingRequest(kind="card", legal_mask=[True] * 8)

    renderer._handle_key(pygame.event.Event(pygame.TEXTINPUT, text="1"))

    assert renderer.state.pending is not None
    assert not renderer.state.menu_open


@on_phone
def test_the_back_button_opens_and_closes_the_menu(renderer):
    back = pygame.event.Event(pygame.KEYDOWN, key=pygame.K_AC_BACK, unicode="")

    renderer._handle_key(back)
    assert renderer.state.menu_open
    renderer._handle_key(back)
    assert not renderer.state.menu_open


@on_phone
def test_the_keyboard_is_only_there_while_a_name_is_written(renderer, monkeypatch):
    calls = []
    monkeypatch.setattr(pygame.key, "start_text_input", lambda: calls.append("open"))
    monkeypatch.setattr(pygame.key, "stop_text_input", lambda: calls.append("close"))
    renderer._show_or_hide_keyboard()
    assert calls == []

    renderer.state.pending = PendingRequest(kind="player_name")
    renderer.table_view.draw((-1, -1))
    renderer._show_or_hide_keyboard()
    renderer._show_or_hide_keyboard()
    assert calls == ["open"]

    # A tap on the line brings it back after the player put it away.
    renderer._handle_click(renderer.table_view.text_input_rect.center)
    assert calls == ["open", "open"]

    renderer.state.pending = None
    renderer._show_or_hide_keyboard()
    assert calls == ["open", "open", "close"]


@on_phone
def test_the_game_waits_while_another_app_is_in_front(renderer):
    renderer._in_foreground.clear()
    game = threading.Thread(target=renderer._pause, args=(0,), daemon=True)
    game.start()
    game.join(0.2)
    assert game.is_alive()

    renderer._in_foreground.set()
    game.join(2)
    assert not game.is_alive()


@on_phone
def test_a_picture_is_only_drawn_when_it_differs(
    renderer, players, eichel_ober, monkeypatch
):
    now = [1000.0]
    monkeypatch.setattr(renderer_module.time, "time", lambda: now[0])
    state = renderer.state
    nowhere = (-1, -1)

    def is_outdated(pointer=nowhere):
        return renderer._is_outdated(pointer)

    assert is_outdated()
    assert not is_outdated()

    # Lists, sets and dicts are changed in place, and players know their money.
    state.human_hand.append(eichel_ober)
    assert is_outdated()
    state.doubler_seats.add(1)
    assert is_outdated()
    state.game_choice_lamps[1] = "yes"
    assert is_outdated()
    players[2].money += 10
    assert is_outdated()
    assert is_outdated((300, 200))
    assert is_outdated()
    assert not is_outdated()

    state.sliding_card = CardSlideAnimation(0, eichel_ober, now[0], 0.2)
    assert is_outdated() and is_outdated()
    state.sliding_card = None
    assert is_outdated()
    assert not is_outdated()

    # Now and then anyway, in case Android lost the picture.
    now[0] += 1
    assert is_outdated()
    assert not is_outdated()


@on_phone
def test_whose_turn_it_is_pulses_without_drawing_all_the_time(renderer, monkeypatch):
    now = [1000.0]
    monkeypatch.setattr(renderer_module.time, "time", lambda: now[0])
    renderer.state.active_seat = c.BOTTOM
    pictures = 0
    colors = set()
    for step in range(60):
        now[0] = 1000.0 + step / 60
        if renderer._is_outdated((-1, -1)):
            pictures += 1
            colors.add(renderer.table_view._seat_highlight(c.BOTTOM))

    assert 15 <= pictures <= 25
    assert len(colors) > 8


@on_phone
def test_nothing_moves_behind_the_menu(renderer, eichel_ober, monkeypatch):
    now = [1000.0]
    monkeypatch.setattr(renderer_module.time, "time", lambda: now[0])
    renderer.state.active_seat = c.BOTTOM
    renderer.state.sliding_card = CardSlideAnimation(0, eichel_ober, now[0], 0.2)
    renderer.state.menu_open = True
    assert renderer._is_outdated((-1, -1))

    now[0] += 0.5
    assert not renderer._is_outdated((-1, -1))


@on_phone
def test_the_cursor_blinks_only_while_a_name_is_written(renderer, monkeypatch):
    monkeypatch.setattr(renderer_module.time, "time", lambda: 1000.0)
    ticks = [0]
    monkeypatch.setattr(pygame.time, "get_ticks", lambda: ticks[0])
    renderer._is_outdated((-1, -1))
    ticks[0] = 600
    assert not renderer._is_outdated((-1, -1))

    renderer._keyboard_open = True
    assert renderer._is_outdated((-1, -1))
    ticks[0] = 1100
    assert renderer._is_outdated((-1, -1))
