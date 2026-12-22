import pytest

from card_classes.Cards import Color
from card_classes.CardPowerCalculator import (
    RamschCardPowerCalculator,
    SauspielCardPowerCalculator,
)
from player_classes.card_play_strategy import (
    _bring_home,
    CardPlayContext,
    _is_highest_remaining,
    _non_trump_suit_count,
    _players_void_of_suit,
    _players_void_of_trumps,
    _remaining_unseen_cards,
    _safe_low_card,
    choose_card_to_play,
)
from player_classes.team_knowledge import TeamKnowledge


class _FakePlayer:
    def __init__(self, player_cards):
        self.player_cards = player_cards


def _context(
    current_trick=(),
    trumps=(),
    cpc=None,
    history=(),
    teammates=(),
    opponents=(),
    unknown=(),
    is_ramsch=False,
    is_tout=False,
    is_active_team=False,
    is_solo_mode=False,
    call_sau=None,
    tricks_remaining=8,
    trick_history=(),
    known_trumpless=(),
    shooters=(),
    retaliators=(),
):
    return CardPlayContext(
        current_trick=list(current_trick),
        trumps=list(trumps),
        card_power_calculator=cpc or SauspielCardPowerCalculator(),
        played_cards_history=list(history),
        team_knowledge=TeamKnowledge(
            teammates=list(teammates), opponents=list(opponents), unknown=list(unknown)
        ),
        is_ramsch=is_ramsch,
        is_tout=is_tout,
        is_active_team=is_active_team,
        is_solo_mode=is_solo_mode,
        call_sau=call_sau,
        tricks_remaining=tricks_remaining,
        trick_history=[list(trick) for trick in trick_history],
        known_trumpless=list(known_trumpless),
        shooters=list(shooters),
        retaliators=list(retaliators),
    )


# _remaining_unseen_cards


def test_remaining_unseen_cards_excludes_seen_cards(
    eichel_sau, eichel_ten, eichel_koenig, herz_sau
):
    unseen = _remaining_unseen_cards(
        own_hand=[eichel_sau],
        played_cards_history=[eichel_ten],
        current_trick_cards=[herz_sau],
    )

    assert eichel_sau not in unseen
    assert eichel_ten not in unseen
    assert herz_sau not in unseen
    assert eichel_koenig in unseen
    assert len(unseen) == 32 - 3


# _is_highest_remaining


def test_is_highest_remaining_true_for_strongest_trump(
    eichel_ober, gruen_ober, sauspiel_trumps
):
    cpc = SauspielCardPowerCalculator()

    assert _is_highest_remaining(eichel_ober, [gruen_ober], sauspiel_trumps, cpc) is True


def test_is_highest_remaining_false_when_higher_trump_unseen(
    gruen_ober, eichel_ober, sauspiel_trumps
):
    cpc = SauspielCardPowerCalculator()

    assert _is_highest_remaining(gruen_ober, [eichel_ober], sauspiel_trumps, cpc) is False


def test_is_highest_remaining_non_trump_beaten_by_unseen_trump(
    eichel_sau, gruen_unter, sauspiel_trumps
):
    cpc = SauspielCardPowerCalculator()

    assert _is_highest_remaining(eichel_sau, [gruen_unter], sauspiel_trumps, cpc) is False


def test_is_highest_remaining_non_trump_safe_with_only_lower_same_suit_unseen(
    eichel_sau, eichel_koenig, sauspiel_trumps
):
    cpc = SauspielCardPowerCalculator()

    assert _is_highest_remaining(eichel_sau, [eichel_koenig], sauspiel_trumps, cpc) is True


# _safe_low_card


def test_safe_low_card_prefers_zero_point_non_trump(
    eichel_ober, eichel_seven, gruen_koenig, sauspiel_trumps
):
    cpc = SauspielCardPowerCalculator()

    result = _safe_low_card([eichel_ober, eichel_seven, gruen_koenig], sauspiel_trumps, cpc)

    assert result == eichel_seven


def test_safe_low_card_picks_lowest_point_trump_when_only_trumps(
    eichel_unter, herz_ober, sauspiel_trumps
):
    cpc = SauspielCardPowerCalculator()

    result = _safe_low_card([eichel_unter, herz_ober], sauspiel_trumps, cpc)

    assert result == eichel_unter


# _non_trump_suit_count


def test_non_trump_suit_count_excludes_trumps(
    gruen_seven, gruen_koenig, gruen_unter, sauspiel_trumps
):
    cards = [gruen_seven, gruen_koenig, gruen_unter]

    assert _non_trump_suit_count(cards, Color.GRUEN, sauspiel_trumps) == 2


# choose_card_to_play - trivial case


def test_single_legal_card_is_returned_immediately(eichel_sau, sauspiel_trumps):
    player = _FakePlayer(player_cards=[eichel_sau])
    context = _context(trumps=sauspiel_trumps)

    assert choose_card_to_play(player, [eichel_sau], context) == eichel_sau


# choose_card_to_play - leading


def test_lead_ramsch_picks_lowest_point_non_trump(
    eichel_koenig, gruen_seven, herz_ober, sauspiel_trumps
):
    player = _FakePlayer(player_cards=[eichel_koenig, gruen_seven, herz_ober])
    context = _context(trumps=sauspiel_trumps, is_ramsch=True)

    result = choose_card_to_play(
        player, [eichel_koenig, gruen_seven, herz_ober], context
    )

    assert result == gruen_seven


def test_lead_tout_chooser_plays_strongest_card(
    eichel_seven, herz_ober, sauspiel_trumps
):
    player = _FakePlayer(player_cards=[eichel_seven, herz_ober])
    context = _context(trumps=sauspiel_trumps, is_tout=True, teammates=[])

    result = choose_card_to_play(player, [eichel_seven, herz_ober], context)

    assert result == herz_ober


def test_lead_guaranteed_trump_is_played(eichel_ober, eichel_seven, sauspiel_trumps):
    player = _FakePlayer(player_cards=[eichel_ober, eichel_seven])
    context = _context(trumps=sauspiel_trumps, is_active_team=True)

    result = choose_card_to_play(player, [eichel_ober, eichel_seven], context)

    assert result == eichel_ober


def test_lead_opponent_draws_trumps_early_only_when_clearly_the_strongest(
    eichel_ober, gruen_ober, herz_ober, eichel_unter, gruen_unter, herz_sau,
    eichel_seven, sauspiel_trumps,
):
    context = _context(trumps=sauspiel_trumps, is_active_team=False)

    weak = [eichel_ober, eichel_seven]
    assert choose_card_to_play(_FakePlayer(player_cards=weak), weak, context) == eichel_seven

    strong = [
        eichel_ober, gruen_ober, herz_ober, eichel_unter, gruen_unter, herz_sau, eichel_seven
    ]
    assert choose_card_to_play(_FakePlayer(player_cards=strong), strong, context) == eichel_ober


@pytest.mark.parametrize("answered", [False, True])
def test_a_shot_does_not_swap_who_draws_trumps_and_who_seeks(
    eichel_eight, schellen_sau, eichel_sau, gruen_ober, sauspiel_trumps, answered
):
    """Unless answered, a shot makes the opponents the active team."""

    shooter, chooser = _FakePlayer([]), _FakePlayer([])
    shots = dict(shooters=[shooter], retaliators=[chooser] if answered else [])
    hand = [gruen_ober, schellen_sau, eichel_eight]

    seeking = _context(
        trumps=sauspiel_trumps, call_sau=eichel_sau, is_active_team=not answered, **shots
    )
    assert not seeking.plays_for_chooser
    assert choose_card_to_play(_FakePlayer(player_cards=hand), hand, seeking) == eichel_eight

    drawing = _context(
        trumps=sauspiel_trumps, call_sau=eichel_sau, is_active_team=answered, **shots
    )
    assert drawing.plays_for_chooser
    assert choose_card_to_play(_FakePlayer(player_cards=hand), hand, drawing) == gruen_ober


def test_lead_active_team_draws_trump_early(eichel_sau, gruen_ober, sauspiel_trumps):
    player = _FakePlayer(player_cards=[gruen_ober, eichel_sau])
    context = _context(trumps=sauspiel_trumps, is_active_team=True, tricks_remaining=8)

    result = choose_card_to_play(player, [gruen_ober, eichel_sau], context)

    assert result == gruen_ober


def test_lead_non_active_team_does_not_draw_trump_early(
    eichel_sau, gruen_ober, sauspiel_trumps
):
    player = _FakePlayer(player_cards=[gruen_ober, eichel_sau])
    context = _context(trumps=sauspiel_trumps, is_active_team=False, tricks_remaining=8)

    result = choose_card_to_play(player, [gruen_ober, eichel_sau], context)

    assert result == eichel_sau


def test_lead_active_team_trump_draw_only_applies_early_game(
    eichel_sau, gruen_ober, sauspiel_trumps
):
    player = _FakePlayer(player_cards=[gruen_ober, eichel_sau])
    context = _context(trumps=sauspiel_trumps, is_active_team=True, tricks_remaining=2)

    result = choose_card_to_play(player, [gruen_ober, eichel_sau], context)

    assert result == eichel_sau


def test_lead_solo_chooser_draws_trump_even_after_shoot_flips_active_team(
    eichel_sau, gruen_ober, sauspiel_trumps
):
    player = _FakePlayer(player_cards=[gruen_ober, eichel_sau])
    context = _context(
        trumps=sauspiel_trumps,
        is_solo_mode=True,
        teammates=[],
        is_active_team=False,
        tricks_remaining=8,
    )

    result = choose_card_to_play(player, [gruen_ober, eichel_sau], context)

    assert result == gruen_ober


def test_lead_solo_defender_does_not_draw_trump_even_after_shoot_flips_active_team(
    eichel_sau, gruen_ober, sauspiel_trumps
):
    player = _FakePlayer(player_cards=[gruen_ober, eichel_sau])
    context = _context(
        trumps=sauspiel_trumps,
        is_solo_mode=True,
        teammates=["teammate"],
        is_active_team=True,
        tricks_remaining=8,
    )

    result = choose_card_to_play(player, [gruen_ober, eichel_sau], context)

    assert result == eichel_sau


def test_lead_early_sau_is_played(eichel_sau, gruen_seven, gruen_koenig, sauspiel_trumps):
    player = _FakePlayer(player_cards=[eichel_sau, gruen_seven, gruen_koenig])
    context = _context(trumps=sauspiel_trumps, tricks_remaining=8)

    result = choose_card_to_play(player, [eichel_sau, gruen_seven], context)

    assert result == eichel_sau


def test_lead_shortest_suit_when_no_safe_sau(
    gruen_seven, gruen_koenig, schellen_eight, sauspiel_trumps
):
    player = _FakePlayer(player_cards=[gruen_seven, gruen_koenig, schellen_eight])
    context = _context(trumps=sauspiel_trumps, tricks_remaining=2)

    result = choose_card_to_play(player, [gruen_seven, schellen_eight], context)

    assert result == schellen_eight


def test_lead_fallback_picks_lowest_point_trump(
    herz_unter, eichel_unter, sauspiel_trumps
):
    player = _FakePlayer(player_cards=[herz_unter, eichel_unter])
    context = _context(trumps=sauspiel_trumps)

    result = choose_card_to_play(player, [herz_unter, eichel_unter], context)

    assert result == herz_unter


# choose_card_to_play - leading, call sau seeking/avoiding/running away


def test_lead_seeks_call_sau_color_when_not_active_team(
    eichel_sau, eichel_koenig, eichel_seven, gruen_unter, sauspiel_trumps
):
    player = _FakePlayer(player_cards=[eichel_koenig, eichel_seven, gruen_unter])
    context = _context(trumps=sauspiel_trumps, is_active_team=False, call_sau=eichel_sau)

    result = choose_card_to_play(
        player, [eichel_koenig, eichel_seven, gruen_unter], context
    )

    assert result == eichel_seven


def test_lead_active_team_avoids_call_sau_color(
    eichel_sau, eichel_koenig, gruen_seven, gruen_eight, herz_seven, sauspiel_trumps
):
    player_cards = [eichel_koenig, gruen_seven, gruen_eight, herz_seven]
    player = _FakePlayer(player_cards=player_cards)
    context = _context(
        trumps=sauspiel_trumps,
        is_active_team=True,
        call_sau=eichel_sau,
        tricks_remaining=2,
    )

    result = choose_card_to_play(player, player_cards, context)

    assert result == gruen_seven


def test_lead_active_team_can_lead_call_sau_color_when_no_trumps_left(
    eichel_sau, eichel_koenig, gruen_seven, gruen_eight, sauspiel_trumps
):
    player_cards = [eichel_koenig, gruen_seven, gruen_eight]
    player = _FakePlayer(player_cards=player_cards)
    context = _context(trumps=sauspiel_trumps, is_active_team=True, call_sau=eichel_sau)

    result = choose_card_to_play(player, player_cards, context)

    # Without any trumps left, the chooser can no longer be put under
    # Sau-Zwang on a later trick - leading the called colour is legit.
    assert result == eichel_koenig


def test_lead_active_team_can_lead_call_sau_color_once_revealed(
    eichel_sau, eichel_koenig, gruen_seven, gruen_eight, sauspiel_trumps
):
    player = _FakePlayer(player_cards=[eichel_koenig, gruen_seven, gruen_eight])
    context = _context(
        trumps=sauspiel_trumps,
        is_active_team=True,
        call_sau=eichel_sau,
        history=[eichel_sau],
    )

    result = choose_card_to_play(
        player, [eichel_koenig, gruen_seven, gruen_eight], context
    )

    assert result == eichel_koenig


def test_lead_call_sau_holder_runs_away_with_long_suit(
    eichel_sau, eichel_koenig, eichel_ten, eichel_seven, gruen_seven, sauspiel_trumps
):
    player_cards = [eichel_sau, eichel_koenig, eichel_ten, eichel_seven, gruen_seven]
    player = _FakePlayer(player_cards=player_cards)
    context = _context(
        trumps=sauspiel_trumps, is_active_team=True, call_sau=eichel_sau, tricks_remaining=8
    )

    result = choose_card_to_play(player, player_cards, context)

    # Davonlaufen: lead a non-Sau card of the called colour, keeping the
    # Sau itself hidden.
    assert result == eichel_seven


def test_lead_call_sau_holder_does_not_run_away_with_short_suit(
    eichel_sau, gruen_seven, gruen_eight, herz_seven, sauspiel_trumps
):
    player_cards = [eichel_sau, gruen_seven, gruen_eight, herz_seven]
    player = _FakePlayer(player_cards=player_cards)
    context = _context(
        trumps=sauspiel_trumps, is_active_team=True, call_sau=eichel_sau, tricks_remaining=2
    )

    result = choose_card_to_play(player, player_cards, context)

    assert result == gruen_seven


def test_lead_call_sau_holder_can_play_call_sau_when_no_trumps_left(
    eichel_sau, gruen_seven, gruen_eight, sauspiel_trumps
):
    player_cards = [eichel_sau, gruen_seven, gruen_eight]
    player = _FakePlayer(player_cards=player_cards)
    context = _context(
        trumps=sauspiel_trumps, is_active_team=True, call_sau=eichel_sau, tricks_remaining=8
    )

    result = choose_card_to_play(player, player_cards, context)

    # Without any trumps left, the holder can no longer be put under
    # Sau-Zwang on a later trick - playing the call sau now is legit.
    assert result == eichel_sau


def test_lead_call_sau_holder_can_play_call_sau_when_opponents_void_of_trumps(
    eichel_sau,
    gruen_seven,
    gruen_eight,
    herz_seven,
    herz_ober,
    schellen_seven,
    schellen_eight,
    schellen_nine,
    sauspiel_trumps,
    player_1,
    player_2,
    player_3,
    player_4,
):
    player_cards = [eichel_sau, gruen_seven, gruen_eight, herz_seven]
    player = _FakePlayer(player_cards=player_cards)
    # player_2 led a trump and both opponents (player_3, player_4) followed
    # with non-trump cards - Trumpfzwang proves they're void of trumps.
    trick_history = [
        [
            (player_2, herz_ober),
            (player_3, schellen_seven),
            (player_4, schellen_eight),
            (player_1, schellen_nine),
        ]
    ]
    context = _context(
        trumps=sauspiel_trumps,
        is_active_team=True,
        call_sau=eichel_sau,
        tricks_remaining=2,
        opponents=[player_3, player_4],
        trick_history=trick_history,
    )

    result = choose_card_to_play(player, player_cards, context)

    assert result == eichel_sau


def test_lead_call_sau_holder_avoids_when_only_one_opponent_void_of_trumps(
    eichel_sau,
    gruen_seven,
    gruen_eight,
    herz_seven,
    herz_ober,
    herz_unter,
    schellen_seven,
    schellen_nine,
    sauspiel_trumps,
    player_1,
    player_2,
    player_3,
    player_4,
):
    player_cards = [eichel_sau, gruen_seven, gruen_eight, herz_seven]
    player = _FakePlayer(player_cards=player_cards)
    # player_4 followed the trump lead with a trump itself, so only
    # player_3 is proven void - not enough to relax the avoidance.
    trick_history = [
        [
            (player_2, herz_ober),
            (player_3, schellen_seven),
            (player_4, herz_unter),
            (player_1, schellen_nine),
        ]
    ]
    context = _context(
        trumps=sauspiel_trumps,
        is_active_team=True,
        call_sau=eichel_sau,
        tricks_remaining=2,
        opponents=[player_3, player_4],
        trick_history=trick_history,
    )

    result = choose_card_to_play(player, player_cards, context)

    assert result == gruen_seven


def test_lead_call_sau_holder_does_not_run_away_late_game(
    eichel_sau, eichel_koenig, eichel_ten, eichel_seven, gruen_seven, sauspiel_trumps
):
    player_cards = [eichel_sau, eichel_koenig, eichel_ten, eichel_seven, gruen_seven]
    player = _FakePlayer(player_cards=player_cards)
    context = _context(
        trumps=sauspiel_trumps, is_active_team=True, call_sau=eichel_sau, tricks_remaining=2
    )

    result = choose_card_to_play(player, player_cards, context)

    assert result == gruen_seven


# choose_card_to_play - following, teammate currently winning


def test_follow_does_not_overtake_winning_teammate(
    herz_ober, eichel_ober, eichel_seven, sauspiel_trumps
):
    player = _FakePlayer(player_cards=[eichel_ober, eichel_seven])
    context = _context(
        current_trick=[("teammate", herz_ober)],
        trumps=sauspiel_trumps,
        teammates=["teammate"],
    )

    result = choose_card_to_play(player, [eichel_ober, eichel_seven], context)

    assert result == eichel_seven


def test_follow_overtaking_teammates_trump_uses_smallest_sufficient_trump(
    schellen_unter, herz_unter, eichel_ober, sauspiel_trumps
):
    player = _FakePlayer(player_cards=[herz_unter, eichel_ober])
    context = _context(
        current_trick=[("teammate", schellen_unter)],
        trumps=sauspiel_trumps,
        teammates=["teammate"],
    )

    result = choose_card_to_play(player, [herz_unter, eichel_ober], context)

    # Teammate's trump already wins the trick. Forced to follow with a
    # trump, the smallest one that's still stronger than the teammate's
    # card (Herz Unter) is the first trump above Schellen Unter - playing
    # the strongest trump in hand (Eichel Ober) here wouldn't be ideal.
    assert result == herz_unter


def test_follow_extends_teammates_non_trump_lead_with_sau(
    gruen_koenig, gruen_sau, gruen_seven, sauspiel_trumps
):
    player = _FakePlayer(player_cards=[gruen_sau, gruen_seven])
    context = _context(
        current_trick=[("teammate", gruen_koenig)],
        trumps=sauspiel_trumps,
        teammates=["teammate"],
    )

    result = choose_card_to_play(player, [gruen_sau, gruen_seven], context)

    # Teammate's König already wins the trick, but a later opponent could
    # still overtake it with the Gruen Zehn. Playing the Sau locks in the
    # trick for the team and adds 11 points instead of 0.
    assert result == gruen_sau


def test_follow_schmiers_teammate_when_safe(
    eichel_ober, herz_sau, gruen_seven, sauspiel_trumps
):
    player = _FakePlayer(player_cards=[herz_sau, gruen_seven])
    context = _context(
        current_trick=[("teammate", eichel_ober)],
        trumps=sauspiel_trumps,
        teammates=["teammate"],
    )

    result = choose_card_to_play(player, [herz_sau, gruen_seven], context)

    assert result == herz_sau


def test_follow_holds_back_when_schmiering_is_risky(
    gruen_ober, herz_sau, gruen_seven, sauspiel_trumps
):
    player = _FakePlayer(player_cards=[herz_sau, gruen_seven])
    # Both opponents still have to act and could hold a higher trump.
    context = _context(
        current_trick=[("teammate", gruen_ober)],
        trumps=sauspiel_trumps,
        teammates=["teammate"],
        opponents=["opp1", "opp2"],
    )

    result = choose_card_to_play(player, [herz_sau, gruen_seven], context)

    assert result == gruen_seven


def test_follow_schmiers_when_last_to_act_even_if_risky(
    eichel_seven, schellen_eight, gruen_ober, herz_sau, gruen_seven, sauspiel_trumps
):
    player = _FakePlayer(player_cards=[herz_sau, gruen_seven])
    context = _context(
        current_trick=[
            ("opp1", eichel_seven),
            ("opp2", schellen_eight),
            ("teammate", gruen_ober),
        ],
        trumps=sauspiel_trumps,
        teammates=["teammate"],
    )

    result = choose_card_to_play(player, [herz_sau, gruen_seven], context)

    assert result == herz_sau


def test_follow_schmier_skips_unter_in_favour_of_lower_value_non_trump(
    eichel_ober, schellen_unter, gruen_seven, sauspiel_trumps
):
    player = _FakePlayer(player_cards=[schellen_unter, gruen_seven])
    context = _context(
        current_trick=[("teammate", eichel_ober)],
        trumps=sauspiel_trumps,
        teammates=["teammate"],
    )

    result = choose_card_to_play(player, [schellen_unter, gruen_seven], context)

    # Eichel Ober is unbeatable, so schmieren is safe - but Schellen Unter
    # is too valuable a trump to give away for its 2 points, even though
    # it's worth more than the 0-point Gruen Sieben.
    assert result == gruen_seven


def test_follow_schmier_falls_back_to_safe_low_card_when_only_trumps_legal(
    eichel_ober, schellen_unter, herz_unter, sauspiel_trumps
):
    player = _FakePlayer(player_cards=[schellen_unter, herz_unter])
    context = _context(
        current_trick=[("teammate", eichel_ober)],
        trumps=sauspiel_trumps,
        teammates=["teammate"],
    )

    result = choose_card_to_play(player, [schellen_unter, herz_unter], context)

    # Both legal cards are Unter - no non-trump-type card to schmier with,
    # so fall back to the cheapest trump.
    assert result == schellen_unter


def test_follow_trumps_in_when_call_sau_owner_will_be_forced(
    eichel_sau, eichel_seven, schellen_unter, gruen_seven, sauspiel_trumps
):
    player = _FakePlayer(player_cards=[schellen_unter, gruen_seven])
    context = _context(
        current_trick=[("teammate", eichel_seven)],
        trumps=sauspiel_trumps,
        call_sau=eichel_sau,
    )

    result = choose_card_to_play(player, [schellen_unter, gruen_seven], context)

    # Our team mate led a low Eichel, seeking the call sau. We're void of
    # Eichel ourselves but hold a trump - the call sau's holder is now
    # forced (Sau-Zwang) to play it into this trick, so trump in to claim
    # those 11 points instead of ducking with junk from another suit.
    assert result == schellen_unter


# choose_card_to_play - following, opponent (or unknown) currently winning


def test_follow_takes_high_value_trick_cheaply(
    herz_sau, herz_unter, gruen_seven, sauspiel_trumps
):
    player = _FakePlayer(player_cards=[herz_unter, gruen_seven])
    context = _context(current_trick=[("opponent", herz_sau)], trumps=sauspiel_trumps)

    result = choose_card_to_play(player, [herz_unter, gruen_seven], context)

    assert result == herz_unter


def test_follow_skips_low_value_trick_when_a_losing_card_is_available(
    gruen_eight, gruen_ober, gruen_seven, sauspiel_trumps
):
    player = _FakePlayer(player_cards=[gruen_ober, gruen_seven])
    context = _context(current_trick=[("opponent", gruen_eight)], trumps=sauspiel_trumps)

    result = choose_card_to_play(player, [gruen_ober, gruen_seven], context)

    assert result == gruen_seven


def test_follow_forced_to_win_low_value_trick_plays_cheapest_winner(
    gruen_eight, gruen_ober, eichel_ober, sauspiel_trumps
):
    player = _FakePlayer(player_cards=[gruen_ober, eichel_ober])
    context = _context(current_trick=[("opponent", gruen_eight)], trumps=sauspiel_trumps)

    result = choose_card_to_play(player, [gruen_ober, eichel_ober], context)

    assert result == gruen_ober


def test_follow_dumps_junk_when_cannot_win(
    eichel_ober, herz_sau, gruen_seven, sauspiel_trumps
):
    player = _FakePlayer(player_cards=[herz_sau, gruen_seven])
    context = _context(current_trick=[("opponent", eichel_ober)], trumps=sauspiel_trumps)

    result = choose_card_to_play(player, [herz_sau, gruen_seven], context)

    assert result == gruen_seven


def test_follow_last_to_act_does_not_spend_points_on_worthless_trick(
    gruen_seven, gruen_eight, gruen_nine, gruen_ober, schellen_seven, sauspiel_trumps
):
    player = _FakePlayer(player_cards=[gruen_ober, schellen_seven])
    context = _context(
        current_trick=[
            ("opp1", gruen_seven),
            ("opp2", gruen_eight),
            ("opp3", gruen_nine),
        ],
        trumps=sauspiel_trumps,
    )

    result = choose_card_to_play(player, [gruen_ober, schellen_seven], context)

    # Every card on the table is worth 0 points, so there's no must to win
    # it with the Gruen Ober - keep the trump and let the opponent have the
    # worthless trick.
    assert result == schellen_seven


def test_follow_last_to_act_takes_worthless_trick_with_a_zero_point_card(
    gruen_seven, gruen_eight, gruen_nine, schellen_seven, schellen_eight, sauspiel_trumps
):
    player = _FakePlayer(player_cards=[gruen_nine, schellen_eight])
    context = _context(
        current_trick=[
            ("opp1", gruen_seven),
            ("opp2", gruen_eight),
            ("opp3", schellen_seven),
        ],
        trumps=sauspiel_trumps,
    )

    result = choose_card_to_play(player, [gruen_nine, schellen_eight], context)

    # Taking a worthless trick with another worthless card is also fine.
    assert result == gruen_nine


# choose_card_to_play - Ramsch following


def test_follow_ramsch_ducks_when_possible(
    gruen_eight, gruen_ober, gruen_seven, sauspiel_trumps
):
    cpc = RamschCardPowerCalculator()
    player = _FakePlayer(player_cards=[gruen_ober, gruen_seven])
    context = _context(
        current_trick=[("p", gruen_eight)], trumps=sauspiel_trumps, cpc=cpc, is_ramsch=True
    )

    result = choose_card_to_play(player, [gruen_ober, gruen_seven], context)

    assert result == gruen_seven


def test_follow_ramsch_forced_win_minimises_points_with_most_dangerous_card(
    gruen_eight, gruen_ober, eichel_ober, sauspiel_trumps
):
    cpc = RamschCardPowerCalculator()
    player = _FakePlayer(player_cards=[gruen_ober, eichel_ober])
    context = _context(
        current_trick=[("p", gruen_eight)], trumps=sauspiel_trumps, cpc=cpc, is_ramsch=True
    )

    result = choose_card_to_play(player, [gruen_ober, eichel_ober], context)

    # Both Ober cost the same 3 points, but the Eichel Ober would win an
    # unwanted trick later anyway - shed it now while the trick is cheap.
    assert result == eichel_ober


# choose_card_to_play - Tout following


def test_follow_tout_must_win_with_cheapest_card(
    gruen_eight, gruen_ober, gruen_seven, sauspiel_trumps
):
    player = _FakePlayer(player_cards=[gruen_ober, gruen_seven])
    context = _context(
        current_trick=[("opponent", gruen_eight)], trumps=sauspiel_trumps, is_tout=True
    )

    result = choose_card_to_play(player, [gruen_ober, gruen_seven], context)

    assert result == gruen_ober


def test_follow_tout_does_not_waste_card_when_teammate_already_secured_trick(
    eichel_seven, schellen_eight, eichel_ober, herz_sau, gruen_seven, sauspiel_trumps
):
    player = _FakePlayer(player_cards=[herz_sau, gruen_seven])
    context = _context(
        current_trick=[
            ("opp1", eichel_seven),
            ("opp2", schellen_eight),
            ("teammate", eichel_ober),
        ],
        trumps=sauspiel_trumps,
        is_tout=True,
        teammates=["teammate"],
    )

    result = choose_card_to_play(player, [herz_sau, gruen_seven], context)

    assert result == gruen_seven


# _players_void_of_trumps


def test_players_void_of_trumps_combines_known_and_trumpfzwang(
    herz_ober, herz_unter, schellen_seven, sauspiel_trumps
):
    # "defender" failed to follow a trump lead (Trumpfzwang), "chooser" is
    # known trumpless from the start (Hochzeit swap); "follower" followed
    # with a trump and proves nothing.
    trick_history = [
        [
            ("leader", herz_ober),
            ("defender", schellen_seven),
            ("follower", herz_unter),
        ]
    ]
    context = _context(
        trumps=sauspiel_trumps,
        trick_history=trick_history,
        known_trumpless=("chooser",),
    )

    assert _players_void_of_trumps(context) == {"chooser", "defender"}


def test_players_void_of_trumps_ignores_non_trump_leads(
    eichel_ten, schellen_seven, sauspiel_trumps
):
    # Not following a non-trump lead proves nothing about trumps.
    trick_history = [[("leader", eichel_ten), ("other", schellen_seven)]]
    context = _context(trumps=sauspiel_trumps, trick_history=trick_history)

    assert _players_void_of_trumps(context) == set()


# Hochzeit: the chooser is publicly trumpless (known_trumpless)


def test_follow_schmiers_when_only_trumpless_chooser_still_to_act(
    eichel_sau, eichel_koenig, schellen_ten, schellen_seven, sauspiel_trumps
):
    # Hochzeit defender: my teammate's Eichel Sau is winning and the only
    # player still to act is the chooser, who everyone knows holds no
    # trumps - the trick cannot be lost, so feed it the Ten.
    player = _FakePlayer(player_cards=[schellen_ten, schellen_seven])
    context = _context(
        current_trick=[("teammate", eichel_sau), ("partner", eichel_koenig)],
        trumps=sauspiel_trumps,
        teammates=["teammate"],
        opponents=["partner", "chooser"],
        known_trumpless=("chooser",),
    )

    result = choose_card_to_play(player, [schellen_ten, schellen_seven], context)

    assert result == schellen_ten


def test_follow_holds_back_when_player_still_to_act_may_hold_trumps(
    eichel_sau, eichel_koenig, schellen_ten, schellen_seven, sauspiel_trumps
):
    # Same trick, but without the trumpless knowledge the chooser could
    # still trump the Sau away - don't feed points.
    player = _FakePlayer(player_cards=[schellen_ten, schellen_seven])
    context = _context(
        current_trick=[("teammate", eichel_sau), ("partner", eichel_koenig)],
        trumps=sauspiel_trumps,
        teammates=["teammate"],
        opponents=["partner", "chooser"],
    )

    result = choose_card_to_play(player, [schellen_ten, schellen_seven], context)

    assert result == schellen_seven


def test_lead_cashes_sure_winner_when_all_threats_trumpless(
    gruen_sau, gruen_seven, schellen_nine, herz_ober, eichel_koenig, sauspiel_trumps
):
    # Hochzeit defender: the chooser is publicly trumpless and the partner
    # was proven void of trumps by Trumpfzwang - nothing can trump the
    # Gruen Sau anymore, so cash it.
    player = _FakePlayer(player_cards=[gruen_sau, gruen_seven, schellen_nine])
    trick_history = [[("teammate", herz_ober), ("partner", eichel_koenig)]]
    context = _context(
        trumps=sauspiel_trumps,
        teammates=["teammate"],
        opponents=["partner", "chooser"],
        known_trumpless=("chooser",),
        trick_history=trick_history,
        tricks_remaining=3,
    )

    result = choose_card_to_play(
        player, [gruen_sau, gruen_seven, schellen_nine], context
    )

    assert result == gruen_sau


def test_lead_keeps_sau_back_when_a_threat_may_still_hold_trumps(
    gruen_sau, gruen_seven, schellen_nine, sauspiel_trumps
):
    # Without proof that both opponents are out of trumps, the late-game
    # Sau lead is too risky - fall back to a low card from the shortest
    # suit.
    player = _FakePlayer(player_cards=[gruen_sau, gruen_seven, schellen_nine])
    context = _context(
        trumps=sauspiel_trumps,
        teammates=["teammate"],
        opponents=["partner", "chooser"],
        known_trumpless=("chooser",),
        tricks_remaining=3,
    )

    result = choose_card_to_play(
        player, [gruen_sau, gruen_seven, schellen_nine], context
    )

    assert result == schellen_nine


def test_lead_claims_trick_with_trump_when_threats_trumpless(
    herz_ober, herz_seven, schellen_nine, gruen_ober, eichel_koenig, sauspiel_trumps
):
    # All threats proven trumpless: every trump is a sure winner, so claim
    # the trick with the most valuable one instead of leading the losing
    # Schellen Nine.
    player = _FakePlayer(player_cards=[herz_ober, herz_seven, schellen_nine])
    trick_history = [[("teammate", gruen_ober), ("partner", eichel_koenig)]]
    context = _context(
        trumps=sauspiel_trumps,
        teammates=["teammate"],
        opponents=["partner", "chooser"],
        known_trumpless=("chooser",),
        trick_history=trick_history,
        tricks_remaining=3,
    )

    result = choose_card_to_play(
        player, [herz_ober, herz_seven, schellen_nine], context
    )

    assert result == herz_ober


# Ramsch: dumping points and void-seeking


def test_follow_ramsch_dumps_highest_points_when_ducking(
    gruen_sau, gruen_ten, gruen_seven, sauspiel_trumps
):
    # The Gruen Sau already has the trick - both the Ten and the Seven
    # duck under it, so give the winner the 10 points instead of 0.
    cpc = RamschCardPowerCalculator()
    player = _FakePlayer(player_cards=[gruen_ten, gruen_seven])
    context = _context(
        current_trick=[("p", gruen_sau)], trumps=sauspiel_trumps, cpc=cpc, is_ramsch=True
    )

    result = choose_card_to_play(player, [gruen_ten, gruen_seven], context)

    assert result == gruen_ten


def test_follow_ramsch_dumps_dangerous_trump_on_equal_points(
    eichel_ober, herz_ten, eichel_ten, eichel_seven, sauspiel_trumps
):
    # Trump was led and a higher trump is winning - both Tens lose and
    # cost 10 points either way, but the Herz Ten is itself a trump that
    # could win an unwanted trick later. Shed it first.
    cpc = RamschCardPowerCalculator()
    player = _FakePlayer(player_cards=[herz_ten, eichel_ten, eichel_seven])
    context = _context(
        current_trick=[("p", eichel_ober)],
        trumps=sauspiel_trumps,
        cpc=cpc,
        is_ramsch=True,
    )

    result = choose_card_to_play(player, [herz_ten, eichel_ten], context)

    assert result == herz_ten


def test_lead_ramsch_prefers_shortest_suit_on_equal_points(
    eichel_seven, eichel_eight, eichel_nine, schellen_eight, sauspiel_trumps
):
    # All candidates are worth 0 points - lead the blanc Schellen to void
    # the suit and open a slot for dumping points later.
    cpc = RamschCardPowerCalculator()
    hand = [eichel_seven, eichel_eight, eichel_nine, schellen_eight]
    player = _FakePlayer(player_cards=hand)
    context = _context(trumps=sauspiel_trumps, cpc=cpc, is_ramsch=True)

    result = choose_card_to_play(player, hand, context)

    assert result == schellen_eight


# Tout: chooser must never be overtaken, defenders need only one trick


def test_follow_tout_chooser_plays_guaranteed_winner_over_cheapest(
    schellen_ober, herz_ober, eichel_ober, sauspiel_trumps
):
    # The cheap Herz Ober wins for now, but a defender behind could hold
    # the Gruen Ober - only the Eichel Ober keeps the Tout safe.
    player = _FakePlayer(player_cards=[herz_ober, eichel_ober])
    context = _context(
        current_trick=[("defender", schellen_ober)],
        trumps=sauspiel_trumps,
        is_tout=True,
        opponents=["defender", "d2", "d3"],
    )

    result = choose_card_to_play(player, [herz_ober, eichel_ober], context)

    assert result == eichel_ober


def test_follow_tout_chooser_plays_strongest_when_nothing_is_guaranteed(
    schellen_ober, herz_ober, gruen_ober, sauspiel_trumps
):
    # The unseen Eichel Ober beats everything in hand - the Gruen Ober is
    # still the best bet to stay ahead of the defenders.
    player = _FakePlayer(player_cards=[herz_ober, gruen_ober])
    context = _context(
        current_trick=[("defender", schellen_ober)],
        trumps=sauspiel_trumps,
        is_tout=True,
        opponents=["defender", "d2", "d3"],
    )

    result = choose_card_to_play(player, [herz_ober, gruen_ober], context)

    assert result == gruen_ober


def test_follow_tout_chooser_wins_cheaply_when_last_to_act(
    schellen_ober, gruen_seven, schellen_seven, herz_ober, eichel_ober, sauspiel_trumps
):
    player = _FakePlayer(player_cards=[herz_ober, eichel_ober])
    context = _context(
        current_trick=[
            ("d1", schellen_ober),
            ("d2", gruen_seven),
            ("d3", schellen_seven),
        ],
        trumps=sauspiel_trumps,
        is_tout=True,
        opponents=["d1", "d2", "d3"],
    )

    result = choose_card_to_play(player, [herz_ober, eichel_ober], context)

    assert result == herz_ober


def test_follow_tout_defender_saves_cards_once_teammate_beat_the_chooser(
    herz_ober, gruen_ober, eichel_ober, schellen_seven, sauspiel_trumps
):
    # The teammate's Gruen Ober already beat the chooser's Herz Ober - the
    # defense has won the game, don't burn the Eichel Ober on top.
    player = _FakePlayer(player_cards=[eichel_ober, schellen_seven])
    context = _context(
        current_trick=[("chooser", herz_ober), ("teammate", gruen_ober)],
        trumps=sauspiel_trumps,
        is_tout=True,
        teammates=["teammate", "d3"],
        opponents=["chooser"],
    )

    result = choose_card_to_play(player, [eichel_ober, schellen_seven], context)

    assert result == schellen_seven


def test_follow_tout_defender_commits_guaranteed_winner_before_chooser_acts(
    schellen_ober, herz_ober, eichel_ober, sauspiel_trumps
):
    # The chooser still has to act: the cheap Herz Ober could be overtaken,
    # but the Eichel Ober wins the trick - and the game - for sure.
    player = _FakePlayer(player_cards=[herz_ober, eichel_ober])
    context = _context(
        current_trick=[("teammate", schellen_ober)],
        trumps=sauspiel_trumps,
        is_tout=True,
        teammates=["teammate", "d3"],
        opponents=["chooser"],
    )

    result = choose_card_to_play(player, [herz_ober, eichel_ober], context)

    assert result == eichel_ober


def test_follow_tout_defender_beats_chooser_cheaply_when_chooser_acted(
    herz_ober, gruen_ober, eichel_ober, sauspiel_trumps
):
    # The chooser's Herz Ober is winning - any winner defeats the Tout, so
    # the cheaper Gruen Ober does the job.
    player = _FakePlayer(player_cards=[gruen_ober, eichel_ober])
    context = _context(
        current_trick=[("chooser", herz_ober)],
        trumps=sauspiel_trumps,
        is_tout=True,
        teammates=["d2", "d3"],
        opponents=["chooser"],
    )

    result = choose_card_to_play(player, [gruen_ober, eichel_ober], context)

    assert result == gruen_ober


# Schmieren: feed the Ten before the Sau


def test_follow_schmier_feeds_ten_before_suit_sau(
    eichel_ober, schellen_ten, schellen_sau, sauspiel_trumps
):
    # The trick is secure - both Schellen cards would feed big points, but
    # the Sau is the boss of its suit and may still win a trick of its
    # own, so give the Ten.
    player = _FakePlayer(player_cards=[schellen_sau, schellen_ten])
    context = _context(
        current_trick=[("teammate", eichel_ober)],
        trumps=sauspiel_trumps,
        teammates=["teammate"],
    )

    result = choose_card_to_play(player, [schellen_sau, schellen_ten], context)

    assert result == schellen_ten


def test_follow_schmier_still_feeds_suit_sau_over_worthless_cards(
    eichel_ober, schellen_sau, gruen_seven, sauspiel_trumps
):
    player = _FakePlayer(player_cards=[schellen_sau, gruen_seven])
    context = _context(
        current_trick=[("teammate", eichel_ober)],
        trumps=sauspiel_trumps,
        teammates=["teammate"],
    )

    result = choose_card_to_play(player, [schellen_sau, gruen_seven], context)

    assert result == schellen_sau


# _players_void_of_suit


def test_players_void_of_suit_detects_discard_and_trumping(
    gruen_eight, schellen_seven, herz_unter, gruen_nine, sauspiel_trumps
):
    # On a Gruen lead, "discarder" threw off a Schellen and "trumper"
    # trumped in - both are proven void of Gruen. "follower" followed suit
    # and proves nothing.
    trick_history = [
        [
            ("leader", gruen_eight),
            ("discarder", schellen_seven),
            ("trumper", herz_unter),
            ("follower", gruen_nine),
        ]
    ]
    context = _context(trumps=sauspiel_trumps, trick_history=trick_history)

    assert _players_void_of_suit(context, Color.GRUEN) == {"discarder", "trumper"}
    assert _players_void_of_suit(context, Color.SCHELLEN) == set()


def test_players_void_of_suit_ignores_trump_leads(
    herz_ober, gruen_seven, sauspiel_trumps
):
    # Discarding a Gruen card on a trump lead proves nothing about Gruen.
    trick_history = [[("leader", herz_ober), ("other", gruen_seven)]]
    context = _context(trumps=sauspiel_trumps, trick_history=trick_history)

    assert _players_void_of_suit(context, Color.GRUEN) == set()


# Schmieren with suit-void knowledge


def test_follow_schmiers_when_remaining_opponent_void_of_suit_and_trumps(
    herz_ober,
    schellen_eight,
    gruen_eight,
    schellen_nine,
    gruen_koenig,
    gruen_seven,
    schellen_ten,
    eichel_seven,
    sauspiel_trumps,
):
    # Teammate's Gruen König is winning. The Gruen Sau and Ten are still
    # out, but the only player yet to act (opp2) was proven void of both
    # trumps and Gruen in earlier tricks - the König cannot be beaten.
    trick_history = [
        [("teammate", herz_ober), ("opp2", schellen_eight)],
        [("teammate", gruen_eight), ("opp2", schellen_nine)],
    ]
    player = _FakePlayer(player_cards=[schellen_ten, eichel_seven])
    context = _context(
        current_trick=[("teammate", gruen_koenig), ("opp1", gruen_seven)],
        trumps=sauspiel_trumps,
        teammates=["teammate"],
        opponents=["opp1", "opp2"],
        trick_history=trick_history,
    )

    result = choose_card_to_play(player, [schellen_ten, eichel_seven], context)

    assert result == schellen_ten


def test_follow_holds_back_when_remaining_opponent_may_hold_the_suit(
    herz_ober,
    schellen_eight,
    gruen_koenig,
    gruen_seven,
    schellen_ten,
    eichel_seven,
    sauspiel_trumps,
):
    # Same trick, but opp2 is only proven void of trumps - the unseen
    # Gruen Sau or Ten could still overtake the König.
    trick_history = [[("teammate", herz_ober), ("opp2", schellen_eight)]]
    player = _FakePlayer(player_cards=[schellen_ten, eichel_seven])
    context = _context(
        current_trick=[("teammate", gruen_koenig), ("opp1", gruen_seven)],
        trumps=sauspiel_trumps,
        teammates=["teammate"],
        opponents=["opp1", "opp2"],
        trick_history=trick_history,
    )

    result = choose_card_to_play(player, [schellen_ten, eichel_seven], context)

    assert result == eichel_seven


# Taking an opponent's trick with a card that cannot be overtaken


def test_follow_takes_fat_trick_with_secure_winner_over_cheapest(
    gruen_sau, herz_unter, eichel_ober, sauspiel_trumps
):
    # 11 points on the table: the cheap Herz Unter could be overtrumped by
    # whoever still has to act, donating its points on top - the Eichel
    # Ober takes the trick for sure.
    player = _FakePlayer(player_cards=[herz_unter, eichel_ober])
    context = _context(
        current_trick=[("opp1", gruen_sau)],
        trumps=sauspiel_trumps,
        teammates=["teammate"],
        opponents=["opp1", "opp2"],
    )

    result = choose_card_to_play(player, [herz_unter, eichel_ober], context)

    assert result == eichel_ober


def test_follow_takes_small_trick_with_cheapest_winner(
    gruen_koenig, herz_unter, eichel_ober, sauspiel_trumps
):
    # Only 4 points on the table - not worth committing the Eichel Ober,
    # gamble with the cheapest winner as before.
    player = _FakePlayer(player_cards=[herz_unter, eichel_ober])
    context = _context(
        current_trick=[("opp1", gruen_koenig)],
        trumps=sauspiel_trumps,
        teammates=["teammate"],
        opponents=["opp1", "opp2"],
    )

    result = choose_card_to_play(player, [herz_unter, eichel_ober], context)

    assert result == herz_unter


# Cashing sure winners with suit-void knowledge


def test_lead_cashes_ten_when_threats_void_of_trumps_and_suit(
    herz_ober,
    eichel_nine,
    eichel_eight,
    gruen_seven,
    schellen_eight,
    schellen_seven,
    gruen_ten,
    eichel_koenig,
    sauspiel_trumps,
):
    # Both threats failed to follow a trump lead and a Gruen lead. The
    # Gruen Sau is still out, but only the teammate can hold it - leading
    # the Gruen Ten keeps the trick in the team either way.
    trick_history = [
        [("teammate", herz_ober), ("partner", eichel_nine), ("chooser", eichel_eight)],
        [
            ("teammate", gruen_seven),
            ("partner", schellen_eight),
            ("chooser", schellen_seven),
        ],
    ]
    player = _FakePlayer(player_cards=[gruen_ten, eichel_koenig])
    context = _context(
        trumps=sauspiel_trumps,
        teammates=["teammate"],
        opponents=["partner", "chooser"],
        trick_history=trick_history,
        tricks_remaining=2,
    )

    result = choose_card_to_play(player, [gruen_ten, eichel_koenig], context)

    assert result == gruen_ten


# Lead: exploiting proven suit voids


def test_lead_avoids_suit_an_opponent_can_trump(
    gruen_seven, gruen_eight, schellen_seven, schellen_eight, eichel_seven, sauspiel_trumps
):
    # "opponent" discarded Eichel on a Gruen lead - void of Gruen but not
    # proven out of trumps. Leading Gruen would invite a trump stab, so
    # lead the longer but safe Schellen suit instead.
    player = _FakePlayer(player_cards=[gruen_seven, schellen_seven, schellen_eight])
    trick_history = [[("teammate", gruen_eight), ("opponent", eichel_seven)]]
    context = _context(
        trumps=sauspiel_trumps,
        teammates=["teammate"],
        opponents=["opponent"],
        trick_history=trick_history,
        tricks_remaining=4,
    )

    result = choose_card_to_play(
        player, [gruen_seven, schellen_seven, schellen_eight], context
    )

    assert result == schellen_seven


def test_lead_prefers_suit_a_teammate_can_trump(
    eichel_seven, eichel_eight, eichel_nine, gruen_seven, schellen_seven, sauspiel_trumps
):
    # "teammate" discarded Schellen on an Eichel lead - void of Eichel and
    # possibly still holding trumps. Lead Eichel so they can trump in,
    # even though Gruen is the shorter suit.
    player = _FakePlayer(player_cards=[eichel_seven, eichel_eight, gruen_seven])
    trick_history = [[("opponent", eichel_nine), ("teammate", schellen_seven)]]
    context = _context(
        trumps=sauspiel_trumps,
        teammates=["teammate"],
        opponents=["opponent"],
        trick_history=trick_history,
        tricks_remaining=4,
    )

    result = choose_card_to_play(
        player, [eichel_seven, eichel_eight, gruen_seven], context
    )

    assert result == eichel_seven


def test_lead_sau_skips_suit_an_opponent_can_trump(
    gruen_sau, schellen_sau, schellen_seven, gruen_eight, eichel_seven, sauspiel_trumps
):
    # Early Sau lead: Gruen is the shorter suit, but "opponent" is proven
    # void of Gruen and may still hold trumps - cash the Schellen Sau
    # instead of feeding the Gruen Sau to a trump.
    player = _FakePlayer(player_cards=[gruen_sau, schellen_sau, schellen_seven])
    trick_history = [[("teammate", gruen_eight), ("opponent", eichel_seven)]]
    context = _context(
        trumps=sauspiel_trumps,
        teammates=["teammate"],
        opponents=["opponent"],
        trick_history=trick_history,
        tricks_remaining=7,
    )

    result = choose_card_to_play(
        player, [gruen_sau, schellen_sau, schellen_seven], context
    )

    assert result == schellen_sau


def test_follow_schmier_feeds_non_trump_ten_before_trump_ten(
    eichel_ober, herz_ten, schellen_ten, sauspiel_trumps
):
    player = _FakePlayer(player_cards=[herz_ten, schellen_ten])
    context = _context(
        current_trick=[("teammate", eichel_ober)],
        trumps=sauspiel_trumps,
        teammates=["teammate"],
    )

    result = choose_card_to_play(player, [herz_ten, schellen_ten], context)

    # Both Tens are worth 10 points, but the Herz Ten is a trump that can
    # still win a trick later - feed the Schellen Ten instead.
    assert result == schellen_ten


# Follow: taking over a threatened teammate trick (Uebernehmen)


def test_follow_takes_over_threatened_fat_teammate_trick(
    gruen_sau, gruen_eight, schellen_eight, eichel_ober, schellen_seven, sauspiel_trumps
):
    # Teammate leads the Gruen Sau (11 points), but "opp2" was proven void
    # of Gruen earlier and may still hold trumps - ducking would gift the
    # trick to a trump stab. Take it over with the unbeatable Eichel Ober.
    player = _FakePlayer(player_cards=[eichel_ober, schellen_seven])
    trick_history = [[("teammate", gruen_eight), ("opp2", schellen_eight)]]
    context = _context(
        current_trick=[("teammate", gruen_sau)],
        trumps=sauspiel_trumps,
        teammates=["teammate"],
        opponents=["opp1", "opp2"],
        trick_history=trick_history,
    )

    result = choose_card_to_play(player, [eichel_ober, schellen_seven], context)

    assert result == eichel_ober


def test_follow_holds_suit_sau_back_when_a_threat_can_trump_it(
    gruen_koenig, gruen_sau, gruen_seven, gruen_eight, schellen_eight, sauspiel_trumps
):
    # Teammate's Gruen Koenig is winning and we hold the Gruen Sau - but
    # "opp2" is proven void of Gruen and may still hold trumps. Playing the
    # Sau would feed its 11 points to the trump; duck cheaply instead.
    player = _FakePlayer(player_cards=[gruen_sau, gruen_seven])
    trick_history = [[("teammate", gruen_eight), ("opp2", schellen_eight)]]
    context = _context(
        current_trick=[("teammate", gruen_koenig)],
        trumps=sauspiel_trumps,
        teammates=["teammate"],
        opponents=["opp1", "opp2"],
        trick_history=trick_history,
    )

    result = choose_card_to_play(player, [gruen_sau, gruen_seven], context)

    assert result == gruen_seven


def test_follow_still_secures_teammate_trick_with_suit_sau_without_proven_threat(
    gruen_koenig, gruen_sau, gruen_seven, sauspiel_trumps
):
    # Same spot without any proof that an opponent can trump: the Sau
    # secures the trick against higher Gruen cards and adds 11 points.
    player = _FakePlayer(player_cards=[gruen_sau, gruen_seven])
    context = _context(
        current_trick=[("teammate", gruen_koenig)],
        trumps=sauspiel_trumps,
        teammates=["teammate"],
        opponents=["opp1", "opp2"],
    )

    result = choose_card_to_play(player, [gruen_sau, gruen_seven], context)

    assert result == gruen_sau


def test_follow_discard_sheds_blanc_card_to_work_towards_void(
    herz_ober, eichel_eight, schellen_seven, schellen_eight, schellen_nine, sauspiel_trumps
):
    # Cannot win the trick and every discard is worth 0 points - shed the
    # blanc Eichel Eight to create a void instead of the lower-power
    # Schellen Seven from a three-card suit.
    player = _FakePlayer(
        player_cards=[eichel_eight, schellen_seven, schellen_eight, schellen_nine]
    )
    context = _context(
        current_trick=[("opp", herz_ober)],
        trumps=sauspiel_trumps,
        teammates=["teammate"],
        opponents=["opp"],
    )

    result = choose_card_to_play(
        player, [eichel_eight, schellen_seven, schellen_eight, schellen_nine], context
    )

    assert result == eichel_eight


def test_follow_does_not_trump_for_the_sau_after_run_away(
    eichel_sau,
    eichel_ten,
    eichel_nine,
    eichel_eight,
    eichel_seven,
    schellen_seven,
    schellen_unter,
    gruen_seven,
    sauspiel_trumps,
):
    player = _FakePlayer(player_cards=[schellen_unter, gruen_seven])
    # The owner already ran away: a completed Eichel-led trick without the
    # Sau falling. Sau-Zwang no longer binds, so trumping in to catch the
    # Sau would just waste a trump on a 0-point trick.
    run_away_trick = [
        ("owner", eichel_ten),
        ("a", eichel_eight),
        ("b", eichel_nine),
        ("c", schellen_seven),
    ]
    context = _context(
        current_trick=[("teammate", eichel_seven)],
        trumps=sauspiel_trumps,
        call_sau=eichel_sau,
        history=[card for _, card in run_away_trick],
        trick_history=[run_away_trick],
    )

    result = choose_card_to_play(player, [schellen_unter, gruen_seven], context)

    assert result == gruen_seven


def test_lead_skips_seeking_after_run_away(
    eichel_sau,
    eichel_ten,
    eichel_nine,
    eichel_eight,
    eichel_koenig,
    schellen_seven,
    schellen_eight,
    gruen_unter,
    sauspiel_trumps,
):
    player = _FakePlayer(
        player_cards=[eichel_ten, schellen_seven, schellen_eight, gruen_unter]
    )
    run_away_trick = [
        ("owner", eichel_koenig),
        ("a", eichel_eight),
        ("b", eichel_nine),
        ("c", schellen_eight),
    ]
    context = _context(
        trumps=sauspiel_trumps,
        is_active_team=False,
        call_sau=eichel_sau,
        history=[card for _, card in run_away_trick],
        trick_history=[run_away_trick],
    )

    result = choose_card_to_play(
        player, [eichel_ten, schellen_seven, schellen_eight, gruen_unter], context
    )

    # The Sau can no longer be forced out - seeking with the Ten would gift
    # 10 points; lead from the short Schellen suit instead.
    assert result == schellen_seven


def test_lead_tout_chooser_avoids_beatable_trump_when_higher_one_is_out(
    gruen_ober, eichel_sau, eichel_ten, sauspiel_trumps
):
    player = _FakePlayer(player_cards=[gruen_ober, eichel_sau, eichel_ten])
    context = _context(trumps=sauspiel_trumps, is_tout=True)

    result = choose_card_to_play(player, [gruen_ober, eichel_sau, eichel_ten], context)

    # The unseen Eichel Ober beats the Gruen Ober, so a trump lead loses
    # the Tout for sure (Trumpfzwang). The Eichel Sau only loses to a ruff.
    assert result == eichel_sau


def test_lead_tout_chooser_keeps_draining_with_boss_trump(
    eichel_ober, gruen_ober, eichel_sau, sauspiel_trumps
):
    player = _FakePlayer(player_cards=[eichel_ober, gruen_ober, eichel_sau])
    context = _context(trumps=sauspiel_trumps, is_tout=True)

    result = choose_card_to_play(player, [eichel_ober, gruen_ober, eichel_sau], context)

    assert result == eichel_ober


def test_follow_does_not_chase_the_sau_on_a_trump_lead_of_call_color(
    gruen_sau, gruen_ober, eichel_ober, schellen_unter, sauspiel_trumps
):
    player = _FakePlayer(player_cards=[eichel_ober, schellen_unter])
    # The teammate led the Gruen Ober - a trump that shares the call color
    # but does not force the Gruen Sau out. Overtaking the teammate's
    # near-boss trump for a 3-point trick would just burn the Eichel Ober.
    context = _context(
        current_trick=[("teammate", gruen_ober)],
        trumps=sauspiel_trumps,
        call_sau=gruen_sau,
        teammates=["teammate"],
    )

    result = choose_card_to_play(player, [eichel_ober, schellen_unter], context)

    assert result == schellen_unter


# playing to the score


def _won_trick(winner, *cards):
    """A finished trick led and won by ``winner`` with the first card."""

    others = [_FakePlayer([]) for _ in cards[1:]]
    return list(zip([winner, *others], cards))


def test_follow_brings_home_the_points_that_win_the_game(
    eichel_ober, gruen_ober, herz_ober, schellen_ober, gruen_sau, gruen_ten,
    schellen_sau, schellen_ten, gruen_koenig, herz_seven, herz_koenig, herz_nine,
    herz_eight, eichel_eight, eichel_seven, sauspiel_trumps,
):
    player = _FakePlayer([herz_nine, herz_koenig, eichel_eight])
    opponent = _FakePlayer([])
    others = [_FakePlayer([]), _FakePlayer([])]
    # Three points short of 61: the König brings them, the Nine does not.
    history = [
        _won_trick(player, eichel_ober, gruen_sau, gruen_ten, schellen_sau),
        _won_trick(player, gruen_ober, schellen_ten, herz_seven, gruen_koenig),
        _won_trick(player, herz_ober, eichel_seven, schellen_ober, eichel_eight),
    ]
    context = _context(
        current_trick=[
            (opponent, herz_eight), (others[0], herz_seven), (others[1], herz_seven),
        ],
        trumps=sauspiel_trumps,
        opponents=[opponent, *others],
        is_active_team=True,
        tricks_remaining=5,
        trick_history=history,
    )
    own_points = sum(card.card_type.points for t in history for _, card in t)
    assert own_points + herz_koenig.card_type.points >= 61 > own_points

    result = choose_card_to_play(player, [herz_nine, herz_koenig], context)

    assert result == herz_koenig


def _last_stand_context(opponent_cards, trick_card, sauspiel_trumps, is_solo_mode):
    opponent = _FakePlayer([])
    waiting = _FakePlayer([])
    return _context(
        current_trick=[(opponent, trick_card)],
        trumps=sauspiel_trumps,
        opponents=[opponent, waiting],
        is_active_team=True,
        is_solo_mode=is_solo_mode,
        tricks_remaining=5,
        trick_history=[
            _won_trick(opponent, *opponent_cards[:4]),
            _won_trick(opponent, *opponent_cards[4:]),
        ],
    )


def test_follow_makes_a_last_stand_only_in_solo_modes(
    eichel_ober, gruen_ober, gruen_sau, gruen_ten, schellen_sau, schellen_ten,
    schellen_koenig, eichel_koenig, eichel_seven, schellen_unter, eichel_unter,
    sauspiel_trumps,
):
    # 52 points gone; this trick would take the opponents past 60.
    taken = [
        eichel_ober, gruen_sau, gruen_ten, schellen_sau,
        gruen_ober, schellen_ten, eichel_seven, schellen_koenig,
    ]
    assert sum(card.card_type.points for card in taken) == 52
    player = _FakePlayer([schellen_unter, eichel_unter, gruen_ten])
    legal = [schellen_unter, eichel_unter, gruen_ten]

    solo = _last_stand_context(taken, eichel_koenig, sauspiel_trumps, True)
    team = _last_stand_context(taken, eichel_koenig, sauspiel_trumps, False)

    assert choose_card_to_play(player, legal, solo) == eichel_unter
    assert choose_card_to_play(player, legal, team) == schellen_unter


def test_follow_brings_a_full_trump_home_when_last_to_act(
    eichel_koenig, eichel_seven, eichel_eight, herz_seven, herz_ten, sauspiel_trumps
):
    player = _FakePlayer([herz_seven, herz_ten])
    others = [_FakePlayer([]) for _ in range(3)]
    context = _context(
        current_trick=list(zip(others, [eichel_koenig, eichel_seven, eichel_eight])),
        trumps=sauspiel_trumps,
        opponents=others,
    )

    assert choose_card_to_play(player, [herz_seven, herz_ten], context) == herz_ten


def test_follow_keeps_a_full_trump_while_somebody_may_overtrump(
    eichel_koenig, eichel_seven, herz_seven, herz_ten, sauspiel_trumps
):
    player = _FakePlayer([herz_seven, herz_ten])
    others = [_FakePlayer([]) for _ in range(3)]
    context = _context(
        current_trick=list(zip(others, [eichel_koenig, eichel_seven])),
        trumps=sauspiel_trumps,
        opponents=others,
    )

    assert choose_card_to_play(player, [herz_seven, herz_ten], context) == herz_seven


def _ramsch_history(leader, cards):
    return [_won_trick(leader, *cards[:4]), _won_trick(leader, *cards[4:])]


@pytest.fixture
def durchmarsch_cards(
    eichel_ober, gruen_ober, gruen_sau, gruen_ten, schellen_sau, schellen_ten,
    herz_sau, herz_koenig,
):
    cards = [
        eichel_ober, gruen_sau, gruen_ten, schellen_sau,
        gruen_ober, schellen_ten, herz_sau, herz_koenig,
    ]
    assert sum(card.card_type.points for card in cards) > 60
    return cards


def test_ramsch_takes_a_trick_away_from_a_durchmarsch(
    durchmarsch_cards, eichel_koenig, eichel_sau, eichel_seven, sauspiel_trumps
):
    runner = _FakePlayer([])
    player = _FakePlayer([eichel_sau, eichel_seven])
    others = [_FakePlayer([]), _FakePlayer([])]
    context = _context(
        current_trick=[(runner, eichel_koenig)],
        trumps=sauspiel_trumps,
        cpc=RamschCardPowerCalculator(),
        opponents=[runner, *others],
        is_ramsch=True,
        trick_history=_ramsch_history(runner, durchmarsch_cards),
    )

    legal = [eichel_sau, eichel_seven]
    assert choose_card_to_play(player, legal, context) == eichel_sau


def test_ramsch_does_not_feed_a_durchmarsch(
    durchmarsch_cards, eichel_sau, eichel_ten, eichel_seven, sauspiel_trumps
):
    runner = _FakePlayer([])
    player = _FakePlayer([eichel_ten, eichel_seven])
    others = [_FakePlayer([]), _FakePlayer([])]
    context = _context(
        current_trick=[(runner, eichel_sau)],
        trumps=sauspiel_trumps,
        cpc=RamschCardPowerCalculator(),
        opponents=[runner, *others],
        is_ramsch=True,
        trick_history=_ramsch_history(runner, durchmarsch_cards),
    )

    legal = [eichel_ten, eichel_seven]
    assert choose_card_to_play(player, legal, context) == eichel_seven


def test_ramsch_runs_through_once_losing_is_otherwise_certain(
    durchmarsch_cards, herz_ober, eichel_seven, eichel_koenig, eichel_sau,
    sauspiel_trumps,
):
    player = _FakePlayer([herz_ober, eichel_seven])
    others = [_FakePlayer([]) for _ in range(3)]
    history = _ramsch_history(player, durchmarsch_cards)
    lead = _context(
        trumps=sauspiel_trumps, cpc=RamschCardPowerCalculator(), opponents=others,
        is_ramsch=True, trick_history=history,
    )
    follow = _context(
        current_trick=[(others[0], eichel_koenig)],
        trumps=sauspiel_trumps, cpc=RamschCardPowerCalculator(), opponents=others,
        is_ramsch=True, trick_history=history,
    )

    assert choose_card_to_play(player, [herz_ober, eichel_seven], lead) == herz_ober
    player.player_cards = [eichel_sau, eichel_seven]
    assert (
        choose_card_to_play(player, [eichel_sau, eichel_seven], follow) == eichel_sau
    )


@pytest.mark.parametrize("winner_is", ["unknown", "teammate"])
def test_last_to_act_brings_a_full_trick_home_unless_the_partner_has_it(
    schellen_sau, schellen_nine, schellen_koenig, herz_ten, herz_seven, gruen_eight,
    eichel_sau, sauspiel_trumps, winner_is,
):
    leader, second, winner = (_FakePlayer([]) for _ in range(3))
    is_unknown = winner_is == "unknown"
    hand = [herz_ten, herz_seven, gruen_eight]
    context = _context(
        current_trick=[
            (leader, schellen_nine), (second, schellen_koenig), (winner, schellen_sau)
        ],
        trumps=sauspiel_trumps,
        call_sau=eichel_sau,
        opponents=[leader],
        unknown=[second, winner] if is_unknown else [],
        teammates=[] if is_unknown else [second, winner],
        tricks_remaining=3,
    )

    assert (_bring_home(hand, context) == herz_ten) == is_unknown
    if not is_unknown:
        assert _bring_home(hand, context) is None
