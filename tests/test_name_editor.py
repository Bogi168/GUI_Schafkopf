"""Changing the player's name at the table."""

import os

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")

import pygame
import pytest

from card_classes.Cards import Cards
from system.gui import constants as c
from system.gui.painter import Painter
from system.gui.renderer import GUIRenderer
from system.gui.state import PendingRequest
from system.gui.table_view import TableView
from system.translations import Language


@pytest.fixture
def renderer(players) -> GUIRenderer:
    gui_renderer = GUIRenderer()
    players[0].player_name = "Anna"
    gui_renderer.set_players(players)
    return gui_renderer


def _targets(renderer):
    renderer.table_view.draw((0, 0))
    return renderer.table_view.hit_test()


def _open(renderer):
    renderer._handle_click(_targets(renderer).edit_name_button.rect.center)
    assert renderer.state.name_editor_open


def _click(renderer, value):
    buttons = {b.value: b for b in _targets(renderer).name_editor_buttons}
    renderer._handle_click(buttons[value].rect.center)


def _press(renderer, key, text=""):
    renderer._handle_key(pygame.event.Event(pygame.KEYDOWN, key=key, unicode=text))


def _write(renderer, name):
    for _ in range(20):
        _press(renderer, pygame.K_BACKSPACE)
    for letter in name:
        _press(renderer, ord(letter.lower()), letter)


@pytest.mark.parametrize("save", ["button", "enter"])
def test_a_new_name_is_used_everywhere(renderer, players, save):
    _open(renderer)
    assert renderer.table_view.text_input_value == "Anna"

    _write(renderer, "berta")
    if save == "button":
        _click(renderer, "save")
    else:
        _press(renderer, pygame.K_RETURN, "\r")

    assert not renderer.state.name_editor_open
    assert players[0].player_name == "Berta"
    assert renderer.state.seat_names[c.BOTTOM] == "Berta"


@pytest.mark.parametrize("leave", ["button", "escape"])
def test_the_old_name_stays_without_saving(renderer, players, leave):
    _open(renderer)
    _write(renderer, "Berta")
    if leave == "button":
        _click(renderer, "cancel")
    else:
        _press(renderer, pygame.K_ESCAPE)

    assert not renderer.state.name_editor_open
    assert not renderer.state.menu_open
    assert players[0].player_name == "Anna"
    assert renderer.state.seat_names[c.BOTTOM] == "Anna"


def test_an_empty_name_cannot_be_saved(renderer, players):
    _open(renderer)
    _write(renderer, " ")

    _click(renderer, "save")
    _press(renderer, pygame.K_RETURN, "\r")

    assert renderer.state.name_editor_open
    assert players[0].player_name == "Anna"


def test_writing_a_name_plays_no_card(renderer):
    renderer.state.human_hand = Cards().deck[:8]
    pending = PendingRequest(kind="card", legal_mask=[True] * 8)
    renderer.state.pending = pending
    _open(renderer)

    _press(renderer, pygame.K_1, "1")
    for rect in _targets(renderer).card_rects:
        renderer._handle_click(rect.center)
    _click(renderer, "save")

    assert renderer.state.pending is pending
    assert renderer.state.seat_names[c.BOTTOM] == "Anna1"
    # Afterwards the keys belong to the cards again.
    _press(renderer, pygame.K_1, "1")
    assert renderer.state.pending is None


@pytest.mark.parametrize("kind", ["player_name", "games", "prices"])
def test_the_name_is_edited_at_the_table_only(renderer, kind):
    assert _targets(renderer).edit_name_button is not None

    renderer.state.settings_prices = {"Base": 10, "Call": 20, "Alone": 30}
    renderer.state.pending = PendingRequest(kind=kind)
    assert _targets(renderer).edit_name_button is None


@pytest.mark.parametrize("name", ["Anna", "W" * 20])
@pytest.mark.parametrize("language", list(Language))
def test_the_hint_which_card_to_play_keeps_clear_of_the_name(
    renderer, monkeypatch, name, language
):
    state = renderer.state
    state.language = language
    state.seat_names[c.BOTTOM] = name
    state.doubler_seats = state.shooter_seats = {c.BOTTOM}
    state.human_hand = Cards().deck[:8]
    state.pending = PendingRequest(
        kind="card", title="Choose a card to play", legal_mask=[True] * 8
    )
    hints = []
    draw_text = Painter.text

    def recording(self, text, font, color, pos, anchor="center"):
        width = draw_text(self, text, font, color, pos, anchor)
        if "8" in text and pos[1] == c.SEAT_NAME_POS[c.BOTTOM][1]:
            hints.append((pos[0] - width / 2, pos[0] + width / 2))
        return width

    marks = []
    draw_mark = TableView._draw_mark_disc

    def recording_mark(self, center, color):
        marks.append(center[0] + 15)
        draw_mark(self, center, color)

    monkeypatch.setattr(Painter, "text", recording)
    monkeypatch.setattr(TableView, "_draw_mark_disc", recording_mark)
    pencil = _targets(renderer).edit_name_button.rect

    [(left, right)] = hints
    assert len(marks) == 2
    assert pencil.right < max(marks) < left
    assert right < c.SLATE_RECT.left
