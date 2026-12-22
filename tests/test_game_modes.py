import pytest
from unittest.mock import MagicMock

from card_classes.Cards import Card, Color, Type
from schafkopf_classes.Schafkopf import Schafkopf
from system.custom_exceptions import GameNotPlayableError

from game_classes.game_modes.Sauspiel import Sauspiel
from game_classes.game_modes.ColoredGeier import ColoredGeier
from game_classes.game_modes.ColoredGeierTout import ColoredGeierTout
from game_classes.game_modes.ColoredWenz import ColoredWenz
from game_classes.game_modes.ColoredWenzTout import ColoredWenzTout
from game_classes.game_modes.Geier import Geier
from game_classes.game_modes.GeierTout import GeierTout
from game_classes.game_modes.Wenz import Wenz
from game_classes.game_modes.WenzTout import WenzTout
from game_classes.game_modes.Solo import Solo
from game_classes.game_modes.SoloTout import SoloTout
from game_classes.game_modes.Hochzeit import Hochzeit
from game_classes.game_modes.Ramsch import Ramsch


@pytest.fixture
def schafkopf(players):
    schafkopf = Schafkopf(
        renderer=MagicMock(), base_price=10, call_price=20, alone_price=30
    )
    schafkopf.players = players
    schafkopf.amount_game_value_doubles = 1
    return schafkopf


def assert_base_kwargs(kwargs, schafkopf):
    assert kwargs["cards"] is schafkopf.cards
    assert kwargs["renderer"] is schafkopf.renderer
    assert kwargs["players"] is schafkopf.players
    assert kwargs["amount_game_value_doubles"] == schafkopf.amount_game_value_doubles


def test_sauspiel_gather_kwargs(schafkopf, player_1, monkeypatch):
    monkeypatch.setattr(player_1, "get_sau_color", lambda: Color.EICHEL)

    kwargs = Sauspiel.gather_kwargs(chooser=player_1, schafkopf=schafkopf)

    assert_base_kwargs(kwargs, schafkopf)
    assert kwargs["game_chooser"] is player_1
    assert kwargs["base_price"] == schafkopf.base_price
    assert kwargs["call_price"] == schafkopf.call_price
    assert kwargs["sau_color"] == Color.EICHEL
    assert set(kwargs.keys()) == {
        "cards",
        "renderer",
        "players",
        "amount_game_value_doubles",
        "game_chooser",
        "base_price",
        "call_price",
        "sau_color",
    }


def test_wenz_gather_kwargs(schafkopf, player_1):
    kwargs = Wenz.gather_kwargs(chooser=player_1, schafkopf=schafkopf)

    assert_base_kwargs(kwargs, schafkopf)
    assert kwargs["game_chooser"] is player_1
    assert kwargs["base_price"] == schafkopf.base_price
    assert kwargs["alone_price"] == schafkopf.alone_price
    assert set(kwargs.keys()) == {
        "cards",
        "renderer",
        "players",
        "amount_game_value_doubles",
        "game_chooser",
        "base_price",
        "alone_price",
    }


def test_wenz_tout_gather_kwargs_same_shape_as_wenz(schafkopf, player_1):
    wenz_kwargs = Wenz.gather_kwargs(chooser=player_1, schafkopf=schafkopf)
    wenz_tout_kwargs = WenzTout.gather_kwargs(chooser=player_1, schafkopf=schafkopf)

    assert set(wenz_tout_kwargs.keys()) == set(wenz_kwargs.keys())
    assert_base_kwargs(wenz_tout_kwargs, schafkopf)
    assert wenz_tout_kwargs["game_chooser"] is player_1
    assert wenz_tout_kwargs["base_price"] == schafkopf.base_price
    assert wenz_tout_kwargs["alone_price"] == schafkopf.alone_price


@pytest.mark.parametrize("mode", [Geier, GeierTout])
def test_geier_is_a_wenz_with_ober_as_trumps(mode, schafkopf, player_1, geier_trumps):
    kwargs = mode.gather_kwargs(chooser=player_1, schafkopf=schafkopf)
    game = mode(**kwargs)

    assert set(kwargs) == set(
        Wenz.gather_kwargs(chooser=player_1, schafkopf=schafkopf)
    )
    assert game.trumps == geier_trumps
    assert game.is_tout is (mode is GeierTout)


@pytest.mark.parametrize(
    "mode, high_type, low_type",
    [
        (ColoredWenz, Type.UNTER, Type.OBER),
        (ColoredWenzTout, Type.UNTER, Type.OBER),
        (ColoredGeier, Type.OBER, Type.UNTER),
        (ColoredGeierTout, Type.OBER, Type.UNTER),
    ],
)
def test_colored_games_add_the_chosen_color_to_the_trumps(
    mode, high_type, low_type, schafkopf, player_1, monkeypatch
):
    asked = []
    monkeypatch.setattr(
        player_1,
        "get_trump_color",
        lambda game_mode: asked.append(game_mode) or Color.GRUEN,
    )

    game = mode(**mode.gather_kwargs(chooser=player_1, schafkopf=schafkopf))

    assert asked == [mode]
    colors = (Color.EICHEL, Color.GRUEN, Color.HERZ, Color.SCHELLEN)
    types = (Type.SAU, Type.TEN, Type.KOENIG, low_type)
    types += (Type.NINE, Type.EIGHT, Type.SEVEN)
    assert game.trumps == [Card(color, high_type) for color in colors] + [
        Card(Color.GRUEN, card_type) for card_type in types
    ]
    assert game.display_detail() == "Grün trump"
    assert game.display_detail_color() is Color.GRUEN
    assert game.is_barred_by_default


def test_solo_gather_kwargs(schafkopf, player_1, monkeypatch):
    monkeypatch.setattr(player_1, "get_trump_color", lambda game_mode: Color.HERZ)

    kwargs = Solo.gather_kwargs(chooser=player_1, schafkopf=schafkopf)

    assert_base_kwargs(kwargs, schafkopf)
    assert kwargs["game_chooser"] is player_1
    assert kwargs["base_price"] == schafkopf.base_price
    assert kwargs["alone_price"] == schafkopf.alone_price
    assert kwargs["trump_color"] == Color.HERZ
    assert set(kwargs.keys()) == {
        "cards",
        "renderer",
        "players",
        "amount_game_value_doubles",
        "game_chooser",
        "base_price",
        "alone_price",
        "trump_color",
    }


def test_solo_tout_gather_kwargs_same_shape_as_solo(schafkopf, player_1, monkeypatch):
    monkeypatch.setattr(player_1, "get_trump_color", lambda game_mode: Color.GRUEN)

    solo_kwargs = Solo.gather_kwargs(chooser=player_1, schafkopf=schafkopf)
    solo_tout_kwargs = SoloTout.gather_kwargs(chooser=player_1, schafkopf=schafkopf)

    assert set(solo_tout_kwargs.keys()) == set(solo_kwargs.keys())
    assert_base_kwargs(solo_tout_kwargs, schafkopf)
    assert solo_tout_kwargs["game_chooser"] is player_1
    assert solo_tout_kwargs["base_price"] == schafkopf.base_price
    assert solo_tout_kwargs["alone_price"] == schafkopf.alone_price
    assert solo_tout_kwargs["trump_color"] == Color.GRUEN


def test_hochzeit_gather_kwargs_with_partner(schafkopf, player_1, player_2, monkeypatch):
    monkeypatch.setattr(
        schafkopf, "get_hochzeit_partner", lambda game_chooser: player_2
    )

    kwargs = Hochzeit.gather_kwargs(chooser=player_1, schafkopf=schafkopf)

    assert_base_kwargs(kwargs, schafkopf)
    assert kwargs["alone_price"] == schafkopf.alone_price
    assert kwargs["partner"] is player_2
    assert kwargs["game_chooser"] is player_1
    assert kwargs["base_price"] == schafkopf.base_price
    assert set(kwargs.keys()) == {
        "cards",
        "renderer",
        "players",
        "amount_game_value_doubles",
        "alone_price",
        "partner",
        "game_chooser",
        "base_price",
    }


def test_hochzeit_gather_kwargs_without_partner_raises(schafkopf, player_1, monkeypatch):
    monkeypatch.setattr(schafkopf, "get_hochzeit_partner", lambda game_chooser: None)

    with pytest.raises(GameNotPlayableError):
        Hochzeit.gather_kwargs(chooser=player_1, schafkopf=schafkopf)


def test_hochzeit_round_manager_knows_chooser_is_trumpless(
    schafkopf, player_1, player_2, monkeypatch
):
    monkeypatch.setattr(
        schafkopf, "get_hochzeit_partner", lambda game_chooser: player_2
    )
    game = Hochzeit(**Hochzeit.gather_kwargs(chooser=player_1, schafkopf=schafkopf))

    round_manager = game.create_round_manager()

    assert round_manager.known_trumpless == [player_1]


def test_ramsch_gather_kwargs(schafkopf):
    kwargs = Ramsch.gather_kwargs(chooser=None, schafkopf=schafkopf)

    assert_base_kwargs(kwargs, schafkopf)
    assert kwargs["alone_price"] == schafkopf.alone_price
    assert set(kwargs.keys()) == {
        "cards",
        "renderer",
        "players",
        "amount_game_value_doubles",
        "alone_price",
        "ramsch_limit",
    }


def test_hochzeit_card_swap_renders_the_swap_after_both_picks(
    schafkopf, player_1, player_2, monkeypatch, eichel_seven, herz_ober
):
    monkeypatch.setattr(
        schafkopf, "get_hochzeit_partner", lambda game_chooser: player_2
    )
    game = Hochzeit(**Hochzeit.gather_kwargs(chooser=player_1, schafkopf=schafkopf))
    monkeypatch.setattr(
        player_1, "get_card_swap_decision", lambda move_validator: herz_ober
    )
    monkeypatch.setattr(
        player_2, "get_card_swap_decision", lambda move_validator: eichel_seven
    )

    game.create_teams()

    game.renderer.render_hochzeit_card_swap.assert_called_once_with(
        chooser=player_1, partner=player_2
    )
    assert herz_ober in player_2.player_cards
    assert eichel_seven in player_1.player_cards
