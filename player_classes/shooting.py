"""Whether a bot shoots, or answers a shot.

Like before playing a card (see lookahead), a bot imagines how the hidden
cards may be spread and plays each of these hands to the end. A shot doubles
the result and makes the shooter's team the active one, which then needs 61
points. Imagined players know everybody's cards, which flatters the opponents
of a lone chooser, so how much a shot has to promise was measured: 3,600 hands
were played with and without every possible shot and answer.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from player_classes.bot_strategy import (
    COLORED_WENZ_TRUMP_COUNT,
    WENZ_TRUMP_COUNT,
    can_guarantee_a_trick,
    has_trump_majority,
)
from player_classes.game_evaluation import (
    MIN_RUNNERS,
    MIN_WENZ_RUNNERS,
    signed_runners,
)
from player_classes.hand_simulation import (
    HandState,
    play_out,
    ramsch_result,
    team_result,
)
from player_classes.lookahead import PublicView, imagine_hands

if TYPE_CHECKING:
    from player_classes.card_play_strategy import CardPlayContext
    from player_classes.Player import Player

# A decision takes about 45 ms. Strong choosers are rare among random hands,
# so it takes many to pick from.
_IMAGINED_HANDS = 100
_HANDS_TO_PICK_FROM = 8
_MIN_IMAGINED_HANDS = 8

# What a shot has to promise, in cents at the default prices.
_MIN_GAIN_SAUSPIEL = 8.0
_MIN_GAIN_HOCHZEIT = 25.0
_MIN_GAIN_ALONE = 40.0
_MIN_GAIN_RAMSCH = 10.0
# The same for answering a shot, in any game.
_MIN_ANSWER_GAIN = 10.0

_ALL_TRICKS = 8


def _imagined_ends(
    player: Player, context: CardPlayContext
) -> tuple[PublicView, list[tuple[HandState, HandState]]]:
    """Imagined hands, each with how it ends."""

    view = PublicView(player, context)
    hands = imagine_hands(view, _IMAGINED_HANDS, _HANDS_TO_PICK_FROM)
    if len(hands) < _MIN_IMAGINED_HANDS:
        return view, []
    return view, [(hand, play_out(view.rules, hand.copy(), None)) for hand in hands]


def _team_gain(
    player: Player, context: CardPlayContext, view: PublicView, hand: HandState,
    final: HandState,
) -> float:
    """What doubling and being the active team changes for the player."""

    stakes = player.stakes
    own_side = hand.sides[view.seat]
    team = [seat for seat, side in enumerate(hand.sides) if side == own_side]
    points = sum(final.points[seat] for seat in team)
    is_wenz = len(context.trumps) <= COLORED_WENZ_TRUMP_COUNT
    runners = stakes.base_price * signed_runners(
        view.rules,
        {card for seat in team for card in hand.hands[seat] + view.played[seat]},
        MIN_WENZ_RUNNERS if is_wenz else MIN_RUNNERS,
    )
    price = stakes.alone_price if context.call_sau is None else stakes.call_price

    def result(is_active: bool) -> int:
        value = team_result(points, is_active, price, stakes.base_price)
        return value + (runners if value > 0 else -runners)

    return 2 * result(is_active=True) - result(is_active=False)


def _ramsch_gain(
    player: Player, context: CardPlayContext, view: PublicView, final: HandState
) -> float:
    price = player.stakes.alone_price
    limit = context.ramsch_limit_in_prices
    # Doubling uses up half of what is left below the limit.
    limit_after = None if limit is None else limit / 2
    return 2 * ramsch_result(
        final, view.seat, price, limit_after
    ) - ramsch_result(final, view.seat, price, limit)


def expected_gain(player: Player, context: CardPlayContext) -> float | None:
    """Cents a shot (or the answer to one) earns on average, before earlier
    doubles. None if the hidden cards can't be imagined."""

    view, ends = _imagined_ends(player, context)
    if not ends:
        return None
    gains = [
        _ramsch_gain(player, context, view, final)
        if context.is_ramsch
        else _team_gain(player, context, view, hand, final)
        for hand, final in ends
    ]
    return sum(gains) / len(gains)


def _min_gain(context: CardPlayContext, shoots_back: bool) -> float:
    if shoots_back:
        return _MIN_ANSWER_GAIN
    if context.is_ramsch:
        return _MIN_GAIN_RAMSCH
    if context.call_sau is not None:
        return _MIN_GAIN_SAUSPIEL
    return _MIN_GAIN_ALONE if context.is_solo_mode else _MIN_GAIN_HOCHZEIT


def _surely_wins_all_tricks(player: Player, context: CardPlayContext) -> bool:
    _, ends = _imagined_ends(player, context)
    return bool(ends) and all(
        sum(
            tricks
            for tricks, side in zip(final.tricks_won, final.sides)
            if side == final.chooser_side
        )
        == _ALL_TRICKS
        for _, final in ends
    )


def wants_to_shoot(
    player: Player, context: CardPlayContext, shoots_back: bool = False
) -> bool:
    """Decides whether a bot shoots or, with ``shoots_back``, answers a shot."""

    if context.is_tout:
        # A single trick beats the chooser, so whoever shoots has one.
        if shoots_back:
            return _surely_wins_all_tricks(player, context)
        return can_guarantee_a_trick(player.player_cards, context.trumps)

    if len(context.trumps) == WENZ_TRUMP_COUNT and not shoots_back:
        # However good it looked, shooting on expected value lost 20 cents.
        return has_trump_majority(player.player_cards, context.trumps)

    gain = expected_gain(player, context)
    return gain is not None and gain > (
        _min_gain(context, shoots_back) * player.stakes.scale
    )
