"""Tests for the strength benchmark, and for the bots playing fair."""

import math
import sys
from collections import Counter

import pytest

from benchmarks.bot_duel import Gain, duel, load_strategy, mean_and_margin, play_deal, report
from player_classes import lookahead
from player_classes.card_play_strategy import choose_card_to_play


@pytest.fixture(autouse=True)
def quick_thinking(monkeypatch):
    monkeypatch.setattr(lookahead, "_IMAGINED_HANDS", 10)


def _first_legal(player, legal_cards, context):
    return legal_cards[0]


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
    gains = duel(range(60), _first_legal, choose_card_to_play)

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

    played_modes = Counter()
    for seed in range(1000):
        deal = play_deal(seed, [_first_legal] * 4)
        if deal is not None and played_modes[deal.mode] < 5:
            play_deal(seed, [fair_strategy] * 4)
            played_modes[deal.mode] += 1

    assert {"Sauspiel", "Hochzeit", "Solo", "Ramsch", "Wenz"} <= set(played_modes)


def test_load_strategy_keeps_the_revisions_apart():
    """The old card play must not pick up helpers of the working copy, nor
    leave its own behind."""

    baseline = load_strategy("HEAD")

    assert baseline is not choose_card_to_play
    helper = baseline.__globals__["with_suspected_teams"]
    assert helper is not choose_card_to_play.__globals__["with_suspected_teams"]
    assert sys.modules["player_classes.lookahead"] is lookahead
