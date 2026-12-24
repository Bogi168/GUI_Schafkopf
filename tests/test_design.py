"""The screen for the bots and the look of the table."""

import json
import os
import struct

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")

import pygame
import pytest

from card_classes.Cards import Cards, Color, Type
from player_classes.recorded_players import RecordedBot, RecordedPlayer
from schafkopf_classes.match_journal import MatchJournal, SavedMatch
from system import settings
from system.design import CARD_BACKS, CARD_SETS, TABLES, Design
from system.gui import card_sheets, pictures
from system.gui import constants as c
from system.gui.cards import card_size, draw_card_back, draw_card_face
from system.gui.images import portrait, table_sample
from system.gui.painter import Painter
from system.gui.renderer import GUIRenderer
from system.translations import Language

_PRINTED = [card_set for card_set in CARD_SETS if card_sheets.is_printed(card_set)]
_RED, _BLUE = (220, 20, 20), (20, 20, 220)


@pytest.fixture
def renderer(players) -> GUIRenderer:
    gui_renderer = GUIRenderer()
    gui_renderer.set_players(players)
    return gui_renderer


@pytest.fixture
def sheets(tmp_path, monkeypatch):
    """Decks that don't depend on pictures which may be missing: every card
    has a colour of its own."""

    monkeypatch.setattr(card_sheets, "_DIRECTORY", str(tmp_path))
    width, height = card_sheets.SHEET_CARD_SIZE
    cards = Cards().deck
    colors = [(number * 7, 255 - number * 7, 90) for number in range(len(cards))]
    image = pygame.Surface((8 * width, 4 * height))
    for card, color in zip(cards, colors):
        image.fill(color, card_sheets.sheet_rect(card.card_color, card.card_type))
    for name in _PRINTED:
        (tmp_path / f"{name}.png").touch()
    monkeypatch.setattr(card_sheets, "load_artwork", lambda _folder, _file: image)
    return list(zip(cards, colors))


def _open(renderer):
    renderer.state.menu_open = True
    renderer.table_view.draw((-1, -1))
    menu = {b.value: b for b in renderer.table_view.hit_test().menu_buttons}
    renderer._handle_click(menu["design"].rect.center)
    assert renderer.state.design_open


def _click(renderer, what, value=None):
    renderer.table_view.draw((-1, -1))
    buttons = {b.value: b for b in renderer.table_view.hit_test().design_buttons}
    renderer._handle_click(buttons[(what, value)].rect.center)


def _rename(renderer, seat, name):
    _click(renderer, "bot_name", seat)
    assert renderer.state.name_editor_open
    renderer.table_view.reset_text_input(name)
    renderer.table_view.draw((-1, -1))
    buttons = {b.value: b for b in renderer.table_view.hit_test().name_editor_buttons}
    renderer._handle_click(buttons["save"].rect.center)
    assert not renderer.state.name_editor_open


def _choose_picture(renderer, seat, path, monkeypatch):
    monkeypatch.setattr(renderer._picture_picker, "open", lambda _prompt: None)
    _click(renderer, "bot_picture", seat)
    monkeypatch.setattr(renderer._picture_picker, "chosen", lambda: path)
    renderer._use_chosen_picture()
    monkeypatch.setattr(renderer._picture_picker, "chosen", lambda: None)


def _picture(path, size=(60, 60), color=_RED):
    image = pygame.Surface(size)
    image.fill(color)
    pygame.image.save(image, str(path))
    return path


# ---------------------------------------------------------------------------
# table and cards
# ---------------------------------------------------------------------------
def test_every_choice_is_used_and_remembered(renderer, sheets):
    _open(renderer)

    for what, choices in (("table", TABLES), ("card_back", CARD_BACKS), ("card_set", CARD_SETS)):
        for choice in choices:
            _click(renderer, what, choice)
            assert getattr(renderer.state.design, what) == choice
            assert settings.load_design() == renderer.state.design

    assert GUIRenderer().state.design == renderer.state.design


def test_the_standard_design_comes_back_with_one_click(renderer, sheets):
    _open(renderer)
    _rename(renderer, c.TOP, "Oma Resi")
    _click(renderer, "table", "green_felt")
    _click(renderer, "card_back", "night")
    _click(renderer, "card_set", "tavern")

    _click(renderer, "standard_look")

    assert renderer.state.design == Design(bot_names=("", "Oma Resi", ""))
    assert settings.load_design() == renderer.state.design


def test_tables_and_backs_differ(renderer):
    def back(card_back):
        surface = pygame.Surface((200, 200))
        draw_card_back(Painter(surface), (50, 50), card_back=card_back)
        return pygame.image.tobytes(surface, "RGB")

    assert len({back(card_back) for card_back in CARD_BACKS}) == len(CARD_BACKS)
    samples = {pygame.image.tobytes(table_sample(table, 40, 30), "RGB") for table in TABLES}
    assert len(samples) == len(TABLES)


@pytest.mark.parametrize("card_set", _PRINTED)
def test_a_printed_deck_shows_the_right_cards(renderer, sheets, card_set):
    for card, color in sheets:
        surface = pygame.Surface((400, 500))
        rect = pygame.Rect((20, 20), c.HAND_CARD_SIZE)
        draw_card_face(
            Painter(surface), rect, card, renderer.fonts, Language.GERMAN, card_set=card_set
        )
        # Up to the edge: nothing of the neighbours may be visible.
        width, height = card_size(card_set, rect.size)
        for dx in (-width // 2 + 4, 0, width // 2 - 4):
            position = ((rect.centerx + dx) * c.RENDER_SCALE, rect.centery * c.RENDER_SCALE)
            assert surface.get_at(position)[:3] == color


def test_printed_cards_can_be_clicked_where_they_are(renderer, sheets):
    for card_set in CARD_SETS:
        renderer.state.design = Design(card_set=card_set)
        rects = renderer.table_view._hand_card_rects(8)
        assert {rect.size for rect in rects} == {card_size(card_set, c.HAND_CARD_SIZE)}
        assert rects[0].left >= 0 and rects[-1].right <= c.SLATE_RECT.left
        assert abs(rects[0].left + rects[-1].right - 2 * c.TABLE_CENTER_X) <= 2


def test_a_missing_deck_is_not_offered(renderer, tmp_path, monkeypatch):
    settings.save_design(Design(card_set="tavern", table="walnut"))
    monkeypatch.setattr(card_sheets, "_DIRECTORY", str(tmp_path / "nowhere"))

    assert card_sheets.available_card_sets() == ["standard"]
    assert GUIRenderer().state.design == Design(table="walnut")


# ---------------------------------------------------------------------------
# names
# ---------------------------------------------------------------------------
def test_a_bot_gets_another_name_everywhere(renderer, players):
    _open(renderer)

    _rename(renderer, c.LEFT, " Opa Hans ")

    assert players[1].player_name == "Opa Hans"
    assert renderer.state.seat_names[c.LEFT] == "Opa Hans"
    # The next game starts with it as well.
    players[1].player_name = "Bot 1"
    GUIRenderer().set_players(players)
    assert players[1].player_name == "Opa Hans"


def test_a_bot_gets_its_name_and_picture_back(renderer, players, tmp_path, monkeypatch):
    original = players[2].player_name
    _open(renderer)
    _rename(renderer, c.TOP, "Oma Resi")
    _choose_picture(renderer, c.TOP, _picture(tmp_path / "resi.png"), monkeypatch)

    _click(renderer, "original_bot", c.TOP)

    assert renderer.state.design == Design()
    assert players[2].player_name == original
    assert not list(settings.pictures_directory().iterdir())


def test_bots_can_be_renamed_before_they_sit_at_the_table(players):
    renderer = GUIRenderer()
    _open(renderer)
    _rename(renderer, c.RIGHT, "Sepp")

    renderer.set_players(players)

    assert players[3].player_name == "Sepp"


def test_the_human_keeps_their_name_in_the_saved_match(tmp_path):
    renderer = GUIRenderer()
    journal = MatchJournal(renderer=renderer, path=tmp_path / "match.json")
    kwargs = {"journal": journal, "renderer": renderer, "game_decision_validator": None}
    human = RecordedPlayer(seat=0, player_name="Anna", **kwargs)
    bots = [RecordedBot(seat=n, bot_name=f"Bot {n}", **kwargs) for n in (1, 2, 3)]
    renderer.set_players([human, *bots])
    journal.begin_hand(SavedMatch("Anna", [0] * 4, 0, 10, 20, 30, None, frozenset()))

    _open(renderer)
    _rename(renderer, c.LEFT, "Sepp")

    assert bots[0].player_name == "Sepp"
    assert journal.load().player_name == "Anna"


# ---------------------------------------------------------------------------
# pictures
# ---------------------------------------------------------------------------
def test_a_chosen_picture_is_kept_as_a_copy(renderer, tmp_path, monkeypatch):
    first = _picture(tmp_path / "first.png")
    second = _picture(tmp_path / "second.jpg", (900, 500), _BLUE)
    _open(renderer)

    _choose_picture(renderer, c.LEFT, first, monkeypatch)
    _choose_picture(renderer, c.LEFT, second, monkeypatch)

    [copy] = settings.pictures_directory().iterdir()
    assert settings.load_design().bot_pictures == (str(copy), "", "")
    assert first.exists() and second.exists()
    second.unlink()
    shown = portrait(c.LEFT, str(copy), 40)
    assert shown.get_size() == (160, 160)
    assert all(abs(a - b) < 12 for a, b in zip(shown.get_at((80, 80)), _BLUE))
    assert shown.get_at((1, 1)).a == 0


def test_a_file_that_is_no_picture_changes_nothing(renderer, tmp_path, monkeypatch):
    path = tmp_path / "letter.png"
    path.write_text("Dear Anna")
    _open(renderer)

    _choose_picture(renderer, c.LEFT, path, monkeypatch)

    assert renderer.state.design == Design()
    assert renderer.state.design_message == "This picture can't be read."
    _click(renderer, "table", "oak")
    assert renderer.state.design_message == ""


def test_without_its_file_a_bot_looks_as_before():
    pygame.display.set_mode((10, 10))
    gone, original = portrait(c.TOP, "/nowhere/gone.png", 40), portrait(c.TOP, "", 40)

    assert pygame.image.tobytes(gone, "RGBA") == pygame.image.tobytes(original, "RGBA")


def test_only_own_copies_are_deleted(tmp_path):
    path = _picture(tmp_path / "holiday.png")

    pictures.forget_picture(str(path))
    pictures.forget_picture("")

    assert path.exists()


@pytest.mark.parametrize("order", ["<", ">"])
@pytest.mark.parametrize(
    ("orientation", "red_side"), [(1, "left"), (3, "right"), (6, "top"), (8, "bottom")]
)
def test_photos_are_turned_upright(tmp_path, order, orientation, red_side):
    image = pygame.Surface((64, 64))
    image.fill(_BLUE)
    image.fill(_RED, (0, 0, 32, 64))
    path = tmp_path / "photo.jpg"
    pygame.image.save(image, str(path))
    mark = b"II" if order == "<" else b"MM"
    entry = struct.pack(order + "HHIHH", 0x0112, 3, 1, orientation, 0)
    exif = b"Exif\0\0" + mark + struct.pack(order + "HIH", 42, 8, 1) + entry
    content = path.read_bytes()
    segment = b"\xff\xe1" + struct.pack(">H", len(exif) + 2) + exif
    path.write_bytes(content[:2] + segment + content[2:])

    copy = pygame.image.load(pictures.keep_picture(path))

    side = {"left": (8, 32), "right": (56, 32), "top": (32, 8), "bottom": (32, 56)}
    assert copy.get_at(side[red_side]).r > 150


def _answer(picker, script, monkeypatch):
    """Lets another program play the file dialog."""

    monkeypatch.setattr(pictures.sys, "platform", "linux")
    monkeypatch.setattr(pictures, "_ASK_ELSEWHERE", script)
    picker.open("Choose")


def test_the_file_dialog_is_not_waited_for(monkeypatch):
    picker = pictures.PicturePicker()
    _answer(picker, "import sys; input(); print('/tmp/' + sys.argv[1])", monkeypatch)
    # It still waits for its input.
    assert picker.chosen() is None
    picker.close()
    assert picker.chosen() is None

    _answer(picker, "import sys; print('/tmp/' + sys.argv[1])", monkeypatch)
    picker._dialog.wait(20)
    assert str(picker.chosen()) == os.path.join("/tmp", "Choose")
    assert picker.chosen() is None

    _answer(picker, "print()", monkeypatch)
    picker._dialog.wait(20)
    assert picker.chosen() is None


# ---------------------------------------------------------------------------
# getting there and back
# ---------------------------------------------------------------------------
def test_the_way_back_leads_through_the_menu(renderer):
    _open(renderer)
    _click(renderer, "close")
    assert not renderer.state.design_open
    assert renderer.state.menu_open

    _open(renderer)
    escape = pygame.event.Event(pygame.KEYDOWN, key=pygame.K_ESCAPE, unicode="")
    _click(renderer, "bot_name", c.LEFT)
    renderer._handle_key(escape)
    assert renderer.state.design_open and not renderer.state.name_editor_open
    renderer._handle_key(escape)
    # The game waits as long as the menu is open.
    assert renderer.state.menu_open and not renderer.state.design_open
    renderer._handle_key(escape)
    assert not renderer.state.menu_open


def test_a_new_match_keeps_the_design(renderer):
    renderer.state.design = Design(table="walnut", bot_names=("Sepp", "", ""))
    renderer.state.clear_table()

    assert renderer.state.design.table == "walnut"
    assert renderer.state.bot_name(c.LEFT) == "Sepp"


def test_language_and_design_are_remembered_side_by_side():
    settings.save_language(Language.ENGLISH)
    settings.save_design(Design(table="walnut"))
    settings.save_language(Language.ENGLISH)

    assert settings.load_language() is Language.ENGLISH
    assert settings.load_design() == Design(table="walnut")


@pytest.mark.parametrize(
    "design",
    [
        None,
        "oak",
        {"table": "marble", "card_back": 3, "card_set": ["tavern"]},
        {"bot_names": ["Sepp"], "bot_pictures": [1, 2, 3]},
        {"bot_names": "abc"},
    ],
)
def test_an_unknown_design_leads_to_the_default(settings_file, design):
    settings_file.parent.mkdir()
    settings_file.write_text(json.dumps({"design": design}))

    assert settings.load_design() == Design()


def test_a_card_in_the_hand_is_not_scaled():
    """The pictures of the decks are only sharp at their own size."""

    width, height = card_size(_PRINTED[0], c.HAND_CARD_SIZE)
    size = (width * c.RENDER_SCALE, height * c.RENDER_SCALE)
    assert size == card_sheets.SHEET_CARD_SIZE


def test_the_real_decks_are_complete():
    """Only where their pictures are, see card_sheets.py."""

    pygame.display.set_mode((10, 10))
    for name in _PRINTED:
        if name not in card_sheets.available_card_sets():
            pytest.skip(f"The picture of {name} is missing")
        for card in Cards().deck:
            image = card_sheets.printed_card(name, card.card_color, card.card_type)
            assert image.get_size() == card_sheets.SHEET_CARD_SIZE
        # The Herz Sau shows some red, the Grün Sau some green.
        for color, channel in ((Color.HERZ, 0), (Color.GRUEN, 1)):
            sau = card_sheets.printed_card(name, color, Type.SAU)
            average = pygame.transform.average_color(sau)
            assert average[channel] == max(average[:3])
