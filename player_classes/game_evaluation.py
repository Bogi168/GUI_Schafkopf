"""What a hand is worth in each game mode, in expected cents.

Before the first card a bot imagines how the other 24 cards may be spread and
plays every game it could choose to the end in each of these deals (see
hand_simulation). The average result is the expected value of choosing it.
Only the bot's own cards and its place at the table go in.
"""

from __future__ import annotations

import random
from collections.abc import Callable
from dataclasses import dataclass
from functools import cache

from card_classes.Cards import Card, Color, Type
from card_classes.CardPowerCalculator import (
    CardPowerCalculator,
    GeierCardPowerCalculator,
    HochzeitCardPowerCalculator,
    RamschCardPowerCalculator,
    SauspielCardPowerCalculator,
    SoloCardPowerCalculator,
    WenzCardPowerCalculator,
)
from player_classes.bot_strategy import doubling_strength, is_worth_doubling
from player_classes.hand_simulation import (
    CHOOSERLESS,
    FULL_DECK,
    TRUMP_SUIT,
    CardRules,
    HandState,
    card_id,
    play_out,
    ramsch_result,
    team_result,
)

# Deals imagined per evaluation. The estimate is off by about 4 cents in a
# Sauspiel and 12 in a Solo, so close decisions stay a matter of judgement.
_IMAGINED_DEALS = 60
# A Ramsch now and then costs many times its price, which takes more deals to
# average out.
_RAMSCH_DEALS_FACTOR = 4

# How often to look for a first half that fits the doubling decision.
_MAX_REDEALS = 40

# doubling_strength of single cards.
DOUBLING_STRENGTHS = [doubling_strength([card]) for card in FULL_DECK]

_OBER_AND_UNTER = (Type.OBER, Type.UNTER)
# Those that have to be told the trump colour (GeierCardPowerCalculator is a
# WenzCardPowerCalculator, too).
_FREE_COLOR_CALCULATORS = (SoloCardPowerCalculator, WenzCardPowerCalculator)
_ALONE_OPPONENTS = 3
MIN_RUNNERS = 3
MIN_WENZ_RUNNERS = 2
_ALL_TRICKS = 8
# A Solo, Colored Wenz or Colored Geier is only worth a thought in the colours
# that give the most trumps.
_TRUMP_COLORS_TO_TRY = 2


@dataclass(frozen=True)
class Stakes:
    """The agreed prices in cents."""

    base_price: int = 10
    call_price: int = 20
    alone_price: int = 30
    # The most a Ramsch can cost, doubles included (None: unlimited).
    ramsch_limit: int | None = None

    def ramsch_limit_in_prices(self, doubles: int) -> float | None:
        """The Ramsch limit as a multiple of its price. Each double uses up half
        of it, as results are compared before doubling."""

        if self.ramsch_limit is None:
            return None
        return self.ramsch_limit / (self.alone_price * 2**doubles)

    @property
    def scale(self) -> float:
        """How much is at stake compared to the default prices."""

        prices = self.base_price + self.call_price + self.alone_price
        return prices / (Stakes.base_price + Stakes.call_price + Stakes.alone_price)


@dataclass(frozen=True)
class GameEstimate:
    """The expected result of choosing a game, before any doubling."""

    value: float
    color: Color | None = None
    # Value of announcing the same game as a Tout.
    tout_value: float | None = None


@cache
def _rules(
    calculator: type[CardPowerCalculator],
    trump_types: tuple[Type, ...],
    trump_color: Color | None,
    call_color: Color | None = None,
) -> CardRules:
    trumps = [
        card
        for card in FULL_DECK
        if card.card_type in trump_types or card.card_color == trump_color
    ]
    call_sau = next(
        (
            card
            for card in FULL_DECK
            if card.card_type == Type.SAU and card.card_color == call_color
        ),
        None,
    )
    if issubclass(calculator, _FREE_COLOR_CALCULATORS):
        return CardRules(trumps, calculator(trump_color), call_sau)
    return CardRules(trumps, calculator(), call_sau)


def _sauspiel_rules(call_color: Color) -> CardRules:
    return _rules(
        SauspielCardPowerCalculator, _OBER_AND_UNTER, Color.HERZ, call_color
    )


def _random_source(own: list[int], position: int) -> random.Random:
    """The same hand always gets the same deals, so a bot doesn't change its
    mind between volunteering and choosing its game."""

    return random.Random(hash((position, *sorted(own))))


def _deal_hidden_cards(
    dealer: random.Random,
    hidden: list[int],
    seats: list[int],
    doublers: tuple[int, ...] | None,
) -> dict[int, list[int]]:
    """Deals ``hidden`` evenly to ``seats``.

    Everybody decided about doubling after their first half: it is good for
    those who doubled and not for the others.
    """

    size = len(hidden) // len(seats)
    half = size // 2
    dealer.shuffle(hidden)
    if doublers is None:
        return {
            seat: hidden[index * size : (index + 1) * size]
            for index, seat in enumerate(seats)
        }

    rest = hidden[:]
    hands: dict[int, list[int]] = {}
    # Good first halves are scarce, so deal them first.
    for seat in sorted(seats, key=lambda seat: seat not in doublers):
        first_half = rest[:half]
        earlier = sum(doubler < seat for doubler in doublers)
        for _ in range(_MAX_REDEALS):
            strength = sum(map(DOUBLING_STRENGTHS.__getitem__, first_half))
            if is_worth_doubling(strength, earlier) == (seat in doublers):
                break
            first_half = dealer.sample(rest, half)
        hands[seat] = first_half
        rest = [card for card in rest if card not in first_half]
    dealer.shuffle(rest)
    for index, seat in enumerate(seats):
        hands[seat] = hands[seat] + rest[index * (size - half) :][: size - half]
    return hands


def _imagine_deals(
    player_cards: list[Card],
    position: int,
    doublers: tuple[int, ...] | None,
    amount: int | None = None,
) -> list[list[list[int]]]:
    """Deals the unseen cards to the other seats again and again."""

    own = [card_id(card) for card in player_cards]
    unseen = [number for number in range(len(FULL_DECK)) if number not in own]
    dealer = _random_source(own, position)
    others = [seat for seat in range(4) if seat != position]
    deals = []
    for _ in range(amount or _IMAGINED_DEALS):
        hands = _deal_hidden_cards(dealer, unseen, others, doublers)
        hands[position] = own
        deals.append([hands[seat][:] for seat in range(4)])
    return deals


def signed_runners(rules: CardRules, team_cards: set[int], minimum: int) -> int:
    """How many top trumps in a row one team holds; the result is the same
    whichever team that is."""

    first_is_ours = rules.trumps_by_power[0] in team_cards
    runners = 0
    for trump in rules.trumps_by_power:
        if (trump in team_cards) != first_is_ours:
            break
        runners += 1
    return runners if runners >= minimum else 0


def _play_team_game(
    rules: CardRules,
    hands: list[list[int]],
    sides: list[int],
    price: int,
    stakes: Stakes,
    minimum_runners: int = MIN_RUNNERS,
) -> tuple[int, int, HandState]:
    """The chooser team's (side 1) result per opponent, the value of its
    runners and how the hand ended."""

    team_cards = {
        card for hand, side in zip(hands, sides) if side for card in hand
    }
    runners = stakes.base_price * signed_runners(rules, team_cards, minimum_runners)
    final = play_out(
        rules,
        HandState([hand[:] for hand in hands], sides, chooser_side=1, leader=0),
        None,
    )
    points = sum(points for points, side in zip(final.points, sides) if side)
    result = team_result(points, True, price, stakes.base_price)
    return result + (runners if result > 0 else -runners), runners, final


def _mean(values: list[float]) -> float:
    return sum(values) / len(values)


def estimate_sauspiel(
    player_cards: list[Card],
    position: int,
    call_color: Color,
    stakes: Stakes,
    doublers: tuple[int, ...] | None = None,
) -> GameEstimate:
    rules = _sauspiel_rules(call_color)
    results: list[float] = []
    for hands in _imagine_deals(player_cards, position, doublers):
        sides = [
            int(seat == position or rules.call_sau in hand)
            for seat, hand in enumerate(hands)
        ]
        result, _, _ = _play_team_game(rules, hands, sides, stakes.call_price, stakes)
        results.append(result)
    return GameEstimate(_mean(results), call_color)


def _estimate_alone_game(
    rules: CardRules,
    position: int,
    deals: list[list[list[int]]],
    stakes: Stakes,
    color: Color | None,
    minimum_runners: int,
) -> GameEstimate:
    sides = [int(seat == position) for seat in range(4)]
    results: list[float] = []
    tout_results: list[float] = []
    for hands in deals:
        result, runners, final = _play_team_game(
            rules, hands, sides, stakes.alone_price, stakes, minimum_runners
        )
        results.append(_ALONE_OPPONENTS * result)
        tout = 2 * _ALONE_OPPONENTS * (stakes.alone_price + runners)
        won_all = final.tricks_won[position] == _ALL_TRICKS
        tout_results.append(tout if won_all else -tout)
    return GameEstimate(_mean(results), color, _mean(tout_results))


def _estimate_colored_game(
    calculator: type[CardPowerCalculator],
    trump_types: tuple[Type, ...],
    minimum_runners: int,
    player_cards: list[Card],
    position: int,
    stakes: Stakes,
    doublers: tuple[int, ...] | None,
) -> GameEstimate:
    """The game with the best trump colour."""

    def trump_count(color: Color) -> int:
        return sum(
            card.card_type in trump_types or card.card_color == color
            for card in player_cards
        )

    deals = _imagine_deals(player_cards, position, doublers)
    colors = sorted(Color, key=trump_count, reverse=True)[:_TRUMP_COLORS_TO_TRY]
    return max(
        (
            _estimate_alone_game(
                _rules(calculator, trump_types, color),
                position,
                deals,
                stakes,
                color,
                minimum_runners,
            )
            for color in colors
        ),
        key=lambda estimate: estimate.value,
    )


def estimate_solo(
    player_cards: list[Card],
    position: int,
    stakes: Stakes,
    doublers: tuple[int, ...] | None = None,
) -> GameEstimate:
    return _estimate_colored_game(
        SoloCardPowerCalculator,
        _OBER_AND_UNTER,
        MIN_RUNNERS,
        player_cards,
        position,
        stakes,
        doublers,
    )


def estimate_colored_wenz(
    player_cards: list[Card],
    position: int,
    stakes: Stakes,
    doublers: tuple[int, ...] | None = None,
) -> GameEstimate:
    return _estimate_colored_game(
        WenzCardPowerCalculator,
        (Type.UNTER,),
        MIN_WENZ_RUNNERS,
        player_cards,
        position,
        stakes,
        doublers,
    )


def estimate_colored_geier(
    player_cards: list[Card],
    position: int,
    stakes: Stakes,
    doublers: tuple[int, ...] | None = None,
) -> GameEstimate:
    return _estimate_colored_game(
        GeierCardPowerCalculator,
        (Type.OBER,),
        MIN_WENZ_RUNNERS,
        player_cards,
        position,
        stakes,
        doublers,
    )


def estimate_wenz(
    player_cards: list[Card],
    position: int,
    stakes: Stakes,
    doublers: tuple[int, ...] | None = None,
) -> GameEstimate:
    return _estimate_alone_game(
        _rules(WenzCardPowerCalculator, (Type.UNTER,), None),
        position,
        _imagine_deals(player_cards, position, doublers),
        stakes,
        None,
        MIN_WENZ_RUNNERS,
    )


def estimate_geier(
    player_cards: list[Card],
    position: int,
    stakes: Stakes,
    doublers: tuple[int, ...] | None = None,
) -> GameEstimate:
    return _estimate_alone_game(
        _rules(GeierCardPowerCalculator, (Type.OBER,), None),
        position,
        _imagine_deals(player_cards, position, doublers),
        stakes,
        None,
        MIN_WENZ_RUNNERS,
    )


def estimate_hochzeit_partnership(
    player_cards: list[Card],
    position: int,
    stakes: Stakes,
    choose_swap_card: Callable[[list[Card]], Card],
    doublers: tuple[int, ...] | None = None,
) -> float | None:
    """What accepting a Hochzeit is worth, whoever offered it. None if there
    is no card to swap.

    One of the others holds exactly one trump. It comes to this hand in
    exchange for the card ``choose_swap_card`` picks.
    """

    rules = _rules(HochzeitCardPowerCalculator, _OBER_AND_UNTER, Color.HERZ)
    own = [card_id(card) for card in player_cards]
    if all(rules.suit[card] == TRUMP_SUIT for card in own):
        return None
    given = card_id(choose_swap_card(player_cards))
    unseen = [card for card in range(len(FULL_DECK)) if card not in own]
    trumps = [card for card in unseen if rules.suit[card] == TRUMP_SUIT]
    plain = [card for card in unseen if rules.suit[card] != TRUMP_SUIT]
    size = len(own)
    if not trumps or len(plain) < size - 1:
        return None

    dealer = _random_source(own, position)
    others = [seat for seat in range(4) if seat != position]
    results: list[float] = []
    for _ in range(_IMAGINED_DEALS):
        chooser = dealer.choice(others)
        swapped = dealer.choice(trumps)
        chooser_plain = dealer.sample(plain, size - 1)
        rest = [c for c in unseen if c != swapped and c not in chooser_plain]
        defenders = [seat for seat in others if seat != chooser]
        dealt = _deal_hidden_cards(dealer, rest, defenders, doublers)
        dealt[chooser] = [*chooser_plain, given]
        dealt[position] = [*(card for card in own if card != given), swapped]
        hands = [dealt[seat] for seat in range(4)]
        sides = [int(seat in (position, chooser)) for seat in range(4)]
        result, _, _ = _play_team_game(
            rules, hands, sides, stakes.alone_price, stakes
        )
        results.append(result)
    return _mean(results)


def estimate_ramsch(
    player_cards: list[Card],
    position: int,
    stakes: Stakes,
    doublers: tuple[int, ...] | None = None,
) -> float:
    rules = _rules(RamschCardPowerCalculator, _OBER_AND_UNTER, Color.HERZ)
    results: list[float] = []
    amount = _RAMSCH_DEALS_FACTOR * _IMAGINED_DEALS
    most_prices = stakes.ramsch_limit_in_prices(len(doublers or ()))
    for hands in _imagine_deals(player_cards, position, doublers, amount):
        state = HandState(hands, [0, 1, 2, 3], chooser_side=CHOOSERLESS, leader=0)
        final = play_out(rules, state, None)
        results.append(
            ramsch_result(final, position, stakes.alone_price, most_prices)
        )
    return _mean(results)
