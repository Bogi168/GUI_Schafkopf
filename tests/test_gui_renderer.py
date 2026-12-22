import os
import threading
import time

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")

from unittest.mock import MagicMock

import pygame
import pytest

from card_classes.Cards import Color
from game_classes.game_modes.GameRegistry import GameRegistry
from game_classes.game_modes.Sauspiel import Sauspiel
from game_classes.game_modes.Wenz import Wenz
from player_classes.Player import Bot
from system.gui import constants as c
from system.gui.renderer import GUIRenderer
from system.gui.state import (
    CardSlideAnimation,
    DealAnimation,
    PendingRequest,
    PlayedCardEntry,
    SwapAnimation,
    TrickCollectAnimation,
)
from system.gui.widgets import wrap_text
from system.Renderer import ColorChoiceKind, GameResult, PlayAgainDecision, YesNoKind
from system.translations import Language
from system.text import (
    no_game_phrase,
    prompt_ask_for_hochzeit,
    prompt_ask_for_ramsch,
    prompt_ask_player_shoots,
)


@pytest.fixture
def renderer(players, monkeypatch) -> GUIRenderer:
    monkeypatch.setattr("system.gui.renderer.GUIRenderer._pause", lambda *_args: None)
    gui_renderer = GUIRenderer()
    gui_renderer.set_players(players)
    return gui_renderer


def test_render_trick_winner_stores_previous_round_cards(
    renderer, players, eichel_sau, gruen_sau, herz_sau, schellen_sau
):
    entries = [
        PlayedCardEntry(seat=0, card=eichel_sau),
        PlayedCardEntry(seat=1, card=gruen_sau),
        PlayedCardEntry(seat=2, card=herz_sau),
        PlayedCardEntry(seat=3, card=schellen_sau),
    ]
    renderer.state.center_cards = list(entries)

    renderer.render_trick_winner(winner=players[0])

    assert renderer.state.previous_round_cards == entries
    assert renderer.state.center_cards == []


def test_render_trick_winner_overwrites_older_round(
    renderer, players, eichel_sau, gruen_sau, herz_sau, schellen_sau, eichel_ten
):
    renderer.state.previous_round_cards = [PlayedCardEntry(seat=0, card=eichel_sau)]
    new_entries = [PlayedCardEntry(seat=1, card=eichel_ten)]
    renderer.state.center_cards = list(new_entries)

    renderer.render_trick_winner(winner=players[0])

    assert renderer.state.previous_round_cards == new_entries


def test_render_game_result_resets_previous_round(renderer, players, eichel_sau):
    renderer.state.previous_round_cards = [PlayedCardEntry(seat=0, card=eichel_sau)]
    renderer.state.show_previous_round = True

    renderer.render_game_result(
        result=GameResult(
            most_point_teams=[],
            winners=[],
            game_value=0,
            game_value_breakdown="",
            players=players,
        )
    )

    assert renderer.state.previous_round_cards == []
    assert renderer.state.show_previous_round is False


def test_render_game_result_resets_game_mode_badge(renderer, players):
    renderer.state.current_game_mode = "Sauspiel"
    renderer.state.current_game_mode_chooser_seat = 0
    renderer.state.current_game_mode_detail = "Eichel Sau"
    renderer.state.current_game_mode_detail_color = Color.EICHEL

    renderer.render_game_result(
        result=GameResult(
            most_point_teams=[],
            winners=[],
            game_value=0,
            game_value_breakdown="",
            players=players,
        )
    )

    assert renderer.state.current_game_mode is None
    assert renderer.state.current_game_mode_chooser_seat is None
    assert renderer.state.current_game_mode_detail is None
    assert renderer.state.current_game_mode_detail_color is None


def test_render_game_mode_none_resets_previous_round(renderer, eichel_sau):
    renderer.state.previous_round_cards = [PlayedCardEntry(seat=0, card=eichel_sau)]
    renderer.state.show_previous_round = True

    renderer.render_game_mode(game_mode_name=None, chooser=None)

    assert renderer.state.previous_round_cards == []
    assert renderer.state.show_previous_round is False


def test_slate_names_the_hochzeit_partner(renderer, player_1, player_2, monkeypatch):
    renderer.state.language = Language.ENGLISH
    renderer.state.seat_names = ["Anna", "Bot 1", "Bot 2", "Bot 3"]
    texts = []
    draw_text = renderer.table_view.paint.text
    monkeypatch.setattr(
        renderer.table_view.paint,
        "text",
        lambda text, *args, **kwargs: texts.append(text) or draw_text(text, *args, **kwargs),
    )

    renderer.render_game_mode("Hochzeit", chooser=player_1, partner=player_2)
    renderer.table_view.draw((0, 0))
    assert "Anna plays with Bot 1" in texts

    # Long names continue on a second line.
    renderer.state.seat_names[0] = "Maximiliane"
    renderer.table_view.draw((0, 0))
    assert "Maximiliane plays" in texts and "with Bot 1" in texts

    # Nobody may learn the partner in a Sauspiel, not even from an old Hochzeit.
    texts.clear()
    renderer.render_game_mode("Sauspiel", chooser=player_1)
    renderer.table_view.draw((0, 0))
    assert "Maximiliane plays" in texts
    assert not any("with" in text for text in texts)


def test_render_game_mode_none_shows_pending_lamps_for_bots(renderer):
    renderer.render_game_mode(game_mode_name=None, chooser=None)

    assert renderer.state.game_choice_lamps == {
        c.LEFT: "pending",
        c.TOP: "pending",
        c.RIGHT: "pending",
    }


def test_render_want_to_play_decision_sets_lamp_color(renderer, player_2, player_3):
    renderer.render_game_mode(game_mode_name=None, chooser=None)

    renderer.render_want_to_play_decision(player=player_2, wants_to_play=True)
    renderer.render_want_to_play_decision(player=player_3, wants_to_play=False)

    assert renderer.state.game_choice_lamps[c.LEFT] == "yes"
    assert renderer.state.game_choice_lamps[c.TOP] == "no"


def test_render_want_to_play_decision_ignores_human_seat(renderer, player_1):
    renderer.render_game_mode(game_mode_name=None, chooser=None)

    renderer.render_want_to_play_decision(player=player_1, wants_to_play=True)

    assert c.BOTTOM not in renderer.state.game_choice_lamps


def test_render_double_game_value_decision_announces_when_doubling(renderer, player_2):
    calls = []
    renderer._announce_choice = lambda *args, **kwargs: calls.append((args, kwargs))

    renderer.render_double_game_value_decision(player=player_2, doubles=True)

    assert calls == [(("Testplayer 2 doubles the game value!",), {})]


def test_render_double_game_value_decision_silent_when_not_doubling(renderer, player_2):
    calls = []
    renderer._announce_choice = lambda *args, **kwargs: calls.append((args, kwargs))

    renderer.render_double_game_value_decision(player=player_2, doubles=False)

    assert calls == []


def test_render_shoot_decision_announces_when_shooting(renderer, player_2):
    calls = []
    renderer._announce_choice = lambda *args, **kwargs: calls.append((args, kwargs))

    renderer.render_shoot_decision(player=player_2, shoots=True)

    assert calls == [(("Testplayer 2 shoots!",), {})]


def test_render_shoot_decision_announces_when_shooting_back(renderer, player_2):
    calls = []
    renderer._announce_choice = lambda *args, **kwargs: calls.append((args, kwargs))

    renderer.render_shoot_decision(player=player_2, shoots=True, is_shoot_back=True)

    assert calls == [(("Testplayer 2 shoots back!",), {})]


def test_doubling_and_shooting_leave_marks_until_the_next_shuffle(
    renderer, player_1, player_2, player_3, monkeypatch
):
    monkeypatch.setattr("system.gui.renderer.GUIRenderer._pause", lambda *_args: None)
    renderer._announce_choice = lambda *args, **kwargs: None
    state = renderer.state

    renderer.render_double_game_value_decision(player=player_1, doubles=True)
    renderer.render_double_game_value_decision(player=player_2, doubles=False)
    renderer.render_shoot_decision(player=player_2, shoots=True)
    renderer.render_shoot_decision(player=player_3, shoots=False, is_shoot_back=True)
    renderer.render_shoot_decision(player=player_1, shoots=True, is_shoot_back=True)

    assert state.doubler_seats == {c.BOTTOM}
    assert state.shooter_seats == {c.BOTTOM, c.LEFT}

    # They outlast the choice of a game, but not the hand.
    renderer.render_game_mode(game_mode_name="Solo", chooser=player_1)
    assert state.doubler_seats and state.shooter_seats
    renderer.render_shuffle_cards()
    assert not state.doubler_seats and not state.shooter_seats


@pytest.mark.parametrize("seat", [c.BOTTOM, c.LEFT, c.TOP, c.RIGHT])
@pytest.mark.parametrize("marks", ["doubler_seats", "shooter_seats"])
def test_marks_are_drawn_for_every_seat(renderer, seat, marks):
    def picture():
        renderer.table_view.draw((0, 0))
        return pygame.image.tobytes(renderer.canvas, "RGB")

    without_mark = picture()
    getattr(renderer.state, marks).add(seat)

    assert picture() != without_mark


def test_render_shoot_decision_silent_when_not_shooting(renderer, player_2):
    calls = []
    renderer._announce_choice = lambda *args, **kwargs: calls.append((args, kwargs))

    renderer.render_shoot_decision(player=player_2, shoots=False)

    assert calls == []


def test_render_game_mode_with_game_hides_lamps(renderer):
    renderer.render_game_mode(game_mode_name=None, chooser=None)

    renderer.render_game_mode(game_mode_name="Sauspiel", chooser=None)

    assert renderer.state.game_choice_lamps == {}


def test_render_no_game_message_hides_lamps(renderer):
    renderer.render_game_mode(game_mode_name=None, chooser=None)

    renderer.render(message=no_game_phrase)

    assert renderer.state.game_choice_lamps == {}


def test_draw_bot_seat_with_lamp_does_not_crash(renderer):
    renderer.render_game_mode(game_mode_name=None, chooser=None)

    renderer.table_view.draw((0, 0))


# ---------------------------------------------------------------------------
# pre-game stakes settings screen
# ---------------------------------------------------------------------------


def test_prices_steppers_adjust_and_start_submits(renderer):
    renderer.state.settings_prices = {"Base": 10, "Call": 20, "Alone": 30}
    renderer.state.pending = PendingRequest(kind="prices", title="Set the stakes (cents)")
    renderer.table_view.draw((0, 0))
    buttons = {b.value: b for b in renderer.table_view.hit_test().buttons}

    # Two +5 steps raise Base from 10 to 20.
    renderer._handle_click(buttons[("price", "Base", 5)].rect.center)
    renderer._handle_click(buttons[("price", "Base", 5)].rect.center)
    assert renderer.state.settings_prices["Base"] == 20

    # Start submits the current stakes.
    renderer._handle_click(buttons["start_game"].rect.center)
    assert renderer._input_result == {"Base": 20, "Call": 20, "Alone": 30}
    assert renderer.state.pending is None


def _click_setting(renderer, value):
    renderer.table_view.draw((0, 0))
    buttons = {b.value: b for b in renderer.table_view.hit_test().buttons}
    renderer._handle_click(buttons[value].rect.center)


def test_ramsch_limit_can_be_switched_on_changed_and_off(renderer):
    state = renderer.state
    state.settings_prices = {"Base": 10, "Call": 20, "Alone": 30}
    state.pending = PendingRequest(kind="prices")
    renderer.table_view.draw((0, 0))
    values = [b.value for b in renderer.table_view.hit_test().buttons]
    assert ("ramsch_limit", "up") not in values  # nothing to change yet

    _click_setting(renderer, ("ramsch_limit", "on"))
    assert state.settings_ramsch_limit == 120
    _click_setting(renderer, ("ramsch_limit", "up"))
    _click_setting(renderer, ("ramsch_limit", "on"))  # keeps the amount
    assert state.settings_ramsch_limit == 130
    _click_setting(renderer, ("ramsch_limit", "off"))
    assert state.settings_ramsch_limit is None


@pytest.mark.parametrize(
    "limit, change, expected",
    [
        (190, "up", 200),
        (200, "up", 250),
        (250, "down", 200),
        (200, "down", 190),
        (220, "up", 250),
        (220, "down", 200),
        (c.RAMSCH_LIMIT_MIN, "down", c.RAMSCH_LIMIT_MIN),
        (c.RAMSCH_LIMIT_MAX, "up", c.RAMSCH_LIMIT_MAX),
    ],
)
def test_ramsch_limit_steps(renderer, limit, change, expected):
    renderer.state.settings_ramsch_limit = limit

    renderer._change_ramsch_limit(change)

    assert renderer.state.settings_ramsch_limit == expected


@pytest.mark.parametrize("limit", [None, 250])
def test_ask_prices_returns_the_ramsch_limit(renderer, limit):
    def choose(**kwargs):
        assert renderer.state.settings_ramsch_limit == 90
        renderer.state.settings_ramsch_limit = limit
        return renderer.state.settings_prices

    renderer._request = choose

    assert renderer.ask_prices(10, 20, 30, 90) == (10, 20, 30, limit)


def test_prices_stepper_clamps_to_minimum(renderer):
    renderer.state.settings_prices = {"Base": c.STAKE_MIN, "Call": 20, "Alone": 30}
    renderer.state.pending = PendingRequest(kind="prices")
    renderer.table_view.draw((0, 0))
    buttons = {b.value: b for b in renderer.table_view.hit_test().buttons}

    renderer._handle_click(buttons[("price", "Base", -5)].rect.center)

    assert renderer.state.settings_prices["Base"] == c.STAKE_MIN


# ---------------------------------------------------------------------------
# games that may be played
# ---------------------------------------------------------------------------


def test_games_are_crossed_out_and_brought_back(renderer):
    state = renderer.state
    state.settings_games = GameRegistry.all_games()
    state.settings_barred_games = {Wenz}
    state.pending = PendingRequest(kind="games")
    renderer.table_view.draw((0, 0))
    buttons = renderer.table_view.hit_test().buttons
    assert [b.value for b in buttons if b.crossed_out] == [Wenz]
    assert all(b.rect.bottom < c.WINDOW_HEIGHT for b in buttons)
    for index, button in enumerate(buttons):
        assert button.rect.collidelist([b.rect for b in buttons[index + 1 :]]) == -1

    _click_setting(renderer, Wenz)
    _click_setting(renderer, Sauspiel)
    assert state.settings_barred_games == {Sauspiel}
    assert state.pending is not None

    _click_setting(renderer, "continue")
    assert renderer._input_result == frozenset({Sauspiel})
    assert state.pending is None


def test_at_least_one_game_has_to_be_left(renderer):
    state = renderer.state
    state.settings_games = [Sauspiel, Wenz]
    state.settings_barred_games = {Sauspiel, Wenz}
    state.pending = PendingRequest(kind="games")

    _click_setting(renderer, "continue")
    assert state.pending is not None

    _click_setting(renderer, Wenz)
    _click_setting(renderer, "continue")
    assert renderer._input_result == frozenset({Sauspiel})


def test_asking_for_games_shows_the_previous_choice(renderer):
    def answer(kind):
        assert kind == "games"
        assert renderer.state.settings_games == [Sauspiel, Wenz]
        return frozenset(renderer.state.settings_barred_games)

    renderer._request = answer

    barred = frozenset({Wenz})
    assert renderer.ask_barred_games([Sauspiel, Wenz], barred) == barred


# ---------------------------------------------------------------------------
# in-game menu
# ---------------------------------------------------------------------------


def test_menu_button_opens_menu(renderer):
    renderer.table_view.draw((0, 0))

    renderer._handle_click(c.MENU_BUTTON_RECT.center)

    assert renderer.state.menu_open is True


def test_menu_resume_closes_menu(renderer):
    renderer.state.menu_open = True
    renderer.table_view.draw((0, 0))
    buttons = {b.value: b for b in renderer.table_view.hit_test().menu_buttons}

    renderer._handle_click(buttons["resume"].rect.center)

    assert renderer.state.menu_open is False


@pytest.mark.parametrize("kind", [None, "player_name", "yes_no", "card"])
def test_menu_quit_says_goodbye_before_the_window_closes(renderer, monkeypatch, kind):
    if kind is not None:
        renderer.state.pending = PendingRequest(kind=kind, title="Enter your name")
    renderer.state.menu_open = True
    renderer.table_view.draw((0, 0))
    buttons = {b.value: b for b in renderer.table_view.hit_test().menu_buttons}

    renderer._handle_click(buttons["quit"].rect.center)

    assert renderer.state.menu_open is False
    assert renderer._closing_time > time.time() + 1
    drawn = []
    monkeypatch.setattr(
        renderer.table_view.paint, "text", lambda text, *_args, **_kwargs: drawn.append(text)
    )
    renderer.table_view.draw((0, 0))
    assert drawn == ["Danke fürs Mitspielen!", "Bis zum nächsten Mal!"]


@pytest.mark.parametrize("skip", ["click", "key"])
def test_the_farewell_can_be_skipped_but_not_by_a_double_click(renderer, skip):
    def press():
        if skip == "click":
            renderer._handle_click((5, 5))
        else:
            renderer._handle_key(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_ESCAPE))

    renderer.render_farewell("Bye")
    press()
    assert renderer._closing_time > time.time() + 1

    renderer._closing_time -= 1
    press()
    assert renderer._closing_time <= time.time()
    assert not renderer.state.menu_open


def test_escape_key_toggles_menu(renderer):
    event = pygame.event.Event(pygame.KEYDOWN, key=pygame.K_ESCAPE)

    renderer._handle_key(event)
    assert renderer.state.menu_open is True

    renderer._handle_key(event)
    assert renderer.state.menu_open is False


def test_open_menu_swallows_other_clicks(renderer, eichel_sau):
    # A card play is pending, but the menu is open: clicking a card must not
    # submit it.
    renderer.state.human_hand = [eichel_sau]
    renderer.state.pending = PendingRequest(kind="card", legal_mask=[True])
    renderer.state.menu_open = True
    renderer.table_view.draw((0, 0))
    card_rect = renderer.table_view._hand_card_rects(1)[0]

    renderer._input_result = "untouched"
    renderer._handle_click(card_rect.center)

    assert renderer._input_result == "untouched"


# ---------------------------------------------------------------------------
# play-again screen
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("decision", list(PlayAgainDecision))
def test_ask_play_again_returns_decision_and_keeps_money(
    renderer, players, monkeypatch, decision
):
    for player in players:
        player.money = 50
    monkeypatch.setattr(renderer, "_request", lambda **_kwargs: decision)

    assert renderer.ask_play_again() is decision
    # Resetting balances is the game's job, not the renderer's.
    assert all(player.money == 50 for player in players)


# ---------------------------------------------------------------------------
# resizable / fullscreen display scaling
# ---------------------------------------------------------------------------


def test_to_canvas_maps_window_to_canvas_coordinates(renderer):
    renderer._canvas_scale = 0.5
    renderer._canvas_offset = (100, 50)

    # The top-left of the drawn area maps to the canvas origin.
    assert renderer._to_canvas((100, 50)) == (0, 0)
    # A window point maps back through the offset and scale.
    assert renderer._to_canvas((300, 150)) == (400, 200)


def test_present_letterboxes_and_records_scale(renderer, monkeypatch):
    monkeypatch.setattr("system.gui.renderer.pygame.display.flip", lambda: None)
    # A tall window relative to the canvas: width is the limit.
    renderer._window = pygame.Surface((c.WINDOW_WIDTH // 2, c.WINDOW_HEIGHT))

    renderer._present()

    assert renderer._canvas_scale == pytest.approx(0.5)
    # The half-height canvas is centered vertically in the window.
    assert renderer._canvas_offset == (0, c.WINDOW_HEIGHT // 4)


def test_toggle_fullscreen_round_trips(renderer, monkeypatch):
    calls = []
    surface = renderer._window
    monkeypatch.setattr(
        "system.gui.renderer.pygame.display.set_mode",
        lambda size, flags=0: calls.append((size, flags)) or surface,
    )

    assert renderer._fullscreen is False
    renderer._toggle_fullscreen()
    assert renderer._fullscreen is True
    assert calls[-1] == ((0, 0), pygame.FULLSCREEN)

    renderer._toggle_fullscreen()
    assert renderer._fullscreen is False
    assert calls[-1] == (renderer._windowed_size, pygame.RESIZABLE)


# ---------------------------------------------------------------------------
# fonts
# ---------------------------------------------------------------------------


def test_bundled_fonts_load_and_render(renderer):
    fonts = renderer.fonts
    for font in (
        fonts.announcement,
        fonts.title,
        fonts.heading,
        fonts.body,
        fonts.small,
        fonts.card_type,
        fonts.button,
        fonts.name,
    ):
        surface = font.render("Schafkopf", True, c.TEXT_DARK)
        assert surface.get_width() > 0
        assert surface.get_height() > 0


# ---------------------------------------------------------------------------
# whose-turn indicator
# ---------------------------------------------------------------------------


def test_render_played_card_marks_bot_seat_active_then_clears(
    renderer, players, eichel_sau, monkeypatch
):
    # A real Bot seated at seat 1 (LEFT); only bots get the "thinking" delay.
    bot = Bot(
        bot_name="Testplayer 2",
        renderer=MagicMock(),
        game_decision_validator=MagicMock(),
    )
    renderer.set_players([players[0], bot, players[2], players[3]])
    captured = []
    monkeypatch.setattr(
        "system.gui.renderer.GUIRenderer._pause",
        lambda *_args: captured.append(renderer.state.active_seat),
    )

    renderer.render_played_card(player=bot, card=eichel_sau)

    # The seat is active while the bot "thinks" (first sleep); by the time
    # the card slides in (second sleep) the turn highlight is already off.
    assert captured[0] == c.LEFT
    assert renderer.state.active_seat is None


def test_seats_keyed_by_identity_not_name(player_1, player_3, player_4, monkeypatch):
    # The human may pick a name that collides with a bot ("Bot 1"); seats
    # must still be assigned per player object, not per name.
    monkeypatch.setattr("system.gui.renderer.GUIRenderer._pause", lambda *_args: None)
    gui_renderer = GUIRenderer()
    human = player_1
    human.player_name = "Bot 1"
    bot = Bot(
        bot_name="Bot 1",
        renderer=MagicMock(),
        game_decision_validator=MagicMock(),
    )
    gui_renderer.set_players([human, bot, player_3, player_4])

    assert gui_renderer._ensure_seat(human) == c.BOTTOM
    assert gui_renderer._ensure_seat(bot) == c.LEFT


def test_ask_card_marks_human_seat_active(renderer, player_1, monkeypatch):
    monkeypatch.setattr(renderer, "_request", lambda **_kwargs: 0)

    renderer.ask_card(player=player_1, player_cards=[], legal_mask=[True])

    assert renderer.state.active_seat == c.BOTTOM


def test_ask_card_swap_does_not_mark_turn(renderer, player_1, monkeypatch):
    monkeypatch.setattr(renderer, "_request", lambda **_kwargs: 0)

    renderer.ask_card(player=player_1, player_cards=[], legal_mask=[True], is_swap=True)

    assert renderer.state.active_seat is None


def test_render_game_result_clears_active_seat(renderer, players):
    renderer.state.active_seat = c.LEFT

    renderer.render_game_result(
        result=GameResult(
            most_point_teams=[],
            winners=[],
            game_value=0,
            game_value_breakdown="",
            players=players,
        )
    )

    assert renderer.state.active_seat is None


def test_draw_active_seat_ring_does_not_crash(renderer):
    for seat in (c.LEFT, c.TOP, c.RIGHT, c.BOTTOM):
        renderer.state.active_seat = seat
        renderer.table_view.draw((0, 0))


# ---------------------------------------------------------------------------
# card-play slide animation
# ---------------------------------------------------------------------------


def test_render_played_card_slides_then_places_in_center(
    renderer, player_1, eichel_sau, monkeypatch
):
    renderer.state.human_hand = [eichel_sau]
    renderer.state.hand_sizes[c.BOTTOM] = 1
    captured = []
    monkeypatch.setattr(
        "system.gui.renderer.GUIRenderer._pause",
        lambda *_args: captured.append(renderer.state.sliding_card),
    )

    # player_1 is not a bot, so the only sleep is the slide itself.
    renderer.render_played_card(player=player_1, card=eichel_sau)

    assert len(captured) == 1
    in_flight = captured[0]
    assert in_flight is not None
    assert in_flight.seat == c.BOTTOM
    assert in_flight.card == eichel_sau
    # The card left the hand at the start of the slide...
    assert renderer.state.human_hand == []
    # ...and only joins the center once the slide finishes.
    assert renderer.state.sliding_card is None
    assert renderer.state.center_cards[-1].card == eichel_sau


def test_draw_card_slide_does_not_crash(renderer, eichel_sau):
    for seat in (c.BOTTOM, c.LEFT, c.TOP, c.RIGHT):
        renderer.state.sliding_card = CardSlideAnimation(
            seat=seat, card=eichel_sau, start_time=time.time(), duration=0.22
        )
        renderer.table_view.draw((0, 0))


# ---------------------------------------------------------------------------
# trick-collect animation
# ---------------------------------------------------------------------------


def test_render_trick_winner_collects_then_clears(
    renderer, players, eichel_sau, gruen_sau, herz_sau, schellen_sau, monkeypatch
):
    entries = [
        PlayedCardEntry(seat=0, card=eichel_sau),
        PlayedCardEntry(seat=1, card=gruen_sau),
        PlayedCardEntry(seat=2, card=herz_sau),
        PlayedCardEntry(seat=3, card=schellen_sau),
    ]
    renderer.state.center_cards = list(entries)
    captured = []
    monkeypatch.setattr(
        "system.gui.renderer.GUIRenderer._pause",
        lambda *_args: captured.append(renderer.state.trick_collect),
    )

    renderer.render_trick_winner(winner=players[2])  # seat TOP

    # No collect during the winner-highlight sleep; set during the collect
    # sleep, aimed at the winner's seat.
    assert captured[0] is None
    assert captured[1] is not None
    assert captured[1].winner_seat == c.TOP
    # Afterwards the trick is cleared into the previous-round store.
    assert renderer.state.trick_collect is None
    assert renderer.state.center_cards == []
    assert renderer.state.previous_round_cards == entries
    assert renderer.state.trick_winner_seat is None


def test_draw_center_during_collect_does_not_crash(
    renderer, eichel_sau, gruen_sau, herz_sau, schellen_sau
):
    renderer.state.center_cards = [
        PlayedCardEntry(seat=0, card=eichel_sau),
        PlayedCardEntry(seat=1, card=gruen_sau),
        PlayedCardEntry(seat=2, card=herz_sau),
        PlayedCardEntry(seat=3, card=schellen_sau),
    ]
    for seat in (c.BOTTOM, c.LEFT, c.TOP, c.RIGHT):
        renderer.state.trick_collect = TrickCollectAnimation(
            winner_seat=seat, start_time=time.time(), duration=0.35
        )
        renderer.table_view.draw((0, 0))


def test_render_game_result_clears_trick_collect(renderer, players):
    renderer.state.trick_collect = TrickCollectAnimation(
        winner_seat=c.TOP, start_time=time.time(), duration=0.35
    )

    renderer.render_game_result(
        result=GameResult(
            most_point_teams=[],
            winners=[],
            game_value=0,
            game_value_breakdown="",
            players=players,
        )
    )

    assert renderer.state.trick_collect is None


# ---------------------------------------------------------------------------
# legal-card affordance on the human hand
# ---------------------------------------------------------------------------


def test_draw_human_hand_with_legal_mask_and_hover_does_not_crash(
    renderer, eichel_sau, gruen_sau, herz_sau
):
    renderer.state.human_hand = [eichel_sau, gruen_sau, herz_sau]
    renderer.state.pending = PendingRequest(kind="card", legal_mask=[True, False, True])

    base_rects = renderer.table_view._hand_card_rects(3)
    # Hover the first (legal) card.
    renderer.table_view.draw(base_rects[0].center)

    # Hit-testing exposes the base rects in card order, regardless of the
    # cosmetic hover lift.
    assert renderer.table_view.hit_test().card_rects == base_rects


def test_draw_human_hand_hovering_illegal_card_does_not_crash(
    renderer, eichel_sau, gruen_sau
):
    renderer.state.human_hand = [eichel_sau, gruen_sau]
    renderer.state.pending = PendingRequest(kind="card", legal_mask=[False, True])

    base_rects = renderer.table_view._hand_card_rects(2)
    # Hovering an illegal card must not lift it or break drawing.
    renderer.table_view.draw(base_rects[0].center)

    assert renderer.table_view.hit_test().card_rects == base_rects


def test_ask_play_again_clears_no_game_message(renderer, monkeypatch):
    renderer.state.message = no_game_phrase.strip()
    monkeypatch.setattr(renderer, "_request", lambda **_kwargs: PlayAgainDecision.PLAY_AGAIN)

    renderer.ask_play_again()

    assert renderer.state.message == ""


def test_previous_round_button_toggles_and_dismisses_on_click(renderer, eichel_sau):
    renderer.state.previous_round_cards = [PlayedCardEntry(seat=0, card=eichel_sau)]
    renderer.table_view.draw((0, 0))

    button_pos = c.PREVIOUS_ROUND_BUTTON_RECT.center
    renderer._handle_click(button_pos)
    assert renderer.state.show_previous_round is True

    renderer.table_view.draw((0, 0))
    renderer._handle_click((c.WINDOW_WIDTH - 1, c.WINDOW_HEIGHT - 1))
    assert renderer.state.show_previous_round is False


def test_previous_round_button_hidden_when_no_round_played(renderer):
    renderer.state.previous_round_cards = []
    renderer.table_view.draw((0, 0))

    assert renderer.table_view.hit_test().previous_round_button is None

    button_pos = c.PREVIOUS_ROUND_BUTTON_RECT.center
    renderer._handle_click(button_pos)

    assert renderer.state.show_previous_round is False


def test_draw_previous_round_does_not_crash(renderer, eichel_sau, gruen_sau):
    renderer.state.previous_round_cards = [
        PlayedCardEntry(seat=0, card=eichel_sau),
        PlayedCardEntry(seat=2, card=gruen_sau),
    ]
    renderer.state.show_previous_round = True

    renderer.table_view.draw((0, 0))


def test_draw_result_panel_highlights_winning_team_and_players(
    renderer, players, player_1, player_2, team_two_players_1, team_two_players_2
):
    team_two_players_1.points = 64
    team_two_players_2.points = 56
    renderer.render_game_result(
        result=GameResult(
            most_point_teams=[team_two_players_1],
            winners=[player_1, player_2],
            game_value=20,
            game_value_breakdown="\nCall price:  20 cents\nSchneider:   + 10 cents",
            players=players,
        )
    )

    renderer.table_view.draw((0, 0))


def test_draw_result_panel_handles_no_winners(renderer, players):
    renderer.render_game_result(
        result=GameResult(
            most_point_teams=[],
            winners=[],
            game_value=0,
            game_value_breakdown="",
            players=players,
        )
    )

    renderer.table_view.draw((0, 0))


def test_render_farewell_shows_centered_announcement_and_requests_quit(renderer):
    renderer.render_farewell("\nThank you for playing!")

    assert renderer.state.farewell == "Thank you for playing!"
    assert renderer._closing_time > time.time()

    renderer.table_view.draw((0, 0))


def test_render_shuffle_cards_resets_hands_and_clears_afterwards(renderer, eichel_sau):
    renderer.state.hand_sizes = [3, 4, 5, 6]
    renderer.state.human_hand = [eichel_sau]

    renderer.render_shuffle_cards()

    assert renderer.state.hand_sizes == [0, 0, 0, 0]
    assert renderer.state.human_hand == []
    assert renderer.state.shuffle_start_time is None


def test_render_deal_cards_increments_hand_sizes_for_each_player(renderer, players):
    renderer.render_deal_cards(players=players, cards_per_player=4)

    assert renderer.state.hand_sizes == [4, 4, 4, 4]
    assert renderer.state.dealing_card is None


def test_render_deal_cards_reveals_human_cards_face_up_immediately(
    renderer, player_1, players, eichel_sau, gruen_sau, herz_sau, schellen_sau
):
    player_1.player_cards = [eichel_sau, gruen_sau, herz_sau, schellen_sau]

    renderer.render_deal_cards(players=players, cards_per_player=4)

    assert renderer.state.human_hand == player_1.player_cards
    assert renderer.state.hand_sizes[c.BOTTOM] == 4


def test_render_deal_cards_inserts_new_cards_in_sorted_order(
    renderer, player_1, players, eichel_sau, gruen_sau, herz_sau, schellen_sau
):
    # Cards already revealed from a previous deal phase.
    renderer.state.human_hand = [eichel_sau, gruen_sau]
    renderer.state.hand_sizes[c.BOTTOM] = 2
    # The freshly re-sorted full hand interleaves the two new cards.
    player_1.player_cards = [herz_sau, eichel_sau, schellen_sau, gruen_sau]

    renderer.render_deal_cards(players=players, cards_per_player=2)

    assert renderer.state.human_hand == player_1.player_cards
    assert renderer.state.hand_sizes[c.BOTTOM] == 4


def test_draw_shuffle_is_noop_when_not_shuffling(renderer):
    renderer.state.shuffle_start_time = None

    renderer.table_view._draw_shuffle()


def test_draw_shuffle_does_not_crash_while_active(renderer):
    renderer.state.shuffle_start_time = time.time()
    renderer.state.shuffle_duration = 1.0

    renderer.table_view._draw_shuffle()


def test_draw_dealing_card_is_noop_when_not_dealing(renderer):
    renderer.state.dealing_card = None

    renderer.table_view._draw_dealing_card()


def test_draw_dealing_card_does_not_crash_while_active(renderer):
    renderer.state.dealing_card = DealAnimation(
        seat=c.LEFT, start_time=time.time(), duration=0.12
    )

    renderer.table_view._draw_dealing_card()


def test_deal_target_returns_seat_hand_positions(renderer):
    assert renderer.table_view._deal_target(c.LEFT) == c.SEAT_HAND_CENTER[c.LEFT]
    assert renderer.table_view._deal_target(c.TOP) == c.SEAT_HAND_CENTER[c.TOP]
    assert renderer.table_view._deal_target(c.RIGHT) == c.SEAT_HAND_CENTER[c.RIGHT]

    bottom_x, bottom_y = renderer.table_view._deal_target(c.BOTTOM)
    assert bottom_x == c.TABLE_CENTER_X


def test_draw_does_not_crash_during_dealing_animation(renderer):
    renderer.state.shuffle_start_time = time.time()
    renderer.state.shuffle_duration = 1.0
    renderer.state.dealing_card = DealAnimation(
        seat=c.TOP, start_time=time.time(), duration=0.12
    )
    renderer.state.hand_sizes = [2, 1, 1, 1]

    renderer.table_view.draw((0, 0))


def test_main_loop_exits_after_farewell(renderer, monkeypatch):
    monkeypatch.setattr("system.gui.renderer.pygame.event.get", lambda: [])
    monkeypatch.setattr("system.gui.renderer.pygame.display.flip", lambda: None)
    monkeypatch.setattr("system.gui.renderer.pygame.quit", lambda: None)
    renderer.clock = type("DummyClock", (), {"tick": lambda *_args: None})()
    monkeypatch.setattr(
        "system.gui.renderer.os._exit",
        lambda code: (_ for _ in ()).throw(SystemExit(code)),
    )
    renderer._closing_time = time.time()

    with pytest.raises(SystemExit):
        renderer._main_loop()


# ---------------------------------------------------------------------------
# ask_* methods
# ---------------------------------------------------------------------------


def test_ask_player_name_requests_name(renderer, monkeypatch):
    captured = {}

    def fake_request(**kwargs):
        captured.update(kwargs)
        return "Daniel"

    monkeypatch.setattr(renderer, "_request", fake_request)

    result = renderer.ask_player_name()

    assert result == "Daniel"
    assert captured == {"kind": "player_name", "title": "Enter your name"}


def test_ask_yes_no_allow_yes_offers_both_options(renderer, player_2, monkeypatch):
    captured = {}

    def fake_request(**kwargs):
        captured.update(kwargs)
        return True

    monkeypatch.setattr(renderer, "_request", fake_request)

    result = renderer.ask_yes_no(player=player_2, kind=YesNoKind.SHOOT)

    assert result is True
    assert captured["kind"] == "yes_no"
    assert captured["player_name"] == player_2.player_name
    assert captured["title"] == prompt_ask_player_shoots(player_2.player_name)
    assert captured["options"] == [("Yes", True), ("No", False)]


def test_ask_yes_no_disallow_yes_offers_only_no(renderer, player_2, monkeypatch):
    captured = {}

    def fake_request(**kwargs):
        captured.update(kwargs)
        return False

    monkeypatch.setattr(renderer, "_request", fake_request)

    result = renderer.ask_yes_no(
        player=player_2, kind=YesNoKind.HOCHZEIT, allow_yes=False
    )

    assert result is False
    assert captured["title"] == prompt_ask_for_hochzeit(player_2.player_name)
    assert captured["options"] == [("No", False)]


def test_ask_game_mode_without_quitting_lists_options_only(
    renderer, player_2, monkeypatch
):
    captured = {}

    def fake_request(**kwargs):
        captured.update(kwargs)
        return Sauspiel

    monkeypatch.setattr(renderer, "_request", fake_request)

    options = {"1": Sauspiel, "2": Wenz}
    result = renderer.ask_game_mode(player=player_2, options=options, quitting_possible=False)

    assert result is Sauspiel
    assert captured["kind"] == "game_mode"
    assert captured["player_name"] == player_2.player_name
    assert captured["title"] == f"{player_2.player_name}: Which game do you want to choose?"
    assert captured["options"] == [("Sauspiel", Sauspiel), ("Wenz", Wenz)]


def test_ask_game_mode_with_quitting_appends_skip_option(renderer, player_2, monkeypatch):
    captured = {}

    def fake_request(**kwargs):
        captured.update(kwargs)
        return None

    monkeypatch.setattr(renderer, "_request", fake_request)

    options = {"1": Sauspiel}
    result = renderer.ask_game_mode(player=player_2, options=options, quitting_possible=True)

    assert result is None
    assert captured["options"] == [("Sauspiel", Sauspiel), ("Skip", None)]


def test_ask_color_sau_kind_uses_sau_wording(renderer, player_2, monkeypatch):
    captured = {}

    def fake_request(**kwargs):
        captured.update(kwargs)
        return Color.EICHEL

    monkeypatch.setattr(renderer, "_request", fake_request)

    options = {"1": Color.EICHEL, "2": Color.GRUEN}
    result = renderer.ask_color(player=player_2, options=options, kind=ColorChoiceKind.SAU)

    assert result == Color.EICHEL
    assert captured["kind"] == "color"
    assert captured["title"] == f"{player_2.player_name}: Which Sau color do you want to play?"
    assert captured["options"] == [("Eichel", Color.EICHEL), ("Grün", Color.GRUEN)]


def test_ask_color_trump_kind_uses_trump_wording(renderer, player_2, monkeypatch):
    captured = {}

    def fake_request(**kwargs):
        captured.update(kwargs)
        return Color.HERZ

    monkeypatch.setattr(renderer, "_request", fake_request)

    options = {"1": Color.HERZ}
    result = renderer.ask_color(player=player_2, options=options, kind=ColorChoiceKind.TRUMP)

    assert result == Color.HERZ
    assert captured["title"] == f"{player_2.player_name}: Which trump color do you want to play?"


def test_ask_card_to_play_uses_play_title_and_copies_legal_mask(renderer, player_2, monkeypatch):
    captured = {}

    def fake_request(**kwargs):
        captured.update(kwargs)
        return 0

    monkeypatch.setattr(renderer, "_request", fake_request)

    legal_mask = [True, False, True]
    result = renderer.ask_card(player=player_2, player_cards=[], legal_mask=legal_mask)

    assert result == 0
    assert captured["kind"] == "card"
    assert captured["title"] == "Choose a card to play"
    assert captured["legal_mask"] == legal_mask
    assert captured["legal_mask"] is not legal_mask
    assert captured["is_swap"] is False


def test_ask_card_to_swap_uses_swap_title(renderer, player_2, monkeypatch):
    captured = {}

    def fake_request(**kwargs):
        captured.update(kwargs)
        return 1

    monkeypatch.setattr(renderer, "_request", fake_request)

    result = renderer.ask_card(
        player=player_2, player_cards=[], legal_mask=[True], is_swap=True
    )

    assert result == 1
    assert captured["title"] == "Choose a card to swap"
    assert captured["is_swap"] is True


# ---------------------------------------------------------------------------
# _request / _submit threading round trip
# ---------------------------------------------------------------------------


def test_request_submit_round_trip_unblocks_ask_yes_no(renderer, player_2):
    result_holder: dict = {}

    def ask():
        result_holder["value"] = renderer.ask_yes_no(player=player_2, kind=YesNoKind.RAMSCH)

    thread = threading.Thread(target=ask)
    thread.start()

    deadline = time.time() + 2
    while renderer.state.pending is None and time.time() < deadline:
        time.sleep(0.01)

    assert renderer.state.pending is not None
    assert renderer.state.pending.kind == "yes_no"
    assert renderer.state.pending.title == prompt_ask_for_ramsch(player_2.player_name)

    renderer._submit(True)
    thread.join(timeout=2)

    assert not thread.is_alive()
    assert result_holder["value"] is True
    assert renderer.state.pending is None


# ---------------------------------------------------------------------------
# wrap_text
# ---------------------------------------------------------------------------


def test_wrap_text_returns_single_line_when_it_fits(renderer):
    lines = wrap_text("Short text", renderer.fonts.heading, 400)

    assert lines == ["Short text"]


def test_wrap_text_wraps_long_text_into_multiple_lines(renderer):
    text = "one two three four five six seven eight"
    max_width = renderer.fonts.heading.size("one two three")[0]

    lines = wrap_text(text, renderer.fonts.heading, max_width)

    assert len(lines) > 1
    assert " ".join(lines) == text
    for line in lines:
        assert renderer.fonts.heading.size(line)[0] <= max_width


def test_wrap_text_empty_string_returns_single_empty_line(renderer):
    lines = wrap_text("", renderer.fonts.heading, 100)

    assert lines == [""]


def test_render_hochzeit_partner_search_shows_pending_lamps_for_bot_candidates(
    renderer, players
):
    # players[0] is the human chooser; the three bots are the candidates.
    renderer.render_hochzeit_partner_search(candidates=players[1:])

    assert renderer.state.game_choice_lamps == {
        c.LEFT: "pending",
        c.TOP: "pending",
        c.RIGHT: "pending",
    }


def test_render_hochzeit_partner_search_excludes_the_bot_chooser(renderer, players):
    # players[1] (seat LEFT) chose the Hochzeit - only the other three are
    # candidates, including the human, who gets no lamp.
    candidates = [players[2], players[3], players[0]]

    renderer.render_hochzeit_partner_search(candidates=candidates)

    assert renderer.state.game_choice_lamps == {c.TOP: "pending", c.RIGHT: "pending"}


def test_render_hochzeit_partner_decision_sets_lamp_and_announces(
    renderer, players, player_2
):
    renderer.render_hochzeit_partner_search(candidates=players[1:])
    calls = []
    renderer._announce_choice = lambda *args, **kwargs: calls.append((args, kwargs))

    renderer.render_hochzeit_partner_decision(player=players[1], accepts=False)
    renderer.render_hochzeit_partner_decision(player=players[2], accepts=True)

    assert renderer.state.game_choice_lamps[c.LEFT] == "no"
    assert renderer.state.game_choice_lamps[c.TOP] == "yes"
    assert calls == [
        (("Testplayer 2 does not want to partner the Hochzeit.",), {}),
        (("Testplayer 3 partners the Hochzeit!",), {}),
    ]


def test_render_hochzeit_card_swap_animates_between_the_partner_seats(
    renderer, players, monkeypatch
):
    snapshots = []
    monkeypatch.setattr(
        "system.gui.renderer.GUIRenderer._pause",
        lambda *_args: snapshots.append(renderer.state.swap_animation),
    )

    renderer.render_hochzeit_card_swap(chooser=players[0], partner=players[2])

    assert len(snapshots) == 1
    assert snapshots[0] is not None
    assert snapshots[0].seat_a == c.BOTTOM
    assert snapshots[0].seat_b == c.TOP
    assert renderer.state.swap_animation is None


def test_draw_swap_animation_does_not_crash_while_active(renderer):
    renderer.state.swap_animation = SwapAnimation(
        seat_a=c.BOTTOM, seat_b=c.TOP, start_time=time.time(), duration=0.9
    )

    renderer.table_view.draw(mouse_pos=(0, 0))
