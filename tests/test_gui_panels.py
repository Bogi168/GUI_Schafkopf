import os

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")

import pygame
import pytest

from card_classes.Cards import Cards
from system.gui import constants as c
from system.gui.cards import draw_card_face
from system.gui.painter import Painter, fit_text, text_width
from system.gui.panels import question_text
from system.gui.renderer import GUIRenderer
from system.gui.state import PendingRequest
from system.Renderer import GameResult, PlayAgainDecision, YesNoKind
from system.gui.renderer import _YES_NO_PROMPTS
from system.translations import Language, translate


@pytest.fixture
def renderer(players) -> GUIRenderer:
    gui_renderer = GUIRenderer()
    gui_renderer.set_players(players)
    return gui_renderer


@pytest.mark.parametrize("language", list(Language))
@pytest.mark.parametrize("kind", list(YesNoKind))
def test_question_text_drops_console_wording(kind, language):
    pending = PendingRequest(
        kind="yes_no", player_name="Anna", title=_YES_NO_PROMPTS[kind]("Anna")
    )

    text = question_text(pending, translate(pending.title, language))

    assert "/N" not in text
    assert not text.startswith("Anna")
    assert text.endswith("?")


def test_question_leaves_the_hand_uncovered(renderer):
    renderer.state.human_hand = Cards().deck[:8]
    renderer.state.pending = PendingRequest(
        kind="game_mode",
        title="Which game do you want to choose?",
        options=[(str(i), i) for i in range(7)],
    )

    renderer.table_view.draw((0, 0))

    buttons = renderer.table_view.hit_test().buttons
    assert [button.value for button in buttons] == list(range(7))
    assert all(button.rect.bottom < c.HAND_TOP for button in buttons)


@pytest.mark.parametrize("amount", range(1, 9))
def test_hand_stays_left_of_the_slate(renderer, amount):
    rects = renderer.table_view._hand_card_rects(amount)

    assert rects[0].left >= 0
    assert rects[-1].right < c.SLATE_RECT.left
    assert rects[-1].bottom + c.HAND_ILLEGAL_DROP <= c.WINDOW_HEIGHT


@pytest.mark.parametrize("message", ["", "No game was selected."])
def test_play_again_without_result_still_offers_all_choices(renderer, message):
    renderer.state.message = message
    renderer.state.pending = PendingRequest(
        kind="play_again", options=[(d.name, d) for d in PlayAgainDecision]
    )

    renderer.table_view.draw((0, 0))
    buttons = renderer.table_view.hit_test().buttons
    renderer._handle_click(buttons[1].rect.center)

    assert renderer._input_result is PlayAgainDecision.NEW_MATCH


def test_result_with_four_teams_fits_the_window(renderer, players, team_two_players_1):
    renderer.state.game_result = GameResult(
        most_point_teams=[team_two_players_1] * 4,
        winners=players[:3],
        game_value=480,
        game_value_breakdown="\n".join(f"Line {i}: * 2" for i in range(5)),
        players=players,
    )
    renderer.state.pending = PendingRequest(
        kind="play_again", options=[("Play again", PlayAgainDecision.PLAY_AGAIN)]
    )

    renderer.table_view.draw((0, 0))

    button = renderer.table_view.hit_test().buttons[0]
    assert button.rect.bottom < c.WINDOW_HEIGHT


def test_every_card_has_its_own_face(renderer):
    faces = set()
    for card in Cards().deck:
        surface = pygame.Surface((400, 500))
        rect = pygame.Rect((20, 20), c.HAND_CARD_SIZE)
        draw_card_face(Painter(surface), rect, card, renderer.fonts, Language.GERMAN)
        faces.add(pygame.image.tobytes(surface, "RGB"))

    assert len(faces) == 32


def test_fit_text_shortens_only_long_text(renderer):
    font = renderer.fonts.name

    assert fit_text("Anna", font, 200) == "Anna"
    shortened = fit_text("A" * 20, font, 100)
    assert shortened.endswith("…")
    assert text_width(shortened, font) <= 100
