"""Thinking ahead before playing a card.

A bot imagines how the hidden cards might be spread, plays every sensible
card in each of these imagined hands to the end (see hand_simulation) and
compares the results. The rules of thumb in card_play_strategy keep the last
word unless another card is clearly better on average. When leading, some of
them always hold (see _is_against_practice).

The imagined hands only build on what everybody at the table has seen, plus
the bot's own cards: who could not follow a suit, who has shot, who behaves
like the callsau owner (see partner_suspicion) and what the bidding gave away
(see bidding_clues).
"""

from __future__ import annotations

import math
import random
from typing import TYPE_CHECKING

from player_classes.bidding_clues import (
    Clue,
    doubling_clue,
    hochzeit_partner_clue,
    passed_before_sauspiel,
    sauspiel_clue,
    shooter_clue,
    solo_clue,
    wenz_clue,
)
from player_classes.hand_simulation import (
    CHOOSERLESS,
    FULL_DECK,
    TRUMP_SUIT,
    CardRules,
    HandState,
    card_id,
    finish_trick,
    play_out,
    ramsch_result,
    team_result,
)
from player_classes.partner_suspicion import callsau_owner_chances

if TYPE_CHECKING:
    from card_classes.Cards import Card
    from player_classes.card_play_strategy import CardPlayContext
    from player_classes.Player import Player

# How many imagined hands a decision is based on. Measured per Sauspiel and
# seat (benchmarks/bot_duel.py): 20 gained 11 cents, 40 gained 13 and 100
# gained 15. More also makes the bots less human: they'd hardly ever misjudge
# a hand. 40 take about 3 ms per card, 26 ms at most.
_IMAGINED_HANDS = 40
# Give up on imagining when the constraints leave next to nothing.
_MIN_IMAGINED_HANDS = 8
# This many times more hands are imagined first, and those that go best with
# the bidding are kept (see bidding_clues).
_HANDS_TO_PICK_FROM = 3

# Another card overrules the rules of thumb if it is better by this many
# cents, and by this many standard errors of the comparison. Asking for 1.5
# standard errors cost about 2 cents per Sauspiel.
_MIN_ADVANTAGE = 1.0
_MIN_STANDARD_ERRORS = 1.0
# With a partner, the chooser's side draws trumps unless there is a very good
# reason not to:
# below 2 standard errors, leading another suit gained nothing (370 leads
# replayed with the real hands), above it 5 cents and more.
_MIN_STANDARD_ERRORS_AGAINST_DRAWING = 2.0

# Letting a full card go instead of trumping it takes as good a reason.
_MIN_STANDARD_ERRORS_AGAINST_RUFFING = 2.0
# How likely an opponent of the chooser is to lead something else although
# they could seek the callsau: whoever doesn't seek it is probably void.
_LEADS_WITHOUT_SEEKING = 0.1

# What makes an opponent of the chooser strong enough to draw trumps: this
# many times the trumps the others hold on average, and this many that at most
# one card can beat.
_DOMINATING_TRUMP_SHARE = 1.5
_DOMINATING_HIGH_TRUMPS = 2

_EARLY_GAME_TRICKS = 6
_FULL_CARD_POINTS = 10

# Between equal results, prefer having more points: cents per card point.
_POINT_VALUE = 0.05

_SAUSPIEL_PRICE = 20
_ALONE_PRICE = 30
# A Geier has as many.
_WENZ_TRUMPS = 4


def dominates_trumps(own: list[float], others: list[float]) -> bool:
    """Whether somebody with trumps of the powers ``own`` is clearly stronger
    than the other three, who share the trumps ``others``."""

    high = [power for power in own if sum(other > power for other in others) <= 1]
    return (
        len(own) >= _DOMINATING_TRUMP_SHARE * len(others) / 3
        and len(high) >= _DOMINATING_HIGH_TRUMPS
    )


class PublicView:
    """What ``player`` knows, in terms of seats and card numbers.

    Seats count from the leader of the current trick in playing order.
    """

    def __init__(self, player: Player, context: CardPlayContext) -> None:
        self.rules = CardRules(
            context.trumps, context.card_power_calculator, context.call_sau
        )
        self.player = player
        self._order = context.table_order
        self.seat = self._order.index(player)
        self.hand = [card_id(card) for card in player.player_cards]
        self.trick = [card_id(card) for _, card in context.current_trick]
        # Whoever is asked about shooting back may have played to this trick.
        size_before_trick = len(self.hand) + (self.seat < len(self.trick))
        self.hand_sizes = [
            size_before_trick - (seat < len(self.trick)) for seat in range(4)
        ]

        # Suits each seat is known to be out of, and the cards it has played.
        self.void_suits: list[set[int]] = [set() for _ in range(4)]
        self.played: list[list[int]] = [[] for _ in range(4)]
        self.points = [0] * 4
        self.tricks_won = [0] * 4
        self.ran_away = False
        # Who led another suit while the callsau was out, and how many cards
        # they had played before.
        self._unsought_leads: list[tuple[int, int]] = []
        self._callsau_owner = self.seat if self.rules.call_sau in self.hand else None
        for trumpless in context.known_trumpless:
            self.void_suits[self._order.index(trumpless)].add(TRUMP_SUIT)
        for trick in [*context.trick_history, context.current_trick]:
            if trick:
                self._watch_trick(trick)

        seen = {card for cards in self.played for card in cards}.union(self.hand)
        self.unseen = [card for card in range(len(FULL_DECK)) if card not in seen]

        # Seats that may own the callsau and how likely; empty once the
        # teams are known.
        self.owner_chances: dict[int, float] = {}
        self._chooser: int | None = None
        self._sides: list[int] = []
        self._chooser_side = CHOOSERLESS
        self._work_out_sides(player, context)
        self._clues = self._gather_clues(context)

    def _watch_trick(self, trick: list[tuple[Player, Card]]) -> None:
        rules = self.rules
        seats = [self._order.index(trick_player) for trick_player, _ in trick]
        cards = [card_id(card) for _, card in trick]
        led = rules.suit[cards[0]]
        callsau_was_out = not any(rules.call_sau in played for played in self.played)
        if (
            rules.call_sau >= 0
            and callsau_was_out
            and not self.ran_away
            and led != rules.call_suit
            and seats[0] != self.seat
        ):
            self._unsought_leads.append((seats[0], len(self.played[seats[0]])))
        for seat, card in zip(seats, cards):
            self.played[seat].append(card)
            if rules.suit[card] != led:
                self.void_suits[seat].add(led)
            if card == rules.call_sau:
                self._callsau_owner = seat
        if len(trick) < 4:
            return

        if (
            led == rules.call_suit
            and callsau_was_out
            and rules.call_sau not in cards
        ):
            # Davonlaufen, see team_knowledge.
            self.ran_away = True
            self._callsau_owner = seats[0]
        finished = HandState(
            hands=[], sides=[], chooser_side=CHOOSERLESS, leader=seats[0], trick=cards
        )
        finish_trick(rules, finished)
        winner = finished.leader
        self.points[winner] += finished.points[winner]
        self.tricks_won[winner] += 1

    def _work_out_sides(self, player: Player, context: CardPlayContext) -> None:
        knowledge = context.team_knowledge
        if context.is_ramsch:
            self._sides = [0, 1, 2, 3]
            return

        if knowledge.unknown:
            chooser = knowledge.opponents[0] if knowledge.opponents else player
            self._chooser = self._order.index(chooser)
            chances = callsau_owner_chances(chooser, knowledge.unknown, context)
            self.owner_chances = {
                self._order.index(candidate): chance
                for candidate, chance in chances.items()
            }
            return

        own_team = [player, *knowledge.teammates]
        self._sides = [int(member in own_team) for member in self._order]
        if self._callsau_owner is not None:
            chooser_seat = self._callsau_owner
        elif context.known_trumpless:
            chooser_seat = self._order.index(context.known_trumpless[0])
        else:
            chooser_seat = next(
                seat
                for seat, side in enumerate(self._sides)
                if self._sides.count(side) == 1
            )
            self._chooser = chooser_seat
        self._chooser_side = self._sides[chooser_seat]

    def imagine_hand(self) -> HandState | None:
        """One way the hidden cards may be spread, or None if the attempt ran
        into a dead end."""

        rules = self.rules
        owner = self._callsau_owner
        if self.owner_chances:
            owner = random.choices(
                list(self.owner_chances), list(self.owner_chances.values())
            )[0]

        hands: list[list[int]] = [[] for _ in range(4)]
        hands[self.seat] = self.hand[:]
        room = [
            size - len(hand) for size, hand in zip(self.hand_sizes, hands)
        ]
        hidden = self.unseen[:]
        if rules.call_sau in hidden:
            assert owner is not None
            if not room[owner] or rules.call_suit in self.void_suits[owner]:
                return None
            hidden.remove(rules.call_sau)
            hands[owner].append(rules.call_sau)
            room[owner] -= 1

        # Cards that fit fewer players go first, or they'd find no room.
        possible_seats = [
            [
                seat
                for seat in range(4)
                if seat != self.seat and suit not in self.void_suits[seat]
            ]
            for suit in range(5)
        ]
        random.shuffle(hidden)
        hidden.sort(key=lambda card: len(possible_seats[rules.suit[card]]))
        for card in hidden:
            seats = [seat for seat in possible_seats[rules.suit[card]] if room[seat]]
            if not seats:
                return None
            seat = random.choices(seats, [room[seat] for seat in seats])[0]
            hands[seat].append(card)
            room[seat] -= 1

        sides, chooser_side = self._sides, self._chooser_side
        if self.owner_chances:
            sides = [int(seat in (self._chooser, owner)) for seat in range(4)]
            chooser_side = 1
        # Whoever holds the callsau but led another card of its colour to the
        # current trick has run away in this imagined hand.
        runs_away = (
            bool(self.trick)
            and rules.suit[self.trick[0]] == rules.call_suit
            and rules.call_sau in hands[0]
        )
        return HandState(
            hands=hands,
            sides=sides,
            chooser_side=chooser_side,
            leader=0,
            trick=self.trick,
            points=self.points,
            tricks_won=self.tricks_won,
            ran_away=self.ran_away or runs_away,
        )

    def _gather_clues(self, context: CardPlayContext) -> list[tuple[int, Clue]]:
        """What each seat's bidding says about the hand it was dealt."""

        clues: list[tuple[int, Clue]] = []
        if context.doublers is not None:
            # The swap changes the hands of a Hochzeit, but only by a card.
            clues += [
                (seat, doubling_clue(other in context.doublers))
                for seat, other in enumerate(self._order)
            ]
        chooser = context.game_chooser
        if chooser is not None and not context.known_trumpless:
            seat = self._order.index(chooser)
            if context.call_sau is not None:
                clues.append((seat, sauspiel_clue(self.rules)))
                clues += [
                    (other_seat, passed_before_sauspiel)
                    for other_seat, other in enumerate(self._order)
                    if other.table_position < chooser.table_position
                ]
            elif len(context.trumps) == _WENZ_TRUMPS:
                clues.append((seat, wenz_clue(self.rules)))
            else:
                clues.append((seat, solo_clue(self.rules)))
        if context.known_trumpless:
            partner = next(
                seat
                for seat, side in enumerate(self._sides)
                if side == self._chooser_side
                and self._order[seat] not in context.known_trumpless
            )
            clues.append((partner, hochzeit_partner_clue))
        # In a Tout or a Wenz, a trick or two are reason enough to shoot.
        if not context.is_tout and len(context.trumps) > _WENZ_TRUMPS:
            clues += [
                (self._order.index(shooter), shooter_clue(self.rules))
                for shooter in context.shooters
            ]
        return [(seat, clue) for seat, clue in clues if seat != self.seat]

    def likelihood(self, state: HandState) -> float:
        """How well an imagined hand goes with the bidding."""

        likelihood = 1.0
        for seat, clue in self._clues:
            likelihood *= clue(state.hands[seat] + self.played[seat])
        suit, called = self.rules.suit, self.rules.call_suit
        for seat, cards_before in self._unsought_leads:
            if state.sides[seat] == state.chooser_side:
                continue
            held = state.hands[seat] + self.played[seat][cards_before:]
            if any(suit[card] == called for card in held):
                likelihood *= _LEADS_WITHOUT_SEEKING
        return likelihood


def imagine_hands(
    view: PublicView, amount: int, to_pick_from: int = _HANDS_TO_PICK_FROM
) -> list[HandState]:
    """Up to ``amount`` ways the hidden cards may be spread, preferring those
    that go with the bidding."""

    wanted = amount * to_pick_from
    hands: list[tuple[float, HandState]] = []
    for _ in range(2 * wanted):
        hand = view.imagine_hand()
        if hand is None:
            continue
        likelihood = view.likelihood(hand)
        if likelihood:
            # The highest of these make a weighted sample.
            hands.append((random.random() ** (1 / likelihood), hand))
        if len(hands) == wanted:
            break
    hands.sort(key=lambda weighted: weighted[0], reverse=True)
    return [hand for _, hand in hands[:amount]]


def _distinct_cards(view: PublicView, cards: list[int]) -> list[int]:
    """``cards`` without those that are as good as an earlier one: same suit,
    same points and no card of anybody else between them."""

    rules = view.rules
    foreign = view.unseen + view.trick

    def are_equal(first: int, second: int) -> bool:
        if (
            rules.suit[first] != rules.suit[second]
            or rules.points[first] != rules.points[second]
        ):
            return False
        low, high = sorted((rules.power[first], rules.power[second]))
        return not any(
            rules.suit[card] == rules.suit[first] and low < rules.power[card] < high
            for card in foreign
        )

    distinct: list[int] = []
    for card in cards:
        if not any(are_equal(card, other) for other in distinct):
            distinct.append(card)
    return distinct


def _result(
    view: PublicView, final: HandState, context: CardPlayContext
) -> float:
    if context.is_ramsch:
        return (
            ramsch_result(
                final, view.seat, _ALONE_PRICE, context.ramsch_limit_in_prices
            )
            - _POINT_VALUE * final.points[view.seat]
        )
    own_side = final.sides[view.seat]
    own_points = sum(
        points
        for points, side in zip(final.points, final.sides)
        if side == own_side
    )
    price = _ALONE_PRICE if context.call_sau is None else _SAUSPIEL_PRICE
    return (
        team_result(own_points, context.is_active_team, price)
        + _POINT_VALUE * own_points
    )


def _is_fat_ruff(view: PublicView, card: int) -> bool:
    """Whether ``card`` trumps a plain trick with a full card in it, beating
    what has been played so far."""

    rules, trick = view.rules, view.trick
    return (
        bool(trick)
        and rules.suit[trick[0]] != TRUMP_SUIT
        and rules.suit[card] == TRUMP_SUIT
        and sum(rules.points[played] for played in trick) >= _FULL_CARD_POINTS
        and all(rules.beats(card, played) for played in trick)
    )


def _is_against_practice(
    view: PublicView, card: int, rule_card: int, context: CardPlayContext
) -> bool:
    """Whether playing ``card`` instead of ``rule_card`` breaks a rule that no
    imagined hand overrules.

    Imagined players know each other's cards and teams, which makes these
    leads look better than they are: they promised 5 to 9 cents, but replayed
    with the real hands they gained nothing or lost.
    """

    if context.is_ramsch:
        return False
    if context.current_trick:
        return (
            len(context.current_trick) == 3
            and _is_fat_ruff(view, rule_card)
            and not _is_fat_ruff(view, card)
        )
    rules = view.rules
    is_trump = rules.suit[card] == TRUMP_SUIT
    if context.plays_for_chooser:
        if (
            context.is_callsau_wanted
            and rules.suit[card] == rules.call_suit != rules.suit[rule_card]
        ):
            # Seeking the own callsau only helps opponents who are void.
            return True
        if (
            context.game_chooser is view.player
            and not context.is_solo_mode
            and context.tricks_remaining >= _EARLY_GAME_TRICKS
            and rules.suit[rule_card] == TRUMP_SUIT
            and not is_trump
        ):
            # The chooser starts with trumps, not with a Sau of another suit
            # (replayed 170 times: no gain).
            return True
        # No Herz Sau or Zehn into the blue while the others can beat it.
        return (
            is_trump
            and rules.points[card] >= _FULL_CARD_POINTS
            and context.tricks_remaining >= _EARLY_GAME_TRICKS
            and any(
                rules.suit[other] == TRUMP_SUIT
                and rules.power[other] > rules.power[card]
                for other in view.unseen
            )
        )
    if is_trump and rules.suit[rule_card] != TRUMP_SUIT:
        # Drawing trumps is the chooser's business, unless one is clearly
        # stronger than everybody else.
        own, others = (
            [rules.power[c] for c in cards if rules.suit[c] == TRUMP_SUIT]
            for cards in (view.hand, view.unseen)
        )
        if not dominates_trumps(own, others):
            return True
    # Seek the callsau as long as it is out.
    return (
        context.is_callsau_wanted
        and rules.suit[rule_card] == rules.call_suit != rules.suit[card]
    )


def _standard_errors_needed(
    view: PublicView, card: int, rule_card: int, context: CardPlayContext
) -> float:
    if context.is_ramsch:
        return _MIN_STANDARD_ERRORS
    if _is_fat_ruff(view, rule_card) and not _is_fat_ruff(view, card):
        return _MIN_STANDARD_ERRORS_AGAINST_RUFFING
    suit = view.rules.suit
    if (
        not context.current_trick
        and context.plays_for_chooser
        and not context.is_solo_mode
        and suit[rule_card] == TRUMP_SUIT != suit[card]
    ):
        return _MIN_STANDARD_ERRORS_AGAINST_DRAWING
    return _MIN_STANDARD_ERRORS


def _clear_advantage(gains: list[float], standard_errors: float) -> float:
    """The mean of ``gains``, or 0 if it is too small or may be chance."""

    mean = sum(gains) / len(gains)
    variance = sum((gain - mean) ** 2 for gain in gains) / len(gains)
    standard_error = math.sqrt(variance / len(gains))
    return mean if mean > max(_MIN_ADVANTAGE, standard_errors * standard_error) else 0.0


def think_ahead(
    player: Player,
    legal_cards: list[Card],
    rule_card: Card,
    context: CardPlayContext,
) -> Card:
    """``rule_card``, unless imagining the rest of the hand speaks clearly
    for another one of ``legal_cards``."""

    # In a Tout only tricks count, which the simulation doesn't play for.
    if context.is_tout or not context.table_order:
        return rule_card

    view = PublicView(player, context)
    rule_id = card_id(rule_card)
    cards_by_id = {card_id(card): card for card in legal_cards}
    _, *distinct = _distinct_cards(view, [rule_id, *cards_by_id])
    alternatives = [
        card
        for card in distinct
        if not _is_against_practice(view, card, rule_id, context)
    ]
    if not alternatives:
        return rule_card

    imagined_hands = imagine_hands(view, _IMAGINED_HANDS)
    if len(imagined_hands) < _MIN_IMAGINED_HANDS:
        return rule_card

    def results(card: int) -> list[float]:
        return [
            _result(view, play_out(view.rules, hand.copy(), card), context)
            for hand in imagined_hands
        ]

    rule_results = results(rule_id)
    advantages = {
        card: _clear_advantage(
            [other - rule for other, rule in zip(results(card), rule_results)],
            _standard_errors_needed(view, card, rule_id, context),
        )
        for card in alternatives
    }
    best = max(advantages, key=advantages.__getitem__)
    return cards_by_id[best] if advantages[best] else rule_card
