"""Which game the bots play. Most tests set the values by hand; how they are
worked out is covered by test_game_evaluation."""

from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from card_classes.Cards import Card, Color, Type
from game_classes.game_modes.ColoredGeier import ColoredGeier
from game_classes.game_modes.ColoredGeierTout import ColoredGeierTout
from game_classes.game_modes.ColoredWenz import ColoredWenz
from game_classes.game_modes.ColoredWenzTout import ColoredWenzTout
from game_classes.game_modes.Geier import Geier
from game_classes.game_modes.GeierTout import GeierTout
from game_classes.game_modes.Hochzeit import Hochzeit
from game_classes.game_modes.Ramsch import Ramsch
from game_classes.game_modes.Sauspiel import Sauspiel
from game_classes.game_modes.Solo import Solo
from game_classes.game_modes.SoloTout import SoloTout
from game_classes.game_modes.Wenz import Wenz
from game_classes.game_modes.WenzTout import WenzTout
from input_validators.GameDecisionValidator import GameDecisionValidator
from player_classes.game_choice import (
    HandValue,
    accepts_hochzeit,
    accepts_ramsch,
    choose_game_mode,
    wants_to_play,
)
from player_classes.game_evaluation import GameEstimate, Stakes
from player_classes.Player import Bot

_ALL_MODES = [
    Sauspiel, Hochzeit, ColoredGeier, ColoredWenz, Geier, Wenz, Solo,
    ColoredGeierTout, ColoredWenzTout, GeierTout, WenzTout, SoloTout,
]  # fmt: skip


def _cards(text):
    """``"EO H7"`` is the Eichel Ober and the Herz Seven."""

    colors = dict(E=Color.EICHEL, G=Color.GRUEN, H=Color.HERZ, S=Color.SCHELLEN)
    types = {
        "A": Type.SAU, "X": Type.TEN, "K": Type.KOENIG, "O": Type.OBER,
        "U": Type.UNTER, "9": Type.NINE, "8": Type.EIGHT, "7": Type.SEVEN,
    }  # fmt: skip
    return [Card(colors[name[0]], types[name[1]]) for name in text.split()]


_WORTHLESS = _cards("E7 E8 E9 G7 G8 S7 S8 S9")
_ONE_TRUMP = _cards("H7 E7 E8 E9 G7 G8 S7 S8")
_ONE_TRUMP_SOLO = _cards("EO EA EX EK E9 E8 E7 GA")
_STRONG_SOLO = _cards("EO GO HO EU HA HX HK EA")
_STRONG_WENZ = _cards("EU GU HU EA EX GA GX HA")
_STRONG_GEIER = _cards("EO GO HO EA EX GA GX HA")
_SAUSPIEL = _cards("EO HO GU HA HK H7 E7 GA")


def _hand(cards, position=0, doublers=(), barred=()):
    colors = GameDecisionValidator({}).get_valid_call_sau_colors(player_cards=cards)
    ranks = frozenset(mode.rank for mode in barred)
    return HandValue(cards, position, Stakes(), colors, doublers, ranks)


def _valued(
    position=0,
    sauspiel=-100.0,
    solo=-100.0,
    wenz=-100.0,
    geier=-100.0,
    colored_wenz=-100.0,
    colored_geier=-100.0,
    ramsch=0.0,
    barred=(),
):
    hand = _hand(_WORTHLESS, position, barred=barred)
    hand.sauspiel = GameEstimate(sauspiel, Color.EICHEL)
    hand.solo = GameEstimate(solo, Color.HERZ, tout_value=-400.0)
    hand.wenz = GameEstimate(wenz, None, tout_value=-400.0)
    hand.geier = GameEstimate(geier, None, tout_value=-400.0)
    hand.colored_wenz = GameEstimate(colored_wenz, Color.GRUEN, tout_value=-400.0)
    hand.colored_geier = GameEstimate(colored_geier, Color.EICHEL, tout_value=-400.0)
    hand.ramsch = ramsch
    return hand


def _options(*modes):
    return {str(number): mode for number, mode in enumerate(modes, start=1)}


def test_a_worthwhile_sauspiel_is_only_offered_by_the_first_volunteer():
    hand = _valued(sauspiel=20)

    assert wants_to_play(hand, players_who_want_to_play_count=0)
    assert not wants_to_play(hand, players_who_want_to_play_count=1)


def test_a_losing_sauspiel_is_passed():
    assert not wants_to_play(_valued(sauspiel=-20), 0)


def test_outbidding_somebody_takes_a_better_solo_than_opening():
    hand = _valued(solo=20)

    assert wants_to_play(hand, players_who_want_to_play_count=0)
    assert not wants_to_play(hand, players_who_want_to_play_count=1)
    assert wants_to_play(_valued(wenz=60), players_who_want_to_play_count=1)


def test_the_last_player_weighs_a_sauspiel_against_the_ramsch():
    """After three passes the last player may start a Ramsch or throw the
    cards in, so a good Ramsch hand beats a thin Sauspiel."""

    assert wants_to_play(_valued(position=3, sauspiel=15, ramsch=-60), 0)
    assert not wants_to_play(_valued(position=3, sauspiel=15, ramsch=40), 0)
    # The first player can hardly count on a Ramsch.
    assert wants_to_play(_valued(position=0, sauspiel=15, ramsch=40), 0)


def test_a_dangerous_ramsch_makes_a_thin_sauspiel_attractive():
    assert not wants_to_play(_valued(position=2, sauspiel=-5, ramsch=20), 0)
    assert wants_to_play(_valued(position=2, sauspiel=-5, ramsch=-100), 0)


def test_the_most_valuable_game_is_chosen():
    options = _options(*_ALL_MODES)

    assert choose_game_mode(_valued(sauspiel=30, solo=10), options, False) is Sauspiel
    assert choose_game_mode(_valued(sauspiel=30, solo=90), options, False) is Solo
    assert choose_game_mode(_valued(wenz=80, solo=60), options, False) is Wenz
    assert choose_game_mode(_valued(geier=80, wenz=60), options, False) is Geier


def test_a_tout_is_announced_when_it_is_worth_more():
    hand = _valued(solo=150)
    hand.solo = GameEstimate(150, Color.HERZ, tout_value=250.0)

    assert choose_game_mode(hand, _options(*_ALL_MODES), False) is SoloTout


def test_weak_hands_pass_if_allowed_and_else_take_the_least_bad_game():
    hand = _valued(solo=-40, wenz=-90)
    options = _options(Wenz, Solo)

    assert choose_game_mode(hand, options, can_pass=True) is None
    assert choose_game_mode(hand, options, can_pass=False) is Solo


def test_no_legal_mode_means_passing():
    assert choose_game_mode(_valued(), {}, can_pass=True) is None


@pytest.mark.parametrize("cards", [_ONE_TRUMP, _ONE_TRUMP_SOLO])
@pytest.mark.parametrize("earlier_volunteers", [0, 1, 3])
def test_a_single_trump_always_offers_a_hochzeit(cards, earlier_volunteers):
    hand = _hand(cards)

    assert wants_to_play(hand, players_who_want_to_play_count=earlier_volunteers)
    assert choose_game_mode(hand, _options(*_ALL_MODES), False) is Hochzeit
    assert choose_game_mode(hand, _options(*_ALL_MODES[1:]), False) is Hochzeit


def test_a_single_trump_passes_once_a_higher_game_was_chosen():
    assert choose_game_mode(_hand(_ONE_TRUMP), _options(Solo), True) is None


def test_no_or_two_trumps_do_not_offer_a_hochzeit():
    assert not wants_to_play(_hand(_WORTHLESS), 0)
    assert not wants_to_play(_hand(_cards("H8 H7 E7 E8 G7 G8 S7 S8")), 0)


@pytest.mark.parametrize(
    "cards, mode",
    [
        (_STRONG_SOLO, Solo),
        (_STRONG_WENZ, Wenz),
        (_STRONG_GEIER, Geier),
        (_SAUSPIEL, Sauspiel),
    ],
)
def test_real_hands_get_the_game_they_are_made_for(cards, mode):
    hand = _hand(cards)

    assert wants_to_play(hand, players_who_want_to_play_count=0)
    chosen = choose_game_mode(hand, _options(Sauspiel, Geier, Wenz, Solo), False)
    assert chosen is mode


def test_no_sau_to_call_leaves_no_sauspiel():
    hand = _hand(_cards("EA GA SA EO HX HK H7 G7"))

    assert hand.sauspiel is None
    assert Sauspiel.rank not in hand.by_rank


def test_the_shortest_suit_is_called():
    hand = _hand(_cards("EO HO GU HA HK E7 E8 G7"))

    assert hand.sauspiel.color is Color.GRUEN


def test_hochzeit_is_accepted_by_value():
    assert accepts_hochzeit(_hand(_cards("EO GO HO EU E7 E8 G7 G8")))
    assert not accepts_hochzeit(_hand(_WORTHLESS))
    # Declining isn't free: somebody else may accept.
    assert accepts_hochzeit(SimpleNamespace(hochzeit_partnership=-2.0, scale=1.0))


def test_decisions_do_not_depend_on_the_size_of_the_stakes():
    colors = [Color.EICHEL, Color.GRUEN, Color.SCHELLEN]
    for text in ("SO EU H9 H8 E7 E8 G7 S7", "EO HO HA HX HK H7 E7 S7"):
        values = [
            HandValue(_cards(text), 1, Stakes(10 * f, 20 * f, 30 * f), colors, ())
            for f in (1, 5)
        ]
        assert values[1].passing == pytest.approx(5 * values[0].passing)
        for rank, value in values[0].by_rank.items():
            assert values[1].by_rank[rank] == pytest.approx(5 * value)
        for volunteers in (0, 1):
            assert wants_to_play(values[0], volunteers) == wants_to_play(
                values[1], volunteers
            )


def test_a_hand_full_of_trumps_cannot_accept_a_hochzeit():
    hand = _hand(_cards("EO GO HO SO EU GU HU SU"))

    assert hand.hochzeit_partnership is None
    assert not accepts_hochzeit(hand)


def test_ramsch_is_accepted_by_value():
    assert accepts_ramsch(_hand(_WORTHLESS, position=3))
    assert not accepts_ramsch(_hand(_cards("SO SU HA HX HK EA GX SK"), position=3))
    # So many high trumps win every trick: a Durchmarsch.
    assert accepts_ramsch(_hand(_cards("EO GO HO SO EU GU HA HK"), position=3))


def test_barred_games_give_no_reason_to_play():
    assert not wants_to_play(_valued(sauspiel=90, barred=[Sauspiel]), 0)
    assert not wants_to_play(_valued(wenz=90, barred=[Wenz]), 1)
    assert not wants_to_play(_valued(geier=90, barred=[Geier]), 1)
    # The next best game is still there.
    assert wants_to_play(_valued(sauspiel=90, solo=80, barred=[Sauspiel]), 0)


@pytest.mark.parametrize("earlier_volunteers", [0, 1])
def test_with_everything_barred_a_bot_always_passes(earlier_volunteers):
    for cards in (_STRONG_SOLO, _STRONG_WENZ, _SAUSPIEL, _ONE_TRUMP):
        hand = _hand(cards, position=3, barred=[*_ALL_MODES, Ramsch])
        assert not wants_to_play(hand, earlier_volunteers)


def test_only_a_sauspiel_allowed_never_outbids_anybody():
    barred = [mode for mode in _ALL_MODES if mode is not Sauspiel]

    assert not wants_to_play(_valued(sauspiel=90, solo=90, barred=barred), 1)


def test_a_barred_hochzeit_is_not_offered():
    assert not wants_to_play(_hand(_ONE_TRUMP, barred=[Hochzeit]), 0)


def test_a_barred_ramsch_is_worth_a_redeal():
    dangerous = dict(position=3, sauspiel=0, ramsch=-60)
    tempting = dict(position=3, sauspiel=15, ramsch=40)

    assert _valued(**dangerous, barred=[Ramsch]).passing == 0
    assert _valued(**tempting, barred=[Ramsch]).passing == 0
    assert wants_to_play(_valued(**tempting, barred=[Ramsch]), 0)


# Bot


def _bot(cards):
    validator = GameDecisionValidator(
        choosable_game_rank_mapping={mode: mode.rank for mode in _ALL_MODES}
    )
    validator.barred_games = frozenset(
        mode for mode in _ALL_MODES if mode.is_barred_by_default
    )
    bot = Bot(
        bot_name="Bot 1", renderer=MagicMock(), game_decision_validator=validator
    )
    bot.player_cards = cards
    return bot


def test_bot_plays_the_colour_it_valued_most():
    bot = _bot(_STRONG_SOLO)

    assert bot.ask_want_choose_game(players_who_want_to_play_count=1)
    assert bot.choose_game_mode(prev_game_mode=Sauspiel) is Solo
    assert bot.get_trump_color(Solo) is Color.HERZ


def test_bot_calls_a_sau_and_answers_offers():
    bot = _bot(_SAUSPIEL)

    assert bot.get_sau_color() is Color.EICHEL
    assert bot.ask_for_hochzeit() is True
    assert _bot(_cards("SO SU HA HX HK EA GX SK")).ask_for_ramsch() is False


def test_bot_values_every_new_hand_afresh():
    bot = _bot(_STRONG_SOLO)
    assert bot.ask_want_choose_game(players_who_want_to_play_count=0)

    bot.player_cards = _WORTHLESS
    assert not bot.ask_want_choose_game(players_who_want_to_play_count=0)


def test_bot_never_chooses_a_barred_game():
    bot = _bot(_STRONG_SOLO)
    assert bot.choose_game_mode(prev_game_mode=None) is Solo

    bot.game_decision_validator.barred_games |= {Solo, SoloTout}
    assert bot.choose_game_mode(prev_game_mode=None) not in (Solo, SoloTout)
    assert bot.choose_game_mode(prev_game_mode=Wenz, quitting_possible=True) is None


def test_bots_know_the_games_by_their_real_ranks():
    ranks = set(_hand(_SAUSPIEL).by_rank)

    assert ranks == {mode.rank for mode in _ALL_MODES if mode is not Hochzeit}


def test_no_time_is_spent_on_a_barred_geier():
    hand = _hand(_STRONG_GEIER, barred=[Geier, GeierTout])

    assert not {Geier.rank, GeierTout.rank} & set(hand.by_rank)
    assert "geier" not in vars(hand)


def test_every_colored_game_gets_its_own_trump_color():
    hand = _valued(colored_wenz=80)

    assert choose_game_mode(hand, _options(*_ALL_MODES), False) is ColoredWenz
    for mode, color in (
        (Solo, Color.HERZ),
        (SoloTout, Color.HERZ),
        (ColoredWenz, Color.GRUEN),
        (ColoredWenzTout, Color.GRUEN),
        (ColoredGeier, Color.EICHEL),
        (ColoredGeierTout, Color.EICHEL),
    ):
        assert hand.trump_color(mode.rank) is color


@pytest.mark.parametrize(
    "cards, mode",
    [
        (_cards("EU GU SX SK SO S9 S8 EA"), ColoredWenz),
        (_cards("EO GO SX SK SU S9 S8 EA"), ColoredGeier),
    ],
)
def test_colored_games_are_chosen_with_fitting_hands(cards, mode):
    hand = _hand(cards)

    options = _options(Sauspiel, ColoredGeier, ColoredWenz, Geier, Wenz)
    assert choose_game_mode(hand, options, False) is mode
    assert hand.trump_color(mode.rank) is Color.SCHELLEN
