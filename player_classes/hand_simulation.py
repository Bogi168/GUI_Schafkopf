"""A fast stand-in for the rest of a hand, used by bots to think ahead.

Playing out thousands of imagined hands with the real game objects would
take far too long, so cards are plain numbers here and players are seats
0-3 in playing order. The rules must match the card decision validators and
power calculators (tests/test_hand_simulation.py compares them); the way
the imagined players choose their cards is a short version of the rules of
thumb in card_play_strategy.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

from card_classes.Cards import Cards, Color, Type

if TYPE_CHECKING:
    from card_classes.CardPowerCalculator import CardPowerCalculator
    from card_classes.Cards import Card

_TYPES = list(Type)
TRUMP_SUIT = 0
# HandState.chooser_side in Ramsch, where nobody chose the game.
CHOOSERLESS = -1

# With exactly this many points the team that is not active wins the game or
# deals out Schneider; the active team needs one more.
_WIN_POINTS = 60
_SCHNEIDER_POINTS = 90
_ALL_POINTS = 120
_SCHNEIDER_PRICE = 10
_DURCHMARSCH_POINTS = 91
# The chooser's side draws trumps while it has more cards than this left.
_LATE_HAND_SIZE = 5
_FULL_CARD_POINTS = 10


def card_id(card: Card) -> int:
    return (card.card_color.value - 1) * len(_TYPES) + _TYPES.index(card.card_type)


FULL_DECK: list[Card] = sorted(Cards().full_deck, key=card_id)
_POINTS: list[int] = [card.card_type.points for card in FULL_DECK]


class CardRules:
    """Suits and strengths of all cards in one game mode."""

    def __init__(
        self,
        trumps: list[Card],
        card_power_calculator: CardPowerCalculator,
        call_sau: Card | None = None,
    ) -> None:
        trump_ids = {card_id(card) for card in trumps}
        # The suit a card has to be followed with; trumps are one suit.
        self.suit = [
            TRUMP_SUIT if number in trump_ids else card.card_color.value
            for number, card in enumerate(FULL_DECK)
        ]
        # Trumps of every colour, like the Ober and Unter in a Solo; the other
        # trumps are cards of the trump colour.
        trump_colors = Counter(FULL_DECK[number].card_type for number in trump_ids)
        self.is_high_trump = [
            trump_colors[card.card_type] == len(Color) for card in FULL_DECK
        ]
        self.points = _POINTS
        self.power = [card_power_calculator.get_card_power(c) for c in FULL_DECK]
        self.call_sau = -1 if call_sau is None else card_id(call_sau)
        self.call_suit = -1 if call_sau is None else call_sau.card_color.value
        self.trumps_by_power = sorted(
            trump_ids, key=self.power.__getitem__, reverse=True
        )

    def beats(self, card: int, best: int) -> bool:
        """Whether ``card``, played later, takes the trick from ``best``."""

        suit = self.suit[card]
        if suit == self.suit[best]:
            return self.power[card] > self.power[best]
        return suit == TRUMP_SUIT


@dataclass
class HandState:
    """An imagined hand in the middle of play."""

    hands: list[list[int]]
    # Seats with the same number play together.
    sides: list[int]
    # The side that chose the game (or CHOOSERLESS).
    chooser_side: int
    leader: int
    trick: list[int] = field(default_factory=list)
    points: list[int] = field(default_factory=lambda: [0] * 4)
    tricks_won: list[int] = field(default_factory=lambda: [0] * 4)
    ran_away: bool = False

    def copy(self) -> HandState:
        return HandState(
            hands=[hand[:] for hand in self.hands],
            sides=self.sides,
            chooser_side=self.chooser_side,
            leader=self.leader,
            trick=self.trick[:],
            points=self.points[:],
            tricks_won=self.tricks_won[:],
            ran_away=self.ran_away,
        )


def legal_cards(rules: CardRules, state: HandState, hand: list[int]) -> list[int]:
    """The cards of ``hand`` that may be played to the current trick."""

    if len(hand) == 1:
        return hand
    suit = rules.suit
    sau_bound = rules.call_sau in hand and not state.ran_away
    if not state.trick:
        if sau_bound:
            called = [c for c in hand if suit[c] == rules.call_suit]
            if len(called) < 4:
                return [c for c in hand if c == rules.call_sau or c not in called]
        return hand
    led = suit[state.trick[0]]
    if sau_bound and led == rules.call_suit:
        return [rules.call_sau]
    following = [card for card in hand if suit[card] == led]
    if following:
        return following
    if sau_bound:
        return [card for card in hand if card != rules.call_sau]
    return hand


def _is_highest_left(rules: CardRules, state: HandState, card: int) -> bool:
    """Whether nobody still holds a stronger card of the same suit."""

    suit, power = rules.suit, rules.power
    own_suit, own_power = suit[card], power[card]
    return not any(
        suit[other] == own_suit and power[other] > own_power
        for hand in state.hands
        for other in hand
    )


def _choose_lead(
    rules: CardRules, state: HandState, seat: int, legal: list[int], top_trump: int
) -> int:
    suit, power = rules.suit, rules.power
    trumps = [card for card in legal if suit[card] == TRUMP_SUIT]
    plain = [card for card in legal if suit[card] != TRUMP_SUIT]
    if not plain:
        if state.chooser_side == CHOOSERLESS:
            return min(trumps, key=lambda c: (_POINTS[c], power[c]))
    elif state.chooser_side == CHOOSERLESS:
        lengths = _suit_lengths(rules, plain)
        return min(plain, key=lambda c: (_POINTS[c], lengths[suit[c]], power[c]))

    own_side = state.sides[seat]
    on_chooser_side = own_side == state.chooser_side
    if trumps and on_chooser_side:
        # Draw trumps, but only while an opponent has any.
        opponents_have_trumps = any(
            suit[card] == TRUMP_SUIT
            for hand, side in zip(state.hands, state.sides)
            if side != own_side
            for card in hand
        )
        if opponents_have_trumps:
            if top_trump in trumps:
                return top_trump
            is_early = len(state.hands[seat]) > _LATE_HAND_SIZE
            if is_early or state.sides.count(own_side) == 1:
                return min(
                    trumps, key=lambda c: (_POINTS[c] >= _FULL_CARD_POINTS, power[c])
                )
    if not plain:
        return min(trumps, key=lambda c: (_POINTS[c], power[c]))

    if not on_chooser_side and not state.ran_away:
        # Seek the callsau while it is still out.
        called = [card for card in plain if suit[card] == rules.call_suit]
        if called and any(rules.call_sau in hand for hand in state.hands):
            return min(called, key=_POINTS.__getitem__)
    plain = [card for card in plain if card != rules.call_sau] or plain
    lengths = _suit_lengths(rules, plain)
    standing = [
        card
        for card in plain
        if card != rules.call_sau and _is_highest_left(rules, state, card)
    ]
    if standing:
        return max(standing, key=lambda c: (lengths[suit[c]], _POINTS[c]))
    # The chooser works on a long suit, the others look for a void.
    direction = -1 if on_chooser_side else 1
    return min(
        plain,
        key=lambda c: (
            _POINTS[c] >= _FULL_CARD_POINTS,
            direction * lengths[suit[c]],
            _POINTS[c],
            power[c],
        ),
    )


def _suit_lengths(rules: CardRules, cards: list[int]) -> list[int]:
    lengths = [0] * 5
    for card in cards:
        lengths[rules.suit[card]] += 1
    return lengths


def _choose_follow(
    rules: CardRules, state: HandState, seat: int, legal: list[int], top_trump: int
) -> int:
    power, beats, sides = rules.power, rules.beats, state.sides
    trick = state.trick
    best, best_position = trick[0], 0
    trick_points = 0
    for position, card in enumerate(trick):
        trick_points += _POINTS[card]
        if position and beats(card, best):
            best, best_position = card, position
    winners = [card for card in legal if beats(card, best)]

    if state.chooser_side == CHOOSERLESS:
        losers = [card for card in legal if card not in winners]
        if losers:
            return max(losers, key=lambda c: (_POINTS[c], power[c]))
        return min(winners, key=lambda c: (_POINTS[c], -power[c]))

    own_side = sides[seat]
    no_opponent_follows = all(
        sides[(state.leader + position) % 4] == own_side
        for position in range(len(trick) + 1, 4)
    )
    if sides[(state.leader + best_position) % 4] == own_side:
        is_safe = no_opponent_follows or (
            rules.suit[best] == TRUMP_SUIT
            and (top_trump < 0 or power[best] > power[top_trump])
        )
        if is_safe:
            gifts = [card for card in legal if rules.suit[card] != TRUMP_SUIT] or [
                card for card in legal if not rules.is_high_trump[card]
            ]
            if gifts:
                return max(gifts, key=_POINTS.__getitem__)
    elif winners:
        cheapest = min(winners, key=power.__getitem__)
        if no_opponent_follows:
            full = [card for card in winners if _POINTS[card] >= _FULL_CARD_POINTS]
            if full:
                return max(full, key=_POINTS.__getitem__)
            if trick_points:
                return cheapest
        if rules.suit[cheapest] != TRUMP_SUIT and sides.count(own_side) > 1:
            highest = max(winners, key=power.__getitem__)
            if _is_highest_left(rules, state, highest):
                return highest
        if trick_points >= _FULL_CARD_POINTS or (
            trick_points >= _POINTS[cheapest] and not no_opponent_follows
        ):
            return cheapest
    plain = [card for card in legal if rules.suit[card] != TRUMP_SUIT] or legal
    # Keep the cards that will win a trick later.
    return min(
        plain,
        key=lambda c: (_is_highest_left(rules, state, c), _POINTS[c], power[c]),
    )


def play_out(rules: CardRules, state: HandState, first_card: int | None) -> HandState:
    """Plays ``first_card`` (if any) for whoever is to act and the rest of the
    hand by rules of thumb. Changes and returns ``state``."""

    hands, suit = state.hands, rules.suit
    outstanding = {card for hand in hands for card in hand}
    trumps = [card for card in rules.trumps_by_power if card in outstanding]
    next_card = first_card
    while True:
        seat = (state.leader + len(state.trick)) % 4
        hand = hands[seat]
        if next_card is not None:
            card = next_card
            next_card = None
        elif not hand:
            return state
        else:
            legal = legal_cards(rules, state, hand)
            if len(legal) == 1:
                card = legal[0]
            else:
                top_trump = trumps[0] if trumps else -1
                choose = _choose_follow if state.trick else _choose_lead
                card = choose(rules, state, seat, legal, top_trump)
        hand.remove(card)
        if suit[card] == TRUMP_SUIT:
            trumps.remove(card)
        elif (
            not state.trick
            and suit[card] == rules.call_suit
            and rules.call_sau in hand
        ):
            state.ran_away = True
        state.trick.append(card)
        if len(state.trick) == 4:
            finish_trick(rules, state)


def finish_trick(rules: CardRules, state: HandState) -> None:
    """Hands the full trick to its winner, who leads the next one."""

    best_position = 0
    for position in range(1, 4):
        if rules.beats(state.trick[position], state.trick[best_position]):
            best_position = position
    winner = (state.leader + best_position) % 4
    state.points[winner] += sum(_POINTS[card] for card in state.trick)
    state.tricks_won[winner] += 1
    state.leader = winner
    state.trick = []


def team_result(
    own_points: int,
    is_active: bool,
    game_price: int,
    schneider_price: int = _SCHNEIDER_PRICE,
) -> int:
    """Cents won or lost, leaving out runners and doubles: they are the same
    whichever card is played."""

    won = own_points >= _WIN_POINTS + is_active
    winner_points = own_points if won else _ALL_POINTS - own_points
    winner_is_active = is_active == won
    value = game_price
    if winner_points >= _SCHNEIDER_POINTS + winner_is_active:
        value += schneider_price
    if winner_points == _ALL_POINTS:
        value += schneider_price
    return value if won else -value


def ramsch_result(
    state: HandState,
    seat: int,
    game_price: int,
    most_prices: float | None = None,
) -> float:
    """Cents won or lost in a Ramsch, leaving out doubles. `most_prices` is the
    agreed limit as a multiple of the price."""

    factor: float = 2 ** state.tricks_won.count(0)
    if most_prices is not None:
        factor = min(factor, most_prices)
    value = game_price * factor
    most = max(state.points)
    losers = [other for other in range(4) if state.points[other] == most]
    if most >= _DURCHMARSCH_POINTS:
        return 3 * value if seat in losers else -value
    if len(losers) == 1:
        return -3 * value if seat in losers else value
    # Several losers share the bill; how exactly depends on who shot.
    return -value if seat in losers else value
