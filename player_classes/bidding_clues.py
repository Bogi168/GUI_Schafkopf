"""What the bidding gives away about everybody's cards.

Before the first card is played, the table has heard who doubled after the
first half of their hand, who passed and who plays which game. A player keeps
that in mind when picturing the hidden hands: whoever plays a Wenz has
Unters and Saus, whoever passed before a Sauspiel has a weak hand.

The numbers are what hands looked like in 6,000 deals between bots. They are
kept soft, since people bid less predictably.
"""

from __future__ import annotations

from collections.abc import Callable

from player_classes.bot_strategy import (
    COLORED_WENZ_TRUMP_COUNT,
    hand_strength,
    trump_strength,
)
from player_classes.hand_simulation import FULL_DECK, TRUMP_SUIT, CardRules

# hand_strength of single cards; the strength of a hand is their sum.
STRENGTHS = [hand_strength([card]) for card in FULL_DECK]
_SAU_POINTS = 11

# Nobody doubles with a whole hand of the first strength, everybody with one
# of the second.
_NEVER_DOUBLES = 4.0
_ALWAYS_DOUBLES = 13.0

_PASSING_STRENGTH = 8.0
_SAUSPIEL_STRENGTH = 8.0
_WEAK_SAUSPIEL_STRENGTH = 6.0
_SOLO_TRUMPS = 6
# In a Colored Wenz or Colored Geier (530 games: 93% had 5 or more).
_COLORED_WENZ_TRUMPS = 5
_WENZ_TRUMPS_AND_SAUS = 4

# Between these strengths it gets ever more likely that somebody plays alone
# or accepts a Hochzeit (measured in 1,300 games: a Solo has a strength of
# 13.5 on average, a Wenz of 10.5 and the partner in a Hochzeit of 12.5).
_SOLO_STRENGTHS = (10.5, 15.0)
_WENZ_STRENGTHS = (7.0, 12.0)
_HOCHZEIT_PARTNER_STRENGTHS = (9.0, 15.0)
# The same for shooting (1,100 shots that pay on average).
_SHOOTER_STRENGTHS = (6.0, 11.0)

# Nothing is impossible unless the rules say so.
_UNLIKELY = 0.05

# How likely somebody with these cards would have bid the way they did.
Clue = Callable[[list[int]], float]


def _strength(hand: list[int]) -> float:
    return sum(map(STRENGTHS.__getitem__, hand))


def _rising(strength: float, bounds: tuple[float, float]) -> float:
    low, high = bounds
    return min(1.0, max(_UNLIKELY, (strength - low) / (high - low)))


def _strengths_in(rules: CardRules) -> list[float]:
    trumps = [FULL_DECK[card] for card in rules.trumps_by_power]
    return [trump_strength([card], trumps) for card in FULL_DECK]


def doubling_clue(doubled: bool) -> Clue:
    def likelihood(hand: list[int]) -> float:
        chance = (_strength(hand) - _NEVER_DOUBLES) / (
            _ALWAYS_DOUBLES - _NEVER_DOUBLES
        )
        chance = min(1 - _UNLIKELY, max(_UNLIKELY, chance))
        return chance if doubled else 1 - chance

    return likelihood


def passed_before_sauspiel(hand: list[int]) -> float:
    """Whoever passes while nobody has volunteered has no Sauspiel."""

    return 1.0 if _strength(hand) <= _PASSING_STRENGTH else 0.3


def sauspiel_clue(rules: CardRules) -> Clue:
    def likelihood(hand: list[int]) -> float:
        # Only a colour one holds oneself may be called.
        if not any(rules.suit[card] == rules.call_suit for card in hand):
            return 0.0
        strength = _strength(hand)
        if strength >= _SAUSPIEL_STRENGTH:
            return 1.0
        return 0.5 if strength >= _WEAK_SAUSPIEL_STRENGTH else _UNLIKELY

    return likelihood


def solo_clue(rules: CardRules) -> Clue:
    """Also for a Colored Wenz or Colored Geier, which has fewer trumps."""

    is_colored_wenz = len(rules.trumps_by_power) == COLORED_WENZ_TRUMP_COUNT
    expected_trumps = _COLORED_WENZ_TRUMPS if is_colored_wenz else _SOLO_TRUMPS
    strengths = _strengths_in(rules)

    def likelihood(hand: list[int]) -> float:
        trumps = sum(rules.suit[card] == TRUMP_SUIT for card in hand)
        fit = 1.0 if trumps >= expected_trumps else _UNLIKELY
        if is_colored_wenz:
            return fit
        return fit * _rising(sum(strengths[card] for card in hand), _SOLO_STRENGTHS)

    return likelihood


def wenz_clue(rules: CardRules) -> Clue:
    """Also right for a Geier, whose trumps are in its ``rules``."""

    strengths = _strengths_in(rules)

    def likelihood(hand: list[int]) -> float:
        strength = _rising(sum(strengths[card] for card in hand), _WENZ_STRENGTHS)
        good_cards = sum(
            rules.suit[card] == TRUMP_SUIT or rules.points[card] == _SAU_POINTS
            for card in hand
        )
        if good_cards >= _WENZ_TRUMPS_AND_SAUS:
            return strength
        almost = good_cards == _WENZ_TRUMPS_AND_SAUS - 1
        return strength * (0.3 if almost else _UNLIKELY)

    return likelihood


def hochzeit_partner_clue(hand: list[int]) -> float:
    """Whoever accepts a Hochzeit thinks they can win it nearly alone."""

    return _rising(_strength(hand), _HOCHZEIT_PARTNER_STRENGTHS)


def shooter_clue(rules: CardRules) -> Clue:
    strengths = _strengths_in(rules)

    def likelihood(hand: list[int]) -> float:
        return _rising(sum(strengths[card] for card in hand), _SHOOTER_STRENGTHS)

    return likelihood
