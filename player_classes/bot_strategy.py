"""Rules of thumb for the bots' smaller decisions before the first card.

Which game to play is decided by expected value, see game_choice.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from card_classes.Cards import Color, Type

if TYPE_CHECKING:
    from card_classes.Cards import Card


# Approximate strength contributions of card types for a "normal" game
# (Ober/Unter + Herz trump). An average 8-card hand scores ~7-8 points.
_OBER_STRENGTH = 3.0
_UNTER_STRENGTH = 2.0
_TRUMP_HERZ_STRENGTH = 1.0
_SAU_STRENGTH = 1.5

# Doubling the game value happens after seeing only the first half of the
# hand (4 of 8 cards) and amplifies this player's final outcome, win or lose.
# So it pays with every first half that earns money on average: measured over
# 48,000 of them, that begins at a strength of about 4.5, with a Sau counting
# more than usual. Whoever doubled before is strong as well, which takes a
# better hand to double again. Among the rules tried, this one earned 0.5
# cents more per decision than asking for a hand_strength of 5.
_DOUBLING_THRESHOLD = 4.5
_DOUBLING_SAU_STRENGTH = 2.0
_THRESHOLD_PER_EARLIER_DOUBLE = 0.5

# Wenz/Geier and their Touts: only the 4 Unter (or Ober) are trumps.
WENZ_TRUMP_COUNT = 4
# Colored Wenz/Geier and their Touts: 4 Unter (or Ober) and the 7 other cards
# of the trump color.
COLORED_WENZ_TRUMP_COUNT = 11

# Ramsch risk weights: how much each card contributes to the danger of
# ending up with the most points. Ober/Unter and Herz cards are trumps in
# Ramsch and tend to win tricks, with Ober the most dangerous. A "blanc" Sau
# or Ten - the only card of its color in hand - must be played whenever that
# color is led and, being the strongest non-trump card of its suit, often
# wins an unwanted trick.
_RAMSCH_OBER_RISK = 2.5
_RAMSCH_UNTER_RISK = 2.0
_RAMSCH_HERZ_TRUMP_RISK = 1.0
_RAMSCH_BLANC_SAU_RISK = 2.0
_RAMSCH_BLANC_TEN_RISK = 1.0

# Simulated Ramsch outcomes (forcing every Ramsch offer to be accepted,
# bucketed by the player's own ramsch_risk) stay clearly profitable up to
# about risk 6.7 (+44 cents at risk 5-6, +14 at 6-7) and only fall off a
# cliff beyond it (-42 at 7-8). Since declining merely redeals for a fresh,
# break-even hand, accepting pays whenever the risk is below that crossover.
# The same "is my hand safe enough" judgement drives Ramsch shooting.
_RAMSCH_RISK_THRESHOLD = 6.5

_NON_TRUMP_COLORS = (Color.EICHEL, Color.GRUEN, Color.SCHELLEN)


def hand_strength(player_cards: list[Card]) -> float:
    """A rough measure of how strong a hand is for a 'normal' trump suit
    (Ober + Unter + Herz), used to decide whether a bot doubles."""

    score = 0.0
    for card in player_cards:
        if card.card_type == Type.OBER:
            score += _OBER_STRENGTH
        elif card.card_type == Type.UNTER:
            score += _UNTER_STRENGTH
        elif card.card_color == Color.HERZ:
            score += _TRUMP_HERZ_STRENGTH
        elif card.card_type == Type.SAU:
            score += _SAU_STRENGTH
    return score


def doubling_strength(player_cards: list[Card]) -> float:
    """hand_strength, but with the worth of a Sau for doubling."""

    saus = sum(
        card.card_type == Type.SAU and card.card_color != Color.HERZ
        for card in player_cards
    )
    return hand_strength(player_cards) + saus * (
        _DOUBLING_SAU_STRENGTH - _SAU_STRENGTH
    )


def is_worth_doubling(strength: float, earlier_doubles: int) -> bool:
    """Whether a first half of this doubling_strength should be doubled after
    ``earlier_doubles`` players did so."""

    return strength >= (
        _DOUBLING_THRESHOLD + _THRESHOLD_PER_EARLIER_DOUBLE * earlier_doubles
    )


def wants_to_double_game_value(
    player_cards: list[Card], earlier_doubles: int = 0
) -> bool:
    """Decides whether a bot doubles the game value after seeing the first
    half of its hand (see _DOUBLING_THRESHOLD)."""

    return is_worth_doubling(doubling_strength(player_cards), earlier_doubles)


def _non_trump_color_count(player_cards: list[Card], color: Color) -> int:
    return sum(
        1
        for card in player_cards
        if card.card_color == color and card.card_type not in (Type.OBER, Type.UNTER)
    )


def best_sau_color(player_cards: list[Card], options: dict[str, Color]) -> Color:
    """Picks the shortest suit to call, so the bot is unlikely to have to
    lead it before the callsau owner reveals themselves."""

    return min(
        options.values(), key=lambda color: _non_trump_color_count(player_cards, color)
    )


def best_hochzeit_swap_card(
    player_cards: list[Card], legal_cards: list[Card]
) -> Card:
    """Picks the card to hand over in the Hochzeit swap.

    The swap stays within the team, so no card points change sides - what
    matters is which card leaves this bot's hand. Shedding the weakest card
    of the shortest non-trump suit works towards a void that can later be
    trumped, while a Sau is kept whenever possible since it is the
    strongest card of its suit and a likely trick winner. For the game
    chooser, whose only legal card is their single trump, the choice is
    forced anyway.
    """

    def shed_priority(card: Card) -> tuple[bool, int, int]:
        suit_length = _non_trump_color_count(player_cards, card.card_color)
        return (card.card_type == Type.SAU, suit_length, card.card_type)

    return min(legal_cards, key=shed_priority)


def ramsch_risk(player_cards: list[Card]) -> float:
    """Estimates how likely a hand is to end up with the most points in a
    Ramsch.

    Trumps (Ober, Unter and Herz) raise the risk since they tend to win
    tricks, with Ober the most dangerous. A "blanc" Sau or Ten - the only
    card of its color in hand - also raises the risk, since it must be
    played whenever that color is led and, being the strongest non-trump
    card of its suit, often wins an unwanted trick.
    """

    risk = 0.0
    for card in player_cards:
        if card.card_type == Type.OBER:
            risk += _RAMSCH_OBER_RISK
        elif card.card_type == Type.UNTER:
            risk += _RAMSCH_UNTER_RISK
        elif card.card_color == Color.HERZ:
            risk += _RAMSCH_HERZ_TRUMP_RISK

    for color in _NON_TRUMP_COLORS:
        cards_of_color = [card for card in player_cards if card.card_color == color]
        if len(cards_of_color) == 1:
            blanc_type = cards_of_color[0].card_type
            if blanc_type == Type.SAU:
                risk += _RAMSCH_BLANC_SAU_RISK
            elif blanc_type == Type.TEN:
                risk += _RAMSCH_BLANC_TEN_RISK

    return risk


def wants_to_play_ramsch(player_cards: list[Card]) -> bool:
    """Decides whether a bot wants to play a Ramsch when nobody else chose
    a game.

    The bot agrees to play when its hand looks unlikely to accumulate the
    most points (see ramsch_risk); a riskier hand makes it prefer to redraw
    instead. Many trumps or blanc Saus/Tens make a Ramsch less attractive,
    but neither rules it out on its own - only a hand combining several of
    these risk factors crosses the threshold.
    """

    return ramsch_risk(player_cards) <= _RAMSCH_RISK_THRESHOLD


def trump_strength(player_cards: list[Card], trumps: list[Card]) -> float:
    """Generalizes hand_strength to any trump suit.

    ``trumps`` is the power-sorted list of all trumps in the current game
    mode (see Game.__init__): positions 0-3 are the 4 Ober, 4-7 the 4
    Unter, and the rest the trump-color cards. In a Colored Wenz or Colored
    Geier the trump color follows right after the 4 highest trumps.
    Weighting each held trump by its position mirrors hand_strength's
    Ober/Unter/Herz-trump weights for any trump color. A blanc Sau of a non-trump color still counts as
    _SAU_STRENGTH, just like in hand_strength.
    """

    high_trumps = 4 if len(trumps) == COLORED_WENZ_TRUMP_COUNT else 8
    score = 0.0
    for card in player_cards:
        if card in trumps:
            index = trumps.index(card)
            if index < 4:
                score += _OBER_STRENGTH
            elif index < high_trumps:
                score += _UNTER_STRENGTH
            else:
                score += _TRUMP_HERZ_STRENGTH
        elif card.card_type == Type.SAU:
            score += _SAU_STRENGTH
    return score


def can_guarantee_a_trick(player_cards: list[Card], trumps: list[Card]) -> bool:
    """In a Tout, decides whether the player can force a trick win no
    matter how the game chooser plays.

    The game chooser can play one trump per round. Every trump ranked
    above the player's strongest held trump can be used this way to "use
    up" a round without the player ever getting to play their strongest
    trump - so the player needs more held trumps than there are trumps
    ranked above their strongest one to guarantee winning a trick once
    those higher trumps are exhausted.
    """

    held_ranks = [rank for rank, trump in enumerate(trumps) if trump in player_cards]
    if not held_ranks:
        return False
    return len(held_ranks) > min(held_ranks)


def has_trump_majority(player_cards: list[Card], trumps: list[Card]) -> bool:
    """Whether nobody else, the chooser included, can hold as many trumps."""

    return sum(card in trumps for card in player_cards) > len(trumps) / 2
