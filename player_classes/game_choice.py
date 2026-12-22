"""Which game a bot plays, if any: the one with the best expected value.

See game_evaluation for where the values come from. Passing is an option
with a value of its own: it isn't free, because somebody else will play and
a weak hand usually pays for it.
"""

from __future__ import annotations

import math
from functools import cached_property
from typing import TYPE_CHECKING

from card_classes.Cards import Color, Type
from player_classes.bot_strategy import best_hochzeit_swap_card, best_sau_color
from player_classes.game_evaluation import (
    GameEstimate,
    Stakes,
    estimate_colored_geier,
    estimate_colored_wenz,
    estimate_geier,
    estimate_hochzeit_partnership,
    estimate_ramsch,
    estimate_sauspiel,
    estimate_solo,
    estimate_wenz,
)

if TYPE_CHECKING:
    from card_classes.Cards import Card
    from game_classes.Game import Game

# Game mode ranks (see game_classes/game_modes/*.py): higher outranks lower.
_RAMSCH_RANK = 1
_SAUSPIEL_RANK = 2
_HOCHZEIT_RANK = 3
# The games of a lone chooser: the HandValue attribute with the estimate, the
# rank of the game and the rank of its Tout.
_ALONE_GAMES = (
    ("colored_geier", 4, 9),
    ("colored_wenz", 5, 10),
    ("geier", 6, 11),
    ("wenz", 7, 12),
    ("solo", 8, 13),
)

# All values below are cents at the default prices and grow with the stakes.

# Opponents shoot when the chooser is in trouble, which the estimates leave
# out. Measured over 3,500 hands around the break-even point, games turn out
# this much worse than estimated.
_SAUSPIEL_OVERESTIMATE = 5.0
_ALONE_OVERESTIMATE = 8.0

# How often passing ends in a Ramsch while nobody has volunteered, by table
# position. The last player decides about it alone.
_RAMSCH_CHANCES = (0.05, 0.1, 0.25)
# If somebody else plays, a hand that would be break-even in its own Sauspiel
# loses this much; the better the hand, the better it does as partner or
# opponent.
_OTHERS_PLAY_VALUE = -8.0
_OTHERS_PLAY_SHARE = 0.65
_OTHERS_PLAY_RANGE = (-11.0, 20.0)
# Hands good enough to think about outbidding somebody earn this by passing.
_VALUE_BEHIND_A_VOLUNTEER = 20.0

# Declining a Hochzeit costs about this much, since the next player may take
# it.
_DECLINED_HOCHZEIT_VALUE = -5.0


def can_offer_hochzeit(player_cards: list[Card]) -> bool:
    """Whether the hand holds the single trump a Hochzeit is made of."""

    return (
        sum(
            card.card_type in (Type.OBER, Type.UNTER) or card.card_color == Color.HERZ
            for card in player_cards
        )
        == 1
    )


class HandValue:
    """The expected values of a hand, each worked out when first needed."""

    def __init__(
        self,
        player_cards: list[Card],
        position: int,
        stakes: Stakes,
        call_colors: list[Color],
        doublers: tuple[int, ...] | None = None,
        barred_ranks: frozenset[int] = frozenset(),
    ) -> None:
        self.player_cards = list(player_cards)
        self._position = position
        self._stakes = stakes
        self._call_colors = call_colors
        self._doublers = doublers
        self._barred_ranks = barred_ranks
        self.scale = stakes.scale

    def may_play(self, rank: int) -> bool:
        """Whether the table agreed to play this game before the match."""

        return rank not in self._barred_ranks

    @cached_property
    def sauspiel(self) -> GameEstimate | None:
        """The Sauspiel with the best Sau to call, or None without any.

        Calling the shortest suit earns 3 cents more than calling the one
        with the highest estimate: the imagined players don't make the most
        of a long suit.
        """

        if not self._call_colors:
            return None
        color = best_sau_color(
            self.player_cards,
            {str(number): color for number, color in enumerate(self._call_colors)},
        )
        return estimate_sauspiel(
            self.player_cards,
            self._position,
            color,
            self._stakes,
            self._doublers,
        )

    @cached_property
    def solo(self) -> GameEstimate:
        return estimate_solo(
            self.player_cards, self._position, self._stakes, self._doublers
        )

    @cached_property
    def wenz(self) -> GameEstimate:
        return estimate_wenz(
            self.player_cards, self._position, self._stakes, self._doublers
        )

    @cached_property
    def geier(self) -> GameEstimate:
        return estimate_geier(
            self.player_cards, self._position, self._stakes, self._doublers
        )

    @cached_property
    def colored_wenz(self) -> GameEstimate:
        return estimate_colored_wenz(
            self.player_cards, self._position, self._stakes, self._doublers
        )

    @cached_property
    def colored_geier(self) -> GameEstimate:
        return estimate_colored_geier(
            self.player_cards, self._position, self._stakes, self._doublers
        )

    @cached_property
    def hochzeit_partnership(self) -> float | None:
        def swap_card(cards: list[Card]) -> Card:
            legal = [
                card
                for card in cards
                if card.card_type not in (Type.OBER, Type.UNTER)
                and card.card_color != Color.HERZ
            ]
            return best_hochzeit_swap_card(player_cards=cards, legal_cards=legal)

        return estimate_hochzeit_partnership(
            self.player_cards,
            self._position,
            self._stakes,
            swap_card,
            self._doublers,
        )

    @cached_property
    def ramsch(self) -> float:
        return estimate_ramsch(
            self.player_cards, self._position, self._stakes, self._doublers
        )

    @cached_property
    def by_rank(self) -> dict[int, float]:
        """What to expect from every game the hand may choose, by rank. A
        Hochzeit is missing: it is offered whatever it is worth."""

        alone_overestimate = _ALONE_OVERESTIMATE * self.scale
        values: dict[int, float] = {}
        for name, rank, tout_rank in _ALONE_GAMES:
            # Thinking about games nobody may play would only take time.
            if not (self.may_play(rank) or self.may_play(tout_rank)):
                continue
            estimate: GameEstimate = getattr(self, name)
            values[rank] = estimate.value - alone_overestimate
            if estimate.tout_value is not None:
                values[tout_rank] = estimate.tout_value - alone_overestimate
        if self.sauspiel is not None:
            values[_SAUSPIEL_RANK] = (
                self.sauspiel.value - _SAUSPIEL_OVERESTIMATE * self.scale
            )
        return {rank: value for rank, value in values.items() if self.may_play(rank)}

    def trump_color(self, game_rank: int) -> Color | None:
        """The best trump colour for a game whose chooser picks one."""

        for name, *ranks in _ALONE_GAMES:
            if game_rank in ranks:
                return getattr(self, name).color
        return None

    @cached_property
    def passing(self) -> float:
        """What to expect from passing while nobody has volunteered."""

        # Without a Ramsch the cards are thrown in, which is worth nothing.
        ramsch = self.ramsch if self.may_play(_RAMSCH_RANK) else 0.0
        if self._position >= len(_RAMSCH_CHANCES):
            return max(0.0, ramsch)
        chance = _RAMSCH_CHANCES[self._position]
        own_game = self.sauspiel.value if self.sauspiel else 0.0
        lowest, highest = (self.scale * value for value in _OTHERS_PLAY_RANGE)
        others_play = self.scale * _OTHERS_PLAY_VALUE + _OTHERS_PLAY_SHARE * own_game
        others_play = min(highest, max(lowest, others_play))
        return chance * ramsch + (1 - chance) * others_play


def wants_to_play(hand: HandValue, players_who_want_to_play_count: int) -> bool:
    """Decides whether a bot wants to enter the game-choosing process.

    A hand with a single trump always offers a Hochzeit. A Sauspiel is only
    an option for the first volunteer: everybody after has to outbid it.
    """

    if can_offer_hochzeit(hand.player_cards) and hand.may_play(_HOCHZEIT_RANK):
        return True
    if not hand.by_rank:
        return False
    if players_who_want_to_play_count == 0:
        return max(hand.by_rank.values()) > hand.passing
    return _best_alone_value(hand) > _VALUE_BEHIND_A_VOLUNTEER * hand.scale


def _best_alone_value(hand: HandValue) -> float:
    return max(
        (value for rank, value in hand.by_rank.items() if rank != _SAUSPIEL_RANK),
        default=-math.inf,
    )


def choose_game_mode(
    hand: HandValue, options: dict[str, type[Game]], can_pass: bool
) -> type[Game] | None:
    """Picks the legal game mode with the highest expected value, or None to
    pass if that is allowed and nothing legal is worth playing."""

    modes_by_rank = {mode.rank: mode for mode in options.values()}
    if not modes_by_rank:
        return None
    if can_offer_hochzeit(hand.player_cards) and _HOCHZEIT_RANK in modes_by_rank:
        return modes_by_rank[_HOCHZEIT_RANK]

    values = {
        rank: value for rank, value in hand.by_rank.items() if rank in modes_by_rank
    }
    best = max(values, key=values.__getitem__, default=None)
    worthwhile = _VALUE_BEHIND_A_VOLUNTEER * hand.scale
    if best is None or (can_pass and values[best] <= worthwhile):
        return None if can_pass else min(modes_by_rank.values(), key=lambda m: m.rank)
    return modes_by_rank[best]


def accepts_hochzeit(hand: HandValue) -> bool:
    value = hand.hochzeit_partnership
    return value is not None and value > _DECLINED_HOCHZEIT_VALUE * hand.scale


def accepts_ramsch(hand: HandValue) -> bool:
    """Declining a Ramsch redeals, which is worth nothing on average."""

    return hand.ramsch > 0
