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

from player_classes.bot_strategy import COLORED_WENZ_TRUMP_COUNT, hand_strength
from player_classes.hand_simulation import FULL_DECK, TRUMP_SUIT, CardRules

# hand_strength of single cards; the strength of a hand is their sum.
STRENGTHS = [hand_strength([card]) for card in FULL_DECK]
_SAU_POINTS = 11

# Nobody doubles with a whole hand of the first strength, everybody with one
# of the second.
_NEVER_DOUBLES = 5.0
_ALWAYS_DOUBLES = 14.0

_PASSING_STRENGTH = 8.0
_SAUSPIEL_STRENGTH = 8.0
_WEAK_SAUSPIEL_STRENGTH = 6.0
_SOLO_TRUMPS = 6
# In a Colored Wenz or Colored Geier (530 games: 93% had 5 or more).
_COLORED_WENZ_TRUMPS = 5
_WENZ_TRUMPS_AND_SAUS = 4

# Nothing is impossible unless the rules say so.
_UNLIKELY = 0.05

# How likely somebody with these cards would have bid the way they did.
Clue = Callable[[list[int]], float]


def _strength(hand: list[int]) -> float:
    return sum(map(STRENGTHS.__getitem__, hand))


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

    def likelihood(hand: list[int]) -> float:
        trumps = sum(rules.suit[card] == TRUMP_SUIT for card in hand)
        return 1.0 if trumps >= expected_trumps else _UNLIKELY

    return likelihood


def wenz_clue(rules: CardRules) -> Clue:
    """Also right for a Geier, whose trumps are in its ``rules``."""

    def likelihood(hand: list[int]) -> float:
        good_cards = sum(
            rules.suit[card] == TRUMP_SUIT or rules.points[card] == _SAU_POINTS
            for card in hand
        )
        if good_cards >= _WENZ_TRUMPS_AND_SAUS:
            return 1.0
        return 0.3 if good_cards == _WENZ_TRUMPS_AND_SAUS - 1 else _UNLIKELY

    return likelihood
