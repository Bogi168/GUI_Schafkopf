"""Guessing the callsau owner from how the others play.

Until the callsau falls, only its owner knows the teams of a Sauspiel (see
team_knowledge). But people give themselves away: the chooser's partner
leads trumps and puts full cards on the chooser's tricks, an opponent
overtakes the chooser. A player with such a hunch acts on it long before
there is proof - and, like anybody at the table, is sometimes wrong.

Only cards everybody has seen and shots everybody has heard are used.
"""

from __future__ import annotations

from dataclasses import replace
from typing import TYPE_CHECKING

from player_classes.team_knowledge import TeamKnowledge

if TYPE_CHECKING:
    from card_classes.Cards import Card
    from player_classes.card_play_strategy import CardPlayContext
    from player_classes.Player import Player

# How much likelier the callsau owner is to do something than an opponent of
# the chooser. Rounded towards 1 from 60,000 simulated deals, so that a
# human who plays less predictably than a bot isn't judged too firmly.
_LEADS_TRUMP = 4.0
_LEADS_CALLED_COLOR = 0.1
_LEADS_OTHER_COLOR = 0.6
_FEEDS_CHOOSER = 3.0
_OVERTAKES_CHOOSER = 0.3
_WITHHOLDS_POINTS_FROM_CHOOSER = 0.7

# Cards worth this much are fed to a teammate on purpose.
_FULL_CARD_POINTS = 10
# Playing less than a König as the last to act withholds points.
_KOENIG_POINTS = 4

# How sure a player has to be to act on the suspicion. Everything from 0.55
# to 0.6 gained about 1 cent per hand (benchmarks/bot_duel.py), waiting for
# more certainty gained less: 0.5 at 0.7 and 0.3 at 0.9.
_ACT_ON_SUSPICION = 0.6


def _card_evidence(
    trick: list[tuple[Player, Card]],
    position: int,
    chooser: Player,
    context: CardPlayContext,
) -> float:
    """What the card played at ``position`` says about its player."""

    card = trick[position][1]
    trumps = context.trumps
    if position == 0:
        if card in trumps:
            return _LEADS_TRUMP
        assert context.call_sau is not None
        if card.card_color == context.call_sau.card_color:
            return _LEADS_CALLED_COLOR
        return _LEADS_OTHER_COLOR

    strongest_of = context.card_power_calculator.get_strongest_played_card
    cards_before = [played for _, played in trick[:position]]
    strongest = strongest_of(played_cards=cards_before, trumps=trumps)
    if trick[cards_before.index(strongest)][0] != chooser:
        return 1.0

    if strongest_of(played_cards=[*cards_before, card], trumps=trumps) == card:
        return _OVERTAKES_CHOOSER
    if card.card_type.points >= _FULL_CARD_POINTS:
        return _FEEDS_CHOOSER
    is_last_to_act = position == 3
    if is_last_to_act and card.card_type.points < _KOENIG_POINTS:
        return _WITHHOLDS_POINTS_FROM_CHOOSER
    return 1.0


def callsau_owner_chances(
    chooser: Player, candidates: list[Player], context: CardPlayContext
) -> dict[Player, float]:
    """How likely each of the ``candidates`` is to own the callsau."""

    for candidate in candidates:
        if candidate in context.retaliators:
            # Only the chooser's team can shoot back.
            return {other: float(other == candidate) for other in candidates}

    # The callsau owner cannot shoot against their own team.
    weights = {
        candidate: 0.0 if candidate in context.shooters else 1.0
        for candidate in candidates
    }
    for trick in [*context.trick_history, context.current_trick]:
        for position, (player, _) in enumerate(trick):
            if player in weights:
                weights[player] *= _card_evidence(trick, position, chooser, context)

    total = sum(weights.values())
    return {candidate: weight / total for candidate, weight in weights.items()}


def with_suspected_teams(player: Player, context: CardPlayContext) -> CardPlayContext:
    """``context`` with players of unknown allegiance sorted into the teams
    ``player`` suspects them to be on."""

    knowledge = context.team_knowledge
    if context.call_sau is None or not knowledge.unknown:
        return context

    # Whoever knows no opponent yet is the chooser, everybody else knows
    # that the chooser is one.
    is_chooser = not knowledge.opponents
    chooser = player if is_chooser else knowledge.opponents[0]
    chances = callsau_owner_chances(chooser, knowledge.unknown, context)
    suspect = max(knowledge.unknown, key=lambda candidate: chances[candidate])

    if chances[suspect] >= _ACT_ON_SUSPICION:
        others = [other for other in knowledge.unknown if other != suspect]
        chooser_side, other_side = [suspect], others
        unknown: list[Player] = []
    else:
        chooser_side = []
        other_side = [other for other in knowledge.unknown if chances[other] == 0]
        unknown = [other for other in knowledge.unknown if chances[other] > 0]

    teammates, opponents = (
        (chooser_side, other_side) if is_chooser else (other_side, chooser_side)
    )
    return replace(
        context,
        team_knowledge=TeamKnowledge(
            teammates=teammates,
            opponents=[*knowledge.opponents, *opponents],
            unknown=unknown,
        ),
    )
