import pytest

from card_classes.CardPowerCalculator import (
    GeierCardPowerCalculator,
    SoloCardPowerCalculator,
    WenzCardPowerCalculator,
)
from card_classes.Cards import Color, Type
from player_classes import bidding_clues as clues
from player_classes import game_evaluation, lookahead
from player_classes.game_evaluation import _rules, _sauspiel_rules
from player_classes.hand_simulation import card_id
from player_classes.lookahead import PublicView
from tests.test_game_choice import _cards
from tests.test_lookahead import _first_decision


def _ids(text):
    return [card_id(card) for card in _cards(text)]


_STRONG = _ids("EO GO HO EU HA HK E7 GA")
_WEAK = _ids("E7 E8 E9 G7 G8 S7 S8 H7")


def test_strong_hands_double_and_weak_ones_do_not():
    assert clues.doubling_clue(True)(_STRONG) > 0.9 > clues.doubling_clue(True)(_WEAK)
    assert clues.doubling_clue(False)(_WEAK) > 0.9
    assert clues.doubling_clue(False)(_STRONG) > 0  # never ruled out


def test_whoever_passed_first_is_weak():
    assert clues.passed_before_sauspiel(_WEAK) > clues.passed_before_sauspiel(_STRONG)


def test_a_sauspiel_needs_a_card_of_the_called_colour():
    likelihood = clues.sauspiel_clue(_sauspiel_rules(Color.SCHELLEN))

    assert likelihood(_STRONG) == 0
    assert likelihood(_ids("EO GO HO EU HA HK E7 S7")) == 1
    # The Ober and Unter of a colour are trumps and don't count.
    assert likelihood(_ids("EO GO HO SU HA HK E7 G7")) == 0
    assert 0 < likelihood(_WEAK) < 0.1


def test_alone_games_are_played_with_fitting_hands():
    ober_unter = (Type.OBER, Type.UNTER)
    solo = clues.solo_clue(_rules(SoloCardPowerCalculator, ober_unter, Color.HERZ))
    wenz = clues.wenz_clue(_rules(WenzCardPowerCalculator, (Type.UNTER,), None))
    geier = clues.wenz_clue(_rules(GeierCardPowerCalculator, (Type.OBER,), None))

    assert solo(_STRONG) > 0.8 > solo(_ids("SO EU HA HK H8 H7 E7 G7")) > solo(_WEAK) > 0
    assert wenz(_ids("EU GU HU EA GA S7 S8 S9")) == 1 > wenz(_WEAK) > 0
    assert wenz(_ids("EU GU HU EA GA S7 S8 S9")) > wenz(_ids("EU GU EA GA H7 S7 S8 S9"))
    assert geier(_ids("EO GO HO EA GA S7 S8 S9")) == 1 > geier(_WEAK) > 0

    # Five trumps are enough where there are only eleven.
    colored = clues.solo_clue(_rules(WenzCardPowerCalculator, (Type.UNTER,), Color.HERZ))
    five_trumps = _ids("EU GU HA HX HO EA G7 S7")
    assert colored(five_trumps) == 1 > colored(_WEAK) > 0


def test_partners_and_shooters_are_strong():
    shooter = clues.shooter_clue(_sauspiel_rules(Color.SCHELLEN))

    for clue in (clues.hochzeit_partner_clue, shooter):
        assert clue(_STRONG) > 0.8 > 0.1 > clue(_WEAK) > 0


@pytest.mark.parametrize(
    "mode", ["Sauspiel", "Wenz", "Geier", "Solo", "Colored Wenz", "Colored Geier"]
)
def test_imagined_choosers_look_like_choosers(mode, monkeypatch):
    """Picking by likelihood brings the imagined hands closer to the bidding."""

    monkeypatch.setattr(game_evaluation, "_IMAGINED_DEALS", 10)
    position = 0
    while True:
        player, _, context = _first_decision(mode, position)
        if player is not context.game_chooser:
            break
        position += 1
    view = PublicView(player, context)

    picked = lookahead.imagine_hands(view, 40)
    blind = [hand for hand in (view.imagine_hand() for _ in range(200)) if hand]

    def mean(hands):
        return sum(map(view.likelihood, hands)) / len(hands)

    assert len(picked) == 40
    assert mean(picked) > mean(blind)
    assert all(view.likelihood(hand) > 0 for hand in picked)
