"""What a player can say about the score while a hand is being played.

Everybody sees who takes each trick, so a player who counts along knows how
many points everyone has. Only the allegiance can be unclear (see
team_knowledge): points of players who might be on either side count for
neither.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from card_classes.CardPowerCalculator import CardPowerCalculator
    from card_classes.Cards import Card
    from player_classes.Player import Player
    from player_classes.team_knowledge import TeamKnowledge

# Half of the 120 card points. The team that is not active wins a 60:60 tie,
# so it needs exactly these; the active team needs one more.
_HALF_OF_THE_POINTS = 60

# Ramsch: collecting at least 91 points wins (Durchmarsch), which is out of
# reach once the other three share more than this.
_MAX_POINTS_LEFT_BY_DURCHMARSCH = 29


@dataclass(frozen=True)
class ScoreKnowledge:
    """The points already known to belong to either side."""

    own_points: int
    opponent_points: int
    is_active_team: bool

    def wins_with(self, points: int) -> bool:
        """Whether taking ``points`` more is what secures the game."""

        needed = _HALF_OF_THE_POINTS + (1 if self.is_active_team else 0)
        return self.own_points < needed <= self.own_points + points

    def loses_with(self, points: int) -> bool:
        """Whether leaving ``points`` more to the opponents is what hands
        them the game."""

        needed = _HALF_OF_THE_POINTS + (0 if self.is_active_team else 1)
        return self.opponent_points < needed <= self.opponent_points + points


def points_per_player(
    trick_history: list[list[tuple[Player, Card]]],
    trumps: list[Card],
    card_power_calculator: CardPowerCalculator,
) -> dict[Player, int]:
    """The points of everybody who has won a trick so far."""

    points: dict[Player, int] = {}
    for trick in trick_history:
        if not trick:
            continue
        cards = [card for _, card in trick]
        strongest = card_power_calculator.get_strongest_played_card(
            played_cards=cards, trumps=trumps
        )
        winner = trick[cards.index(strongest)][0]
        points[winner] = points.get(winner, 0) + sum(
            card.card_type.points for card in cards
        )
    return points


def score_seen_by(
    player: Player,
    points: dict[Player, int],
    team_knowledge: TeamKnowledge,
    is_active_team: bool,
) -> ScoreKnowledge:
    """Splits ``points`` into what ``player`` knows to be theirs and the
    opponents'."""

    own_side = [player, *team_knowledge.teammates]
    return ScoreKnowledge(
        own_points=sum(points.get(member, 0) for member in own_side),
        opponent_points=sum(
            points.get(opponent, 0) for opponent in team_knowledge.opponents
        ),
        is_active_team=is_active_team,
    )


def durchmarsch_candidate(points: dict[Player, int]) -> Player | None:
    """The Ramsch player who can now only win by a Durchmarsch, if any.

    With more than half of the points they are certain to have the most, and
    therefore to lose - unless they go on to reach the Durchmarsch.
    """

    for player, player_points in points.items():
        others_points = sum(points.values()) - player_points
        if (
            player_points > _HALF_OF_THE_POINTS
            and others_points <= _MAX_POINTS_LEFT_BY_DURCHMARSCH
        ):
            return player
    return None
