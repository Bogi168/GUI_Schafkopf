import random
from dataclasses import replace
from unittest.mock import MagicMock

import pytest

from benchmarks.bot_duel import Brain, play_deal
from player_classes import game_evaluation, lookahead, shooting
from player_classes.game_evaluation import Stakes
from player_classes.hand_simulation import card_id
from player_classes.lookahead import PublicView
from player_classes.Player import Bot
from player_classes.shooting import expected_gain, wants_to_shoot
from tests.test_game_choice import _cards
from tests.test_lookahead import _deals, _first_decision, _first_legal, _others


@pytest.fixture(autouse=True)
def quick_thinking(monkeypatch):
    monkeypatch.setattr(lookahead, "_IMAGINED_HANDS", 10)
    monkeypatch.setattr(game_evaluation, "_IMAGINED_DEALS", 10)
    monkeypatch.setattr(shooting, "_IMAGINED_HANDS", 40)


def _defender(mode, hand=None):
    """An opponent of the chooser about to play the first card, if possible
    with the given hand."""

    for position in range(4):
        player, _, context = _first_decision(mode, position)
        if context.game_chooser is player or context.plays_for_chooser:
            continue
        if hand is not None:
            # Nobody has played yet, so any hand is possible.
            context = replace(context, current_trick=[])
            player.player_cards = _cards(hand)
        return player, context
    raise AssertionError("Everybody plays for the chooser")


_DOMINANT = "EO GO HO SO EU GU HA EA"
_HOPELESS = "E7 E8 G7 G8 G9 S7 S8 S9"


def test_shoots_only_with_a_strong_hand():
    assert wants_to_shoot(*_defender("Solo", _DOMINANT))
    assert not wants_to_shoot(*_defender("Solo", _HOPELESS))


def test_a_better_hand_promises_more():
    dominant = expected_gain(*_defender("Hochzeit", _DOMINANT))
    hopeless = expected_gain(*_defender("Hochzeit", _HOPELESS))

    assert dominant > 0 > hopeless


def test_the_gain_grows_with_the_stakes(monkeypatch):
    monkeypatch.setattr(shooting, "expected_gain", lambda player, context: 50.0)
    player, context = _defender("Solo")
    player.stakes = Stakes()
    assert wants_to_shoot(player, context)

    player.stakes = Stakes(base_price=20, call_price=40, alone_price=60)
    assert not wants_to_shoot(player, context)


def test_does_not_shoot_without_an_idea_of_the_hidden_cards(monkeypatch):
    monkeypatch.setattr(shooting, "imagine_hands", lambda *args: [])
    player, context = _defender("Solo", _DOMINANT)

    assert expected_gain(player, context) is None
    assert not wants_to_shoot(player, context)


def test_a_wenz_takes_a_trump_majority(monkeypatch):
    monkeypatch.setattr(shooting, "expected_gain", lambda player, context: 1000.0)

    assert wants_to_shoot(*_defender("Wenz", "EU GU HU E7 E8 G7 G8 S7"))
    assert not wants_to_shoot(*_defender("Wenz", "EU GU HA EA GA SA G8 S7"))


def test_a_tout_takes_a_sure_trick_to_shoot_and_all_of_them_to_answer():
    player, context = _defender("Solo", "EO E7 E8 G7 G8 S7 S8 S9")
    context = replace(context, is_tout=True)
    assert wants_to_shoot(player, context)
    player.player_cards = _cards("GO E7 E8 G7 G8 S7 S8 S9")
    assert not wants_to_shoot(player, context)

    chooser = context.game_chooser
    chooser.player_cards = _cards("EO GO HO SO EU GU HU SU")
    order = context.table_order
    context = replace(
        context,
        shooters=[player],
        team_knowledge=replace(
            context.team_knowledge,
            teammates=[],
            opponents=[other for other in order if other is not chooser],
        ),
    )
    assert wants_to_shoot(chooser, context, shoots_back=True)
    chooser.player_cards = _cards("EO HO SO EU GU HU SU E7")
    assert not wants_to_shoot(chooser, context, shoots_back=True)


def test_a_shooter_is_imagined_with_a_strong_hand():
    player, context = _defender("Solo")
    shooter = next(
        other
        for other in context.table_order
        if other not in (player, context.game_chooser)
    )

    def strength(context):
        view = PublicView(player, context)
        seat = context.table_order.index(shooter)
        trumps = set(view.rules.trumps_by_power)
        hands = lookahead.imagine_hands(view, 60, 8)
        return sum(len(trumps.intersection(hand.hands[seat])) for hand in hands)

    assert strength(replace(context, shooters=[shooter])) > strength(context)


@pytest.mark.parametrize("mode", ["Sauspiel", "Hochzeit", "Solo", "Ramsch"])
def test_bots_judge_a_shot_without_the_other_hands(mode, monkeypatch):
    asked = []

    def gain(player, context):
        random.seed(1)
        return expected_gain(player, context)

    def shoots(player, context, shoots_back=False):
        view = PublicView(player, context)
        others = _others(context)
        real_hands = [other.player_cards for other in others]
        assert sorted(view.unseen) == sorted(
            card_id(card) for hand in real_hands for card in hand
        )
        for seat, other in enumerate(context.table_order):
            assert len(other.player_cards) == view.hand_sizes[seat]

        expected = gain(player, context)
        assert expected is not None
        hidden = [card for hand in real_hands for card in hand]
        random.shuffle(hidden)
        for other, hand in zip(others, real_hands):
            other.player_cards = [hidden.pop() for _ in hand]
        assert gain(player, context) == expected
        for other, hand in zip(others, real_hands):
            other.player_cards = hand
        asked.append(shoots_back)
        return not shoots_back

    monkeypatch.setattr("player_classes.Player.wants_to_shoot", shoots)
    for seed in _deals(mode, 5):
        play_deal(seed, [Brain(_first_legal)] * 4)

    assert False in asked
    assert (True in asked) == (mode != "Ramsch")


def test_a_bot_that_sees_nothing_does_not_shoot():
    bot = Bot("Bot 1", renderer=MagicMock(), game_decision_validator=MagicMock())
    bot.player_cards = _cards(_DOMINANT)

    assert bot.ask_shoot() is False
