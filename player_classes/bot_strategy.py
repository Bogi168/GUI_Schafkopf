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
# hand (4 of 8 cards) and amplifies this player's final outcome, win or
# lose. The threshold was tuned by a best-response sweep: one bot's
# threshold varied against three reference bots, measuring the varied bot's
# own EV in real play. A naive force-double-vs-not A/B overstates low
# thresholds because it doubles opponents at random, breaking the real
# correlation that opponents double exactly when they are strong (and you
# are about to lose) - doubling is a shared multiplier, so that correlation
# matters. The best response settles here.
DOUBLE_GAME_VALUE_THRESHOLD = 5.0

# Wenz/Geier and their Touts: only the 4 Unter (or Ober) are trumps.
_WENZ_TRUMP_COUNT = 4
# Colored Wenz/Geier and their Touts: 4 Unter (or Ober) and the 7 other cards
# of the trump color.
COLORED_WENZ_TRUMP_COUNT = 11

# Sauspiel/Hochzeit/Solo (non-Tout) shooting. Shooting doubles the stake and
# flips the active team, so like doubling it must be tuned by a best-response
# sweep, not a 50/50 A/B (which overstates aggression by shooting opponents
# at random instead of when they are strong). The sweep - one bot's shoot
# threshold varied against three reference bots, measuring its own EV - rises
# steeply to a flat plateau from ~11 upward (+2.2 cents at 11, vs +1.3 at 10
# and -1.3 at 9): shooting only pays on a genuinely dominant trump holding,
# e.g. 2 Obers plus 5 trump-color cards, or 3 Obers plus 2 more trumps.
# Colored Wenz and Geier share it: a lone shot at 5 to 7 loses about 18 to 34
# cents there, and from 8 on no gain was certain (1,200 games).
_SHOOT_THRESHOLD_NORMAL = 11.0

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


def wants_to_double_game_value(player_cards: list[Card]) -> bool:
    """Decides whether a bot doubles the game value after seeing the first
    half of its hand.

    Doubling raises the stakes for every player for the rest of the hand,
    so it is only worth the risk when the cards seen so far already look
    excellent on their own - strong enough to match a full hand the bot
    would normally be happy to play (see DOUBLE_GAME_VALUE_THRESHOLD).
    """

    return hand_strength(player_cards) >= DOUBLE_GAME_VALUE_THRESHOLD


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


def _can_guarantee_a_trick(player_cards: list[Card], trumps: list[Card]) -> bool:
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


def wants_to_shoot(
    player_cards: list[Card],
    trumps: list[Card],
    is_tout: bool = False,
    is_ramsch: bool = False,
) -> bool:
    """Decides whether a bot shoots (or shoots back), doubling the game
    value and turning its own team into the active team for the rest of
    the hand.

    Shooting is a high-risk bet: it doubles the stakes for everyone, win
    or lose. The bar for it depends on the game mode:

    - Ramsch has no active team to challenge - shooting only signals that
      this hand is safe enough that the bot would have volunteered for a
      Ramsch itself (see wants_to_play_ramsch).
    - In a Tout, the game chooser must win every trick, so a bot that can
      force at least one trick win on its own (see _can_guarantee_a_trick)
      guarantees the chooser loses and should always shoot.
    - In Wenz and Geier, a strict majority of the 4 trumps (3 or more) means no other
      player - including the chooser - can hold more, which is
      "incredibly good" on its own.
    - In Sauspiel/Hochzeit/Solo, a strict trump majority is far too rare to
      be useful; instead a hand around "6 trumps including some of the
      higher Obers" (see _SHOOT_THRESHOLD_NORMAL) is a clear enough edge.
    """

    if is_ramsch:
        return wants_to_play_ramsch(player_cards)

    if not trumps:
        return False

    if is_tout:
        return _can_guarantee_a_trick(player_cards, trumps)

    # Only Wenz, Geier and their Touts build a trumps list this short (see Game.__init__);
    # every other mode has at least 11 trumps.
    if len(trumps) <= _WENZ_TRUMP_COUNT:
        trump_count = sum(1 for card in player_cards if card in trumps)
        return trump_count > len(trumps) / 2

    return trump_strength(player_cards, trumps) >= _SHOOT_THRESHOLD_NORMAL
