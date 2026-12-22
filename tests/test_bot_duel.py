"""Tests for the strength benchmark, and for the bots playing fair."""

import math

import pytest

from benchmarks.bot_duel import Gain, duel, mean_and_margin, play_deal, report
from player_classes.card_play_strategy import choose_card_to_play


def test_play_deal_is_reproducible_and_zero_sum():
    first = play_deal(3, [choose_card_to_play] * 4)

    assert first is not None
    assert first == play_deal(3, [choose_card_to_play] * 4)
    assert sum(first.money) == 0


def test_play_deal_skips_other_modes():
    mode = play_deal(3, [choose_card_to_play] * 4).mode

    assert play_deal(3, [choose_card_to_play] * 4, only_mode=mode) is not None
    assert play_deal(3, [choose_card_to_play] * 4, only_mode="Other") is None


def test_a_strategy_gains_nothing_over_itself():
    gains = duel(range(10), choose_card_to_play, choose_card_to_play)

    assert gains
    assert all(gain.overall == 0 for gain in gains)


def test_a_reckless_strategy_does_worse():
    def first_legal(player, legal_cards, context):
        return legal_cards[0]

    gains = duel(range(150), first_legal, choose_card_to_play)

    assert sum(gain.overall for gain in gains) < 0


def test_mean_and_margin():
    assert mean_and_margin([1.0]) == (1.0, math.inf)
    mean, margin = mean_and_margin([1.0, 3.0])
    assert mean == 2.0
    assert margin == pytest.approx(1.96)


def test_report_lists_modes_and_roles():
    text = report([Gain("Solo", {"chooser": 4.0, "defender": 0.0}, 1.0)])

    assert "Solo" in text and "chooser" in text and "+4.000" in text
    assert report([]) == "No hand was played."


class _HiddenCards(list):
    """Stands in for cards the deciding bot must not look at."""

    def _peek(self, *args):
        raise AssertionError("A bot looked at cards it cannot see")

    __iter__ = __len__ = __getitem__ = __contains__ = __bool__ = __eq__ = _peek


def test_bots_never_look_at_the_other_hands():
    table = []

    def fair_strategy(player, legal_cards, context):
        if player not in table:
            table.append(player)
        knowledge = context.team_knowledge
        others = knowledge.teammates + knowledge.opponents + knowledge.unknown
        assert len(others) == 3
        hands = [other.player_cards for other in others]
        for other in others:
            other.player_cards = _HiddenCards()
        try:
            return choose_card_to_play(player, legal_cards, context)
        finally:
            for other, hand in zip(others, hands):
                other.player_cards = hand

    modes = set()
    for seed in range(400):
        played = play_deal(seed, [fair_strategy] * 4)
        if played is not None:
            modes.add(played.mode)

    assert {"Sauspiel", "Hochzeit", "Solo", "Ramsch", "Wenz"} <= modes
