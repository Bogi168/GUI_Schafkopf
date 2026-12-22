import pytest

from card_classes.Cards import Card, Color, Type
from player_classes import game_evaluation
from player_classes.bidding_clues import STRENGTHS
from player_classes.bot_strategy import is_worth_doubling
from player_classes.game_evaluation import (
    DOUBLING_STRENGTHS,
    Stakes,
    estimate_colored_geier,
    estimate_colored_wenz,
    estimate_geier,
    estimate_hochzeit_partnership,
    estimate_ramsch,
    estimate_sauspiel,
    estimate_solo,
    estimate_wenz,
)
from player_classes.hand_simulation import FULL_DECK, card_id
from tests.test_game_choice import _cards

_STAKES = Stakes()
_UNBEATABLE_SOLO = _cards("EO GO HO SO EU GU HU SU")
_UNBEATABLE_WENZ = _cards("EU GU HU SU EA EX EK EO")
_WORTHLESS = _cards("E7 E8 E9 G7 G8 S7 S8 S9")


def test_an_unbeatable_solo_is_worth_its_full_price():
    solo = estimate_solo(_UNBEATABLE_SOLO, 0, _STAKES)

    # 30 for the game, 80 for eight runners, 20 for schneider and schwarz.
    assert solo.value == 3 * (30 + 80 + 20)
    # A Tout has no schneider or schwarz, but counts twice.
    assert solo.tout_value == 3 * 2 * (30 + 80)


def test_a_wenz_counts_from_two_runners():
    wenz = estimate_wenz(_UNBEATABLE_WENZ, 0, _STAKES)

    assert wenz.value == 3 * (30 + 40 + 20)


def test_a_geier_is_a_wenz_with_ober():
    geier = estimate_geier(_cards("EO GO HO SO EA EX EK EU"), 0, _STAKES)

    assert geier == estimate_wenz(_UNBEATABLE_WENZ, 0, _STAKES)
    assert estimate_geier(_UNBEATABLE_WENZ, 0, _STAKES).value < geier.value


def test_colored_games_find_the_best_trump_color():
    wenz = estimate_colored_wenz(_cards("EU GU HU SU SA SX SK SO"), 0, _STAKES)
    geier = estimate_colored_geier(_cards("EO GO HO SO SA SX SK SU"), 0, _STAKES)

    # 30 for the game, 80 for eight runners, 20 for schneider and schwarz.
    assert wenz.color is geier.color is Color.SCHELLEN
    assert wenz.value == geier.value == 3 * (30 + 80 + 20)
    assert wenz.tout_value == geier.tout_value == 3 * 2 * (30 + 80)


def test_values_follow_the_stakes():
    double = Stakes(base_price=20, call_price=40, alone_price=60)

    for hand in (_UNBEATABLE_SOLO, _WORTHLESS):
        assert estimate_solo(hand, 0, double).value == pytest.approx(
            2 * estimate_solo(hand, 0, _STAKES).value
        )


def test_better_hands_are_worth_more():
    strong, weak = _cards("EO HO GU HA HK H7 E7 GA"), _cards("SO H8 E7 E8 G7 S7 S8 S9")

    def sauspiel(hand):
        return estimate_sauspiel(hand, 0, Color.EICHEL, _STAKES).value

    assert sauspiel(strong) > 10 > -10 > sauspiel(weak)
    assert estimate_ramsch(_WORTHLESS, 3, _STAKES) > 0
    assert estimate_ramsch(_cards("SO SU HA HX HK EA GX SK"), 3, _STAKES) < 0


def test_winning_every_ramsch_trick_is_a_durchmarsch():
    # 30 cents from everybody, doubled for each of the three without a trick.
    value = estimate_ramsch(_UNBEATABLE_SOLO, 3, _STAKES)

    assert value == 3 * 30 * 2**3


def test_a_ramsch_limit_caps_what_is_at_stake():
    limited = Stakes(ramsch_limit=60)

    assert estimate_ramsch(_UNBEATABLE_SOLO, 3, limited, ()) == 3 * 60
    # Doubles count towards the limit, so less is left before doubling.
    assert estimate_ramsch(_UNBEATABLE_SOLO, 3, limited, (0,)) == 3 * 30
    risky = _cards("SO SU HA HX HK EA GX SK")
    assert estimate_ramsch(risky, 3, _STAKES) < estimate_ramsch(risky, 3, limited) < 0


def test_the_same_hand_is_always_worth_the_same():
    hand = _cards("EO HO GU HA HK H7 E7 GA")

    first = estimate_sauspiel(hand, 1, Color.EICHEL, _STAKES, (2,))

    assert first == estimate_sauspiel(hand[::-1], 1, Color.EICHEL, _STAKES, (2,))


def test_an_opponent_who_doubled_makes_a_solo_worth_less(monkeypatch):
    monkeypatch.setattr(game_evaluation, "_IMAGINED_DEALS", 1000)
    hand = _cards("EO HO GU HA HX HK E7 GA")

    def solo(doublers):
        return estimate_solo(hand, 0, _STAKES, doublers).value

    assert solo((1,)) < solo(())


@pytest.mark.parametrize("doublers", [None, (), (2,), (0, 1, 3)])
def test_imagined_deals_are_complete_and_fit_the_doubling(doublers):
    hand = _cards("EO HO GU HA HK H7 E7 GA")

    deals = game_evaluation._imagine_deals(hand, 1, doublers)

    assert len(deals) == game_evaluation._IMAGINED_DEALS
    fitting = 0
    for hands in deals:
        assert sorted(hands[1]) == sorted(map(card_id, hand))
        assert sorted(card for cards in hands for card in cards) == list(range(32))
        assert all(len(cards) == 8 for cards in hands)
        if doublers is not None:
            fitting += sum(
                is_worth_doubling(
                    sum(DOUBLING_STRENGTHS[card] for card in hands[seat][:4]),
                    sum(doubler < seat for doubler in doublers),
                )
                == (seat in doublers)
                for seat in (0, 2, 3)
            )
    if doublers is not None:
        # Hands dealt last have to take what is left.
        assert fitting > 0.95 * 3 * len(deals)


def test_partnership_uses_the_chosen_swap_card():
    given = []

    def swap(cards):
        given.append(cards)
        return next(card for card in cards if card.card_type is Type.SEVEN)

    strong = _cards("EO GO HO EU HA E7 G7 G8")
    value = estimate_hochzeit_partnership(strong, 2, _STAKES, swap)

    assert value > 0
    assert given == [strong]


def test_strengths_match_the_deck():
    ober = card_id(Card(Color.EICHEL, Type.OBER))
    assert len(STRENGTHS) == len(FULL_DECK)
    assert STRENGTHS[ober] == max(STRENGTHS)
