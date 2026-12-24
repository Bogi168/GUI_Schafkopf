import os

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")

import pygame
import pytest

from card_classes.Cards import Card, Cards, Color, Type
from game_classes.game_modes.GameRegistry import GameRegistry
from game_classes.game_modes.Sauspiel import Sauspiel
from schafkopf_classes import Schafkopf  # noqa: F401 - registers all games
from system import text, translations
from system.design import Design
from system.gui import constants as c
from system.gui.cards import draw_card_face
from system.gui.painter import Painter, text_width
from system.gui.renderer import GUIRenderer
from system.gui.state import PendingRequest, PlayedCardEntry
from system.Renderer import ColorChoiceKind, GameResult, PlayAgainDecision, YesNoKind
from system.settings import load_language
from system.translations import Language, Phrase, translate

# Words both languages share, apart from names, numbers and cards.
_SAME_IN_BOTH = {"Name", "Standard", "Schafkopf", "Limit", "Schneider", "Sauspiel", "Hochzeit", "Ramsch"}
_SAME_IN_BOTH |= {"Geier", "Wenz", "Solo", "Geier Tout", "Wenz Tout", "Solo Tout"}
_SAME_IN_BOTH |= {language.value for language in Language}
_SAME_IN_BOTH |= {color.display_name for color in Color}
_SAME_IN_BOTH |= {t.display_name for t in Type if t is not Type.KOENIG}


def test_a_phrase_reads_like_its_english_text():
    phrase = Phrase("{player} passes.", player="Anna")

    assert phrase == "Anna passes."
    assert translate(phrase, Language.ENGLISH) == "Anna passes."
    assert translate(phrase, Language.GERMAN) == "Anna passt."


def test_phrases_inside_a_phrase_are_translated_but_names_are_not():
    game = Phrase("Colored Wenz")
    phrase = Phrase("{player} chooses {game}.", player="Menu", game=game)

    assert translate(phrase, Language.GERMAN) == "Menu sagt Farbwenz an."


def test_names_may_contain_braces():
    phrase = Phrase("{player} shoots!", player="{x}")

    assert translate(phrase, Language.GERMAN) == "{x} schießt!"


def test_unknown_texts_stay_as_they_are():
    assert translate("Bot 1", Language.GERMAN) == "Bot 1"


def test_every_translation_fills_in_the_same_values():
    from string import Formatter

    def fields(template):
        return {field for _, field, _, _ in Formatter().parse(template) if field}

    for english, german in translations._GERMAN.items():
        assert fields(english) == fields(german)


@pytest.fixture
def renderer(players, monkeypatch) -> GUIRenderer:
    monkeypatch.setattr("system.gui.renderer.GUIRenderer._pause", lambda *_args: None)
    gui_renderer = GUIRenderer()
    gui_renderer.set_players(players)
    return gui_renderer


def _ask(renderer, question):
    """Leaves the question on the screen instead of waiting for an answer."""

    def request(kind, **kwargs):
        renderer.state.pending = PendingRequest(kind=kind, **kwargs)

    renderer._request = request
    question()


def _game_result(players, team):
    return GameResult(
        most_point_teams=[team],
        winners=players[:2],
        game_value=480,
        game_value_breakdown="\n".join(
            f"{label}: + 10 cents"
            for label in ("Alone price", "Call price", "Runners", "Schneider")
            + ("Black", "Doubles", "Virgins", "Limit", "Tout")
        ),
        players=players,
    )


def _announce(tell):
    def show(renderer, players, team):
        renderer.state.choice_announcement = tell(players[1].player_name)

    return show


def _yes_no(kind):
    return lambda r, players, _: _ask(r, lambda: r.ask_yes_no(players[0], kind))


def _setup(kind):
    def show(renderer, players, team):
        state = renderer.state
        state.settings_games = GameRegistry.all_games()
        state.settings_prices = {"Base": 10, "Call": 20, "Alone": 30}
        state.pending = PendingRequest(kind=kind)

    return show


def _color(kind):
    options = {"1": Color.EICHEL}
    return lambda r, players, _: _ask(r, lambda: r.ask_color(players[0], options, kind))


def _choose_game(renderer, players, team):
    games = [game for game in GameRegistry.all_games() if game.is_choosable]
    options = {str(number): game for number, game in enumerate(games)}
    _ask(renderer, lambda: renderer.ask_game_mode(players[0], options, True))


def _card(is_swap, amount):
    def show(renderer, players, team):
        cards = Cards().deck[:amount]
        renderer.state.human_hand = cards
        mask = [True] * amount
        _ask(renderer, lambda: renderer.ask_card(players[0], cards, mask, is_swap))

    return show


def _result(renderer, players, team):
    def request(kind, **kwargs):
        renderer.state.pending = PendingRequest(kind=kind, **kwargs)

    renderer._request = request
    renderer.ask_play_again()
    renderer.state.game_result = _game_result(players, team)


def _play_again_without_result(renderer, players, team):
    _ask(renderer, renderer.ask_play_again)


def _one_winner(renderer, players, team):
    renderer.state.game_result = _game_result(players, team)
    renderer.state.game_result.winners = players[:1]


def _no_winner(renderer, players, team):
    renderer.state.game_result = _game_result(players, team)
    renderer.state.game_result.winners = []


def _table(name, chooser, partner=None, detail=None):
    def show(renderer, players, team):
        renderer.render_game_mode(
            game_mode_name=name,
            chooser=None if chooser is None else players[chooser],
            partner=None if partner is None else players[partner],
            detail=detail,
        )
        card = Card(Color.HERZ, Type.SAU)
        renderer.state.previous_round_cards = [PlayedCardEntry(seat=0, card=card)]

    return show


def _set(**values):
    def show(renderer, players, team):
        for name, value in values.items():
            setattr(renderer.state, name, value)

    return show


_SCREENS = {
    **{kind: _setup(kind) for kind in ("player_name", "games", "prices")},
    "continue match": lambda r, *_: _ask(r, lambda: r.ask_continue_match("Anna")),
    **{kind.name: _yes_no(kind) for kind in YesNoKind},
    **{f"color {kind.name}": _color(kind) for kind in ColorChoiceKind},
    "game mode": _choose_game,
    "play a card": _card(False, 8),
    "play the last card": _card(False, 1),
    "swap a card": _card(True, 8),
    "result": _result,
    "one winner": _one_winner,
    "no winner": _no_winner,
    "another round": _play_again_without_result,
    "alone": _table("Colored Wenz Tout", 1, detail=Phrase("{color} trump", color="Schellen")),
    "sauspiel": _table("Sauspiel", 1, detail=Phrase("{color} Sau", color="Schellen")),
    "hochzeit": _table("Hochzeit", 1, partner=2),
    "ramsch": _table("Ramsch", None),
    "last trick": _set(show_previous_round=True),
    "hide last trick": _set(
        show_previous_round=True, previous_round_cards=[PlayedCardEntry(0, Cards().deck[0])]
    ),
    "menu": _set(menu_open=True, match_running=True),
    "name editor": _set(name_editor_open=True),
    "design": _set(menu_open=True, design_open=True),
    "changed design": _set(
        menu_open=True,
        design_open=True,
        design_message="This picture can't be read.",
        design=Design(
            table="checked", card_back="night", bot_names=("W" * 20,) * 3
        ),
    ),
    "name of a bot": _set(
        menu_open=True, design_open=True, name_editor_open=True, name_editor_seat=1
    ),
    "nameless": _set(seat_names=["", "", "", ""]),
    "farewell": _set(farewell=text.words_of_thanks.strip()),
    "crashed": _set(game_error="The game crashed - see the console for details."),
    "no game": _set(message=text.no_game_phrase.strip()),
    "wants": _announce(lambda name: text.tell_player_wants_to_play(name, True)),
    "wants not": _announce(lambda name: text.tell_player_wants_to_play(name, False)),
    "doubles": _announce(text.tell_player_doubles_game_value),
    "accepts": _announce(lambda n: text.tell_player_hochzeit_partner_decision(n, True)),
    "declines": _announce(lambda n: text.tell_player_hochzeit_partner_decision(n, False)),
    "shoots": _announce(text.tell_player_shoots),
    "shoots back": _announce(lambda name: text.tell_player_shoots(name, True)),
    "passes": _announce(lambda name: text.tell_player_chose_game_mode(name, None)),
    "chooses": _announce(lambda name: text.tell_player_chose_game_mode(name, Sauspiel)),
}


@pytest.mark.parametrize("screen", _SCREENS)
def test_every_drawn_text_is_translated(
    renderer, players, team_two_players_1, screen, monkeypatch
):
    drawn: list[str] = []
    draw_text = Painter.text

    def recording(self, drawn_text, *args, **kwargs):
        drawn.append(drawn_text)
        return draw_text(self, drawn_text, *args, **kwargs)

    monkeypatch.setattr(Painter, "text", recording)
    _SCREENS[screen](renderer, players, team_two_players_1)

    renderer.state.language = Language.ENGLISH
    renderer.table_view.draw((0, 0))
    english = set(drawn)
    drawn.clear()
    renderer.state.language = Language.GERMAN
    renderer.table_view.draw((0, 0))

    names = {player.player_name for player in players}
    names |= {"W" * 20}
    names |= {", ".join(p.player_name for p in team_two_players_1.players)}
    forgotten = {
        shared
        for shared in english & set(drawn)
        if any(letter.isalpha() for letter in shared)
        and shared not in names | _SAME_IN_BOTH | {"Tout"}
        and not any(name.startswith(shared.rstrip("…")) for name in names)
    }
    assert not forgotten


@pytest.mark.parametrize("language", list(Language))
@pytest.mark.parametrize("screen", _SCREENS)
def test_labels_fit_their_buttons(
    renderer, players, team_two_players_1, screen, language
):
    _SCREENS[screen](renderer, players, team_two_players_1)
    renderer.state.language = language

    renderer.table_view.draw((0, 0))

    targets = renderer.table_view.hit_test()
    buttons = targets.buttons + targets.menu_buttons + targets.language_buttons
    buttons += targets.name_editor_buttons + targets.design_buttons
    single = (targets.menu_button, targets.previous_round_button)
    for button in [*buttons, *(b for b in single if b is not None)]:
        width = text_width(button.label, renderer.fonts.button)
        assert width + 12 <= button.rect.width, button.label


@pytest.mark.parametrize("color", list(Color))
@pytest.mark.parametrize("language", list(Language))
def test_the_trump_color_fits_the_slate(renderer, color, language):
    detail = translate(Phrase("{color} trump", color=color.display_name), language)

    # Left margin, the suit symbol and the right margin.
    room = c.SLATE_RECT.width - 26 - 50 - 26
    assert text_width(detail, renderer.fonts.name) <= room


def test_only_the_king_has_another_name_on_his_card(renderer):
    def face(card_type, language):
        surface = pygame.Surface((400, 500))
        rect = pygame.Rect((20, 20), c.HAND_CARD_SIZE)
        card = Card(Color.HERZ, card_type)
        draw_card_face(Painter(surface), rect, card, renderer.fonts, language)
        return pygame.image.tobytes(surface, "RGB")

    different = [t for t in Type if len({face(t, lang) for lang in Language}) == 2]
    assert different == [Type.KOENIG]
    assert translate(Type.KOENIG.display_name, Language.ENGLISH) == "King"
    assert translate(Type.KOENIG.display_name, Language.GERMAN) == "König"


# ---------------------------------------------------------------------------
# switching
# ---------------------------------------------------------------------------


def _click_language(renderer, language):
    renderer.table_view.draw((0, 0))
    buttons = {b.value: b for b in renderer.table_view.hit_test().language_buttons}
    renderer._handle_click(buttons[language].rect.center)
    renderer.table_view.draw((0, 0))


@pytest.mark.parametrize("kind", ["player_name", "games", "prices"])
def test_the_language_can_be_switched_before_the_match(renderer, players, kind):
    _setup(kind)(renderer, players, None)
    pending = renderer.state.pending
    assert renderer.state.language is Language.GERMAN

    _click_language(renderer, Language.ENGLISH)

    assert renderer.state.language is Language.ENGLISH
    # Nothing was answered by the click.
    assert renderer.state.pending is pending
    assert renderer.table_view.hit_test().menu_button.label == "Menu"

    _click_language(renderer, Language.GERMAN)
    assert renderer.state.language is Language.GERMAN


def test_language_buttons_lie_in_the_top_right_corner(renderer, players):
    _setup("games")(renderer, players, None)
    renderer.table_view.draw((0, 0))

    targets = renderer.table_view.hit_test()
    for button in targets.language_buttons:
        assert button.rect.left > c.WINDOW_WIDTH * 0.75
        assert button.rect.bottom < 80
        assert button.rect.collidelist([b.rect for b in targets.buttons]) == -1


def test_switching_in_the_menu_keeps_it_open_and_changes_the_table(renderer, players):
    _ask(renderer, lambda: renderer.ask_yes_no(players[0], YesNoKind.SHOOT))
    renderer.state.menu_open = True

    _click_language(renderer, Language.ENGLISH)

    assert renderer.state.menu_open
    labels = [button.label for button in renderer.table_view.hit_test().buttons]
    assert labels == ["Yes", "No"]
    assert renderer.state.pending is not None


def test_no_language_buttons_during_play(renderer):
    renderer.table_view.draw((0, 0))

    assert renderer.table_view.hit_test().language_buttons == []


# ---------------------------------------------------------------------------
# remembering the choice
# ---------------------------------------------------------------------------


def test_the_chosen_language_survives_a_restart(renderer, players):
    _setup("player_name")(renderer, players, None)

    _click_language(renderer, Language.ENGLISH)
    assert GUIRenderer().state.language is Language.ENGLISH

    _click_language(renderer, Language.GERMAN)
    assert GUIRenderer().state.language is Language.GERMAN


def test_german_is_the_default(settings_file):
    assert not settings_file.exists()
    assert load_language() is Language.GERMAN


@pytest.mark.parametrize(
    "content", ["", "no json", "[]", "null", "{}", '{"language": "KLINGON"}', "\xff"]
)
def test_a_damaged_settings_file_leads_to_the_default(settings_file, content):
    settings_file.parent.mkdir()
    settings_file.write_text(content, encoding="latin-1")

    assert load_language() is Language.GERMAN


def test_a_choice_that_cannot_be_saved_still_counts(renderer, players, settings_file):
    # A file where the folder should be.
    settings_file.parent.write_text("")
    _setup("player_name")(renderer, players, None)

    _click_language(renderer, Language.ENGLISH)

    assert renderer.state.language is Language.ENGLISH
