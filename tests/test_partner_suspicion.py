import pytest

from card_classes.CardPowerCalculator import SauspielCardPowerCalculator
from player_classes.card_play_strategy import CardPlayContext, choose_card_to_play
from player_classes.partner_suspicion import (
    callsau_owner_chances,
    with_suspected_teams,
)
from player_classes.team_knowledge import TeamKnowledge


@pytest.fixture
def context_for(players, sauspiel_trumps, eichel_sau):
    """Builds the context of ``player`` in a Sauspiel on the Eichel Sau that
    players[0] chose and whose teams aren't known yet."""

    def build(player, history=(), current_trick=(), shooters=(), retaliators=()):
        chooser = players[0]
        unknown = [p for p in players if p not in (player, chooser)]
        return CardPlayContext(
            current_trick=list(current_trick),
            trumps=sauspiel_trumps,
            card_power_calculator=SauspielCardPowerCalculator(),
            played_cards_history=[card for trick in history for _, card in trick],
            team_knowledge=TeamKnowledge(
                teammates=[],
                opponents=[] if player == chooser else [chooser],
                unknown=unknown,
            ),
            is_ramsch=False,
            is_tout=False,
            is_active_team=player == chooser,
            is_solo_mode=False,
            call_sau=eichel_sau,
            tricks_remaining=8 - len(history),
            trick_history=[list(trick) for trick in history],
            known_trumpless=[],
            shooters=list(shooters),
            retaliators=list(retaliators),
        )

    return build


def _chances(players, context):
    return callsau_owner_chances(players[0], context.team_knowledge.unknown, context)


def test_without_evidence_everybody_is_equally_suspicious(players, context_for):
    context = context_for(players[0])

    assert list(_chances(players, context).values()) == [pytest.approx(1 / 3)] * 3
    assert with_suspected_teams(players[0], context).team_knowledge == (
        context.team_knowledge
    )


def test_leading_trump_looks_like_the_partner(players, context_for, herz_seven):
    _, p2, p3, p4 = players
    context = context_for(p4, current_trick=[(p2, herz_seven)])

    knowledge = with_suspected_teams(p4, context).team_knowledge

    assert knowledge.opponents == [players[0], p2]
    assert knowledge.teammates == [p3]
    assert knowledge.unknown == []


@pytest.mark.parametrize("lead", ["gruen_sau", "eichel_seven"])
def test_leading_a_plain_suit_looks_like_an_opponent(
    players, context_for, lead, request
):
    _, p2, p3, p4 = players
    context = context_for(
        p4, current_trick=[(p2, request.getfixturevalue(lead))]
    )

    knowledge = with_suspected_teams(p4, context).team_knowledge

    assert knowledge.teammates == [p2]
    assert knowledge.opponents == [players[0], p3]


def test_chooser_trusts_whoever_feeds_them(
    players, context_for, eichel_ober, herz_ten, herz_seven, herz_eight
):
    p1, p2, p3, p4 = players
    history = [[(p1, eichel_ober), (p2, herz_seven), (p3, herz_ten), (p4, herz_eight)]]

    knowledge = with_suspected_teams(p1, context_for(p1, history)).team_knowledge

    assert knowledge.teammates == [p3]
    assert knowledge.opponents == [p2, p4]


def test_overtaking_the_chooser_speaks_against_being_the_partner(
    players, context_for, herz_koenig, herz_ober
):
    p1, p2, p3, p4 = players
    context = context_for(p4, current_trick=[(p1, herz_koenig), (p2, herz_ober)])

    chances = _chances(players, context)

    assert chances[p2] < chances[p3]


def test_cards_on_other_players_tricks_are_no_evidence(
    players, context_for, eichel_ober, herz_ten, herz_seven, herz_koenig
):
    p1, p2, p3, p4 = players
    history = [[(p4, eichel_ober), (p1, herz_seven), (p2, herz_ten), (p3, herz_koenig)]]

    chances = _chances(players, context_for(p4, history))

    assert chances[p2] == chances[p3]


def test_a_shot_proves_the_shooter_is_an_opponent_of_the_chooser(
    players, context_for
):
    p1, p2, p3, p4 = players

    for_chooser = with_suspected_teams(p1, context_for(p1, shooters=[p2]))
    for_defender = with_suspected_teams(p4, context_for(p4, shooters=[p2]))

    assert for_chooser.team_knowledge == TeamKnowledge([], [p2], [p3, p4])
    assert for_defender.team_knowledge == TeamKnowledge([p2], [p1, p3], [])


def test_shooting_back_proves_the_partner_whatever_they_play(
    players, context_for, gruen_sau
):
    p1, p2, p3, p4 = players
    context = context_for(
        p4, current_trick=[(p2, gruen_sau)], shooters=[p4], retaliators=[p2]
    )

    knowledge = with_suspected_teams(p4, context).team_knowledge

    assert knowledge == TeamKnowledge([p3], [p1, p2], [])


def test_known_teams_are_left_alone(players, context_for):
    p1, p2, p3, p4 = players
    context = context_for(p1, shooters=[p3])
    known = TeamKnowledge(teammates=[p2], opponents=[p3, p4], unknown=[])
    object.__setattr__(context, "team_knowledge", known)

    assert with_suspected_teams(p1, context) is context


def test_a_bot_feeds_the_suspected_partner(
    players, context_for, eichel_ober, gruen_ober, herz_seven, herz_eight, herz_ten,
    herz_nine, herz_koenig, gruen_sau, gruen_ten, gruen_nine, schellen_ten,
    schellen_seven,
):
    """The chooser saw p3 feed an earlier trick, so p3's secure trick gets a
    Ten - which it doesn't without that hint."""

    p1, p2, p3, p4 = players
    p1.player_cards = [schellen_ten, schellen_seven]
    trick = [(p2, gruen_nine), (p3, gruen_sau), (p4, gruen_ten)]
    hint = [[(p1, eichel_ober), (p2, herz_seven), (p3, herz_ten), (p4, herz_eight)]]

    def choice(history):
        return choose_card_to_play(
            p1,
            [schellen_ten, schellen_seven],
            context_for(p1, history, current_trick=trick),
        )

    assert choice(hint) == schellen_ten
    assert choice([]) == schellen_seven
