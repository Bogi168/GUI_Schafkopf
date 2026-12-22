import random
from dataclasses import replace
from functools import cache, partial

import pytest

from benchmarks.bot_duel import Brain, play_deal
from card_classes.CardPowerCalculator import SauspielCardPowerCalculator
from game_classes.game_modes.Sauspiel import Sauspiel
from player_classes import game_evaluation, lookahead
from player_classes.card_play_strategy import choose_card_to_play
from player_classes.hand_simulation import FULL_DECK, HandState, card_id
from player_classes.lookahead import PublicView, think_ahead
from tests.test_game_choice import _cards

_MODES = ["Sauspiel", "Hochzeit", "Solo", "Wenz", "Ramsch"]


def _first_legal(player, legal_cards, context):
    return legal_cards[0]


@cache
def _deals(mode, amount):
    """The first ``amount`` deals the bots play as ``mode``."""

    seeds = (
        seed
        for seed in range(5000)
        if play_deal(seed, [Brain(_first_legal)] * 4, only_mode=mode) is not None
    )
    return [next(seeds) for _ in range(amount)]


def _others(context):
    knowledge = context.team_knowledge
    return knowledge.teammates + knowledge.opponents + knowledge.unknown


@pytest.fixture(autouse=True)
def quick_thinking(monkeypatch):
    monkeypatch.setattr(lookahead, "_IMAGINED_HANDS", 10)
    monkeypatch.setattr(game_evaluation, "_IMAGINED_DEALS", 10)


@pytest.mark.parametrize("mode", _MODES)
def test_swapping_hidden_cards_never_changes_a_decision(mode):
    def strategy(player, legal_cards, context):
        before = random.getstate()
        decision = choose_card_to_play(player, legal_cards, context)
        after = random.getstate()

        others = _others(context)
        real_hands = [other.player_cards for other in others]
        hidden = [card for hand in real_hands for card in hand]
        random.shuffle(hidden)
        for other, hand in zip(others, real_hands):
            other.player_cards = [hidden.pop() for _ in hand]
        random.setstate(before)
        assert choose_card_to_play(player, legal_cards, context) == decision
        for other, hand in zip(others, real_hands):
            other.player_cards = hand
        random.setstate(after)
        return decision

    for seed in _deals(mode, 3):
        assert play_deal(seed, [Brain(strategy)] * 4).mode == mode


@pytest.mark.parametrize("mode", _MODES)
def test_imagined_hands_fit_what_is_known_and_allow_the_truth(mode):
    def strategy(player, legal_cards, context):
        view = PublicView(player, context)
        suit = view.rules.suit
        for seat, other in enumerate(context.table_order):
            assert len(other.player_cards) == view.hand_sizes[seat]
            if other is player:
                continue
            real_hand = [card_id(card) for card in other.player_cards]
            assert not view.void_suits[seat] & {suit[card] for card in real_hand}
            if view.owner_chances and view.rules.call_sau in real_hand:
                assert view.owner_chances[seat] > 0

        imagined = [view.imagine_hand() for _ in range(10)]
        for hand in filter(None, imagined):
            assert hand.hands[view.seat] == view.hand
            assert [len(cards) for cards in hand.hands] == view.hand_sizes
            hidden = [
                card
                for seat, cards in enumerate(hand.hands)
                if seat != view.seat
                for card in cards
            ]
            assert sorted(hidden) == view.unseen
            for seat, cards in enumerate(hand.hands):
                if seat != view.seat:
                    assert not view.void_suits[seat] & {suit[c] for c in cards}
        return random.choice(legal_cards)

    for seed in _deals(mode, 8):
        play_deal(seed, [Brain(strategy)] * 4)


def _first_decision(mode, position=0):
    """What the player at ``position`` gets to decide on in the first trick."""

    decisions = []

    def strategy(player, legal_cards, context):
        decisions.append((player, list(player.player_cards), legal_cards, context))
        return legal_cards[0]

    play_deal(_deals(mode, 1)[0], [Brain(strategy)] * 4)
    player, hand, legal_cards, context = decisions[position]
    player.player_cards = hand
    return player, legal_cards, context


def _with_results(monkeypatch, results_by_card):
    """Lets every imagined hand end with the given result per first card."""

    monkeypatch.setattr(
        lookahead, "play_out", lambda rules, state, card: next(results_by_card[card])
    )
    monkeypatch.setattr(lookahead, "_result", lambda view, final, context: final)
    monkeypatch.setattr(
        lookahead, "_distinct_cards", lambda view, cards: list(dict.fromkeys(cards))
    )


@pytest.mark.parametrize(
    "gains, overrules",
    [
        ([10.0] * 10, True),
        ([0.5] * 10, False),  # better, but hardly
        ([60.0, -50.0] * 5, False),  # better on average, but likely by chance
        ([-10.0] * 10, False),
    ],
)
def test_only_a_clear_advantage_overrules_the_rules(monkeypatch, gains, overrules):
    player, legal_cards, context = _first_decision("Sauspiel")
    rule_card, other, *rest = legal_cards
    results = {card_id(card): iter([0.0] * 10) for card in [rule_card, *rest]}
    results[card_id(other)] = iter(gains)
    _with_results(monkeypatch, results)

    decision = think_ahead(player, legal_cards, rule_card, context)

    assert decision == (other if overrules else rule_card)


def test_tout_is_left_to_the_rules():
    player, legal_cards, context = _first_decision("Solo")
    object.__setattr__(context, "is_tout", True)

    assert think_ahead(player, legal_cards, legal_cards[0], context) is legal_cards[0]


def test_equally_good_cards_are_compared_once(
    herz_seven, herz_eight, herz_nine, herz_koenig, sauspiel_trumps
):
    class View:
        rules = lookahead.CardRules(
            sauspiel_trumps, SauspielCardPowerCalculator()
        )
        trick = []
        unseen = []

    seven, eight, nine, koenig = map(
        card_id, [herz_seven, herz_eight, herz_nine, herz_koenig]
    )

    assert lookahead._distinct_cards(View, [nine, seven, koenig]) == [nine, koenig]
    View.unseen = [eight]
    assert lookahead._distinct_cards(View, [nine, seven]) == [nine, seven]


def _card(name):
    return _cards(name)[0]


def _overrule_attempt(monkeypatch, hand, rule, other, gains=10.0, is_chooser=False, **changes):
    """What a player leads if ``other`` looks better than the ``rule`` card by
    ``gains`` in the imagined hands. EA is called."""

    player, _, context = _first_decision("Sauspiel")
    cards = _cards(hand)
    player.player_cards = cards
    context = replace(
        context,
        current_trick=[],
        trick_history=[],
        played_cards_history=[],
        tricks_remaining=8,
        call_sau=_card("EA"),
        doublers=None,
        game_chooser=next(
            other for other in context.table_order if (other is player) == is_chooser
        ),
        **changes,
    )
    gains = gains if isinstance(gains, list) else [gains] * 10
    results = {card_id(card): iter([0.0] * 10) for card in cards}
    results[card_id(_card(other))] = iter(gains)
    _with_results(monkeypatch, results)
    monkeypatch.setattr(
        lookahead, "_imagine_hands", lambda view: [HandState([], [], 0, 0)] * 10
    )
    return think_ahead(player, cards, _card(rule), context)


_WEAK = "GO HA HX E7 EX GA G8 S7"
_STRONG = "EO GO HO EU GU HA E7 S7"


@pytest.mark.parametrize(
    "for_chooser, hand, rule, other, allowed",
    [
        # Opponents of the chooser seek the callsau and leave the trumps alone,
        (False, _WEAK, "E7", "G8", False),
        (False, _WEAK, "E7", "EX", True),
        (False, _WEAK, "GA", "GO", False),
        (False, _WEAK, "GA", "S7", True),
        # unless they are clearly the strongest at the table.
        (False, _STRONG, "S7", "EO", True),
        # The chooser's side leads no full trump into the blue and doesn't
        # seek its own callsau.
        (True, _WEAK, "GO", "HA", False),
        (True, _WEAK, "GO", "E7", False),
        (True, _WEAK, "GO", "G8", True),
    ],
)
def test_some_lead_rules_always_hold(
    monkeypatch, for_chooser, hand, rule, other, allowed
):
    led = _overrule_attempt(
        monkeypatch, hand, rule, other, is_active_team=for_chooser
    )

    assert led == _card(other if allowed else rule)


def test_drawing_trumps_takes_more_to_be_overruled(monkeypatch):
    # 1.6 standard errors better.
    gains = [15.0, -5.0] * 5
    attempt = partial(_overrule_attempt, monkeypatch, _WEAK, gains=gains)

    assert attempt("GO", "G8", is_active_team=True) == _card("GO")
    assert attempt("GA", "G8", is_active_team=True) == _card("G8")


def test_an_opponent_who_does_not_seek_is_probably_void():
    player, _, context = _first_decision("Sauspiel", position=0)
    view = PublicView(player, context)
    opponent = 1
    view._clues = []
    view._unsought_leads = [(opponent, 0)]
    view.played = [[] for _ in range(4)]
    called = [
        card for card in range(32)
        if view.rules.suit[card] == view.rules.call_suit and card != view.rules.call_sau
    ]
    sides = [1, 0, 1, 0]
    void = HandState([[], [], [], []], sides, chooser_side=1, leader=0)
    holding = HandState([[], called[:1], [], []], sides, chooser_side=1, leader=0)
    # The callsau owner is not expected to seek.
    owner = HandState([[], called[:1], [], []], sides, chooser_side=0, leader=0)

    assert view.likelihood(void) == view.likelihood(owner) == 1
    assert view.likelihood(holding) < 0.5


@pytest.mark.parametrize("is_chooser, led", [(True, "GO"), (False, "GA")])
def test_the_chooser_starts_with_trumps(monkeypatch, is_chooser, led):
    """Only the partner may start with another Sau if it looks much better."""

    assert _overrule_attempt(
        monkeypatch, _WEAK, "GO", "GA", is_chooser=is_chooser, is_active_team=True
    ) == _card(led)


@pytest.mark.parametrize(
    "trick, gains, overrules",
    [
        # The last to act doesn't let a Sau go,
        ("S9 SA SK", 10.0, False),
        # with somebody still to act it takes a very good reason,
        ("S9 SA", [15.0, -5.0] * 5, False),
        ("S9 SA", 10.0, True),
        # and a thin trick is an ordinary decision.
        ("S9 SK S8", 10.0, True),
    ],
)
def test_a_full_card_is_not_let_go(monkeypatch, trick, gains, overrules):
    player, _, context = _first_decision("Sauspiel")
    hand = _cards("HX G8 G7")
    player.player_cards = hand
    others = [other for other in context.table_order if other is not player]
    played = _cards(trick)
    current_trick = list(zip(others, played))
    leaders = others[: len(played)]
    context = replace(
        context,
        current_trick=current_trick,
        table_order=[*leaders, player, *others[len(played):]],
        trick_history=[],
        played_cards_history=[],
        tricks_remaining=3,
        doublers=None,
    )
    gains = gains if isinstance(gains, list) else [gains] * 10
    _with_results(
        monkeypatch,
        {
            card_id(hand[0]): iter([0.0] * 10),
            card_id(hand[1]): iter(gains),
            card_id(hand[2]): iter([0.0] * 10),
        },
    )
    monkeypatch.setattr(
        lookahead, "_imagine_hands", lambda view: [HandState([], [], 0, 0)] * 10
    )

    decision = think_ahead(player, hand, hand[0], context)

    assert decision == hand[1 if overrules else 0]


def test_passing_says_nothing_about_players_who_may_not_choose_a_sauspiel():
    player, _, context = _first_decision("Sauspiel", position=0)
    chooser = max(context.table_order, key=lambda other: other.table_position)
    context = replace(context, game_chooser=chooser)

    def passing_clues():
        clues = PublicView(player, context)._clues
        return sum(clue is lookahead.passed_before_sauspiel for _, clue in clues)

    before = passing_clues()
    assert before > 0
    for other in context.table_order:
        other.barred_ranks = frozenset({Sauspiel.rank})
    assert passing_clues() == 0
