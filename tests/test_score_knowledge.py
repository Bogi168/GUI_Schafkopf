import pytest

from card_classes.CardPowerCalculator import SauspielCardPowerCalculator
from player_classes.score_knowledge import (
    ScoreKnowledge,
    durchmarsch_candidate,
    points_per_player,
    score_seen_by,
)
from player_classes.team_knowledge import TeamKnowledge


@pytest.mark.parametrize(
    "is_active, before, gain, wins",
    [
        (True, 50, 10, False),  # 60 is not enough for the active team
        (True, 50, 11, True),
        (False, 50, 10, True),
        (False, 50, 9, False),
        (False, 60, 20, False),  # already won, nothing left to secure
    ],
)
def test_wins_with_respects_the_tie_rule(is_active, before, gain, wins):
    score = ScoreKnowledge(before, 0, is_active_team=is_active)

    assert score.wins_with(gain) is wins


@pytest.mark.parametrize(
    "is_active, before, gain, loses",
    [
        (True, 50, 10, True),  # opponents win the tie
        (False, 50, 10, False),
        (False, 50, 11, True),
        (True, 60, 20, False),  # already lost
    ],
)
def test_loses_with_mirrors_the_tie_rule(is_active, before, gain, loses):
    score = ScoreKnowledge(0, before, is_active_team=is_active)

    assert score.loses_with(gain) is loses


def test_points_go_to_the_winner_of_each_trick(
    players, eichel_sau, eichel_ten, herz_seven, eichel_seven, gruen_sau, gruen_ten,
    gruen_koenig, gruen_seven, sauspiel_trumps,
):
    p1, p2, p3, p4 = players
    history = [
        [(p1, eichel_sau), (p2, eichel_ten), (p3, herz_seven), (p4, eichel_seven)],
        [(p3, gruen_ten), (p4, gruen_sau), (p1, gruen_koenig), (p2, gruen_seven)],
    ]

    points = points_per_player(
        history, sauspiel_trumps, SauspielCardPowerCalculator()
    )

    assert points == {p3: 21, p4: 25}


def test_points_of_players_of_unknown_allegiance_count_for_neither_side(players):
    p1, p2, p3, p4 = players

    score = score_seen_by(
        player=p1,
        points={p1: 10, p2: 20, p3: 30, p4: 5},
        team_knowledge=TeamKnowledge(teammates=[], opponents=[p2], unknown=[p3, p4]),
        is_active_team=False,
    )

    assert (score.own_points, score.opponent_points) == (10, 20)


@pytest.mark.parametrize(
    "points, has_candidate",
    [
        ((60, 0), False),  # could still end up without the most points
        ((61, 29), True),
        ((61, 30), False),  # 91 points are out of reach
        ((), False),
    ],
)
def test_durchmarsch_candidate(players, points, has_candidate):
    candidate = durchmarsch_candidate(dict(zip(players, points)))

    assert candidate == (players[0] if has_candidate else None)
