"""The simulated rules have to match the ones the real game enforces."""

import random

import pytest

from card_classes.CardPowerCalculator import (
    GeierCardPowerCalculator,
    SauspielCardPowerCalculator,
    SoloCardPowerCalculator,
    WenzCardPowerCalculator,
)
from card_classes.Cards import Color, Type
from input_validators.CardDecisionValidator import (
    GeierCardDecisionValidator,
    SauspielCardDecisionValidator,
    SoloCardDecisionValidator,
    WenzCardDecisionValidator,
)
from player_classes.hand_simulation import (
    CHOOSERLESS,
    FULL_DECK,
    CardRules,
    HandState,
    card_id,
    finish_trick,
    legal_cards,
    play_out,
    ramsch_result,
    team_result,
)


def _trumps(types, color=None):
    return [c for c in FULL_DECK if c.card_type in types or c.card_color == color]


def _game(mode):
    ober_unter = (Type.OBER, Type.UNTER)
    if mode == "Sauspiel":
        call_sau = next(
            card
            for card in FULL_DECK
            if card.card_color == Color.GRUEN and card.card_type == Type.SAU
        )
        validator = SauspielCardDecisionValidator(call_sau=call_sau)
        calculator = SauspielCardPowerCalculator()
        return _trumps(ober_unter, Color.HERZ), calculator, validator, call_sau
    if mode == "Solo":
        calculator = SoloCardPowerCalculator(trump_color=Color.SCHELLEN)
        validator = SoloCardDecisionValidator()
        return _trumps(ober_unter, Color.SCHELLEN), calculator, validator, None
    if mode == "Colored Wenz":
        calculator = WenzCardPowerCalculator(trump_color=Color.HERZ)
        trumps = _trumps((Type.UNTER,), Color.HERZ)
        return trumps, calculator, WenzCardDecisionValidator(), None
    if mode == "Colored Geier":
        calculator = GeierCardPowerCalculator(trump_color=Color.HERZ)
        trumps = _trumps((Type.OBER,), Color.HERZ)
        return trumps, calculator, GeierCardDecisionValidator(), None
    if mode == "Geier":
        calculator = GeierCardPowerCalculator()
        return _trumps((Type.OBER,)), calculator, GeierCardDecisionValidator(), None
    return (
        _trumps((Type.UNTER,)),
        WenzCardPowerCalculator(),
        WenzCardDecisionValidator(),
        None,
    )


@pytest.mark.parametrize(
    "mode", ["Sauspiel", "Solo", "Wenz", "Geier", "Colored Wenz", "Colored Geier"]
)
@pytest.mark.parametrize("seed", range(25))
def test_moves_and_trick_winners_match_the_real_rules(mode, seed):
    rng = random.Random(seed)
    trumps, calculator, validator, call_sau = _game(mode)
    rules = CardRules(trumps, calculator, call_sau)
    deck = list(range(32))
    rng.shuffle(deck)
    state = HandState(
        hands=[deck[seat::4] for seat in range(4)],
        sides=[0, 1, 0, 1],
        chooser_side=0,
        leader=0,
    )

    for _ in range(8):
        for _ in range(4):
            hand = state.hands[(state.leader + len(state.trick)) % 4]
            cards = [FULL_DECK[number] for number in hand]
            lead = FULL_DECK[state.trick[0]] if state.trick else None
            allowed = [
                card_id(card)
                for card in cards
                if validator.is_move_legal(card, lead, cards, trumps)
            ]
            assert sorted(legal_cards(rules, state, hand)) == sorted(allowed)

            played = rng.choice(allowed)
            hand.remove(played)
            validator.notify_card_played(
                card=FULL_DECK[played],
                was_lead=not state.trick,
                player_cards=[FULL_DECK[number] for number in hand],
            )
            state.ran_away = getattr(validator, "ran_away", False)
            state.trick.append(played)

        trick = [FULL_DECK[number] for number in state.trick]
        strongest = calculator.get_strongest_played_card(trick, trumps)
        winner = (state.leader + trick.index(strongest)) % 4
        finish_trick(rules, state)
        assert state.leader == winner

    assert sum(state.points) == 120
    assert sum(state.tricks_won) == 8


@pytest.mark.parametrize("chooser_side", [0, CHOOSERLESS])
def test_play_out_plays_every_card_once(chooser_side):
    trumps, calculator, _, call_sau = _game("Sauspiel")
    rules = CardRules(trumps, calculator, call_sau)
    deck = list(range(32))
    random.Random(1).shuffle(deck)
    state = HandState(
        hands=[deck[seat::4] for seat in range(4)],
        sides=[0, 1, 0, 1],
        chooser_side=chooser_side,
        leader=0,
    )
    untouched = state.copy()

    final = play_out(rules, state.copy(), deck[0])

    assert final.hands == [[], [], [], []]
    assert sum(final.points) == 120
    assert sum(final.tricks_won) == 8
    assert state == untouched


@pytest.mark.parametrize(
    "points, is_active, cents",
    [
        (61, True, 20),
        (60, True, -20),
        (60, False, 20),
        (90, True, 20),
        (91, True, 30),
        (90, False, 30),
        (30, True, -30),
        (30, False, -20),
        (120, True, 40),
        (0, False, -40),
    ],
)
def test_team_result(points, is_active, cents):
    assert team_result(points, is_active, game_price=20) == cents


@pytest.mark.parametrize(
    "points, tricks, seat, cents",
    [
        ([50, 40, 20, 10], [2, 2, 2, 2], 0, -90),
        ([50, 40, 20, 10], [2, 2, 2, 2], 3, 30),
        ([60, 40, 20, 0], [3, 3, 2, 0], 1, 60),
        ([91, 29, 0, 0], [7, 1, 0, 0], 0, 360),
        ([91, 29, 0, 0], [7, 1, 0, 0], 1, -120),
    ],
)
def test_ramsch_result(points, tricks, seat, cents):
    state = HandState([], [], CHOOSERLESS, 0, points=points, tricks_won=tricks)

    assert ramsch_result(state, seat, game_price=30) == cents


def test_ramsch_result_respects_the_limit():
    state = HandState(
        [], [], CHOOSERLESS, 0, points=[91, 29, 0, 0], tricks_won=[7, 1, 0, 0]
    )

    assert ramsch_result(state, 0, game_price=30, most_prices=2) == 180
    assert ramsch_result(state, 1, game_price=30, most_prices=2) == -60
    assert ramsch_result(state, 1, game_price=30, most_prices=100) == -120


@pytest.mark.parametrize(
    "mode, high_types",
    [
        ("Solo", {Type.OBER, Type.UNTER}),
        ("Colored Wenz", {Type.UNTER}),
        ("Colored Geier", {Type.OBER}),
    ],
)
def test_high_trumps_are_trumps_in_every_color(mode, high_types):
    trumps, calculator, _, _ = _game(mode)
    rules = CardRules(trumps, calculator)

    high = [card for card, is_high in zip(FULL_DECK, rules.is_high_trump) if is_high]
    assert {card.card_type for card in high} == high_types
    assert len(high) == 4 * len(high_types)
