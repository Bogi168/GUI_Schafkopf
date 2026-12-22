"""Heuristics used by Bot players to decide which card to play."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import TYPE_CHECKING

from card_classes.Cards import Cards, Type
from player_classes.lookahead import dominates_trumps, think_ahead
from player_classes.partner_suspicion import with_suspected_teams
from player_classes.score_knowledge import (
    durchmarsch_candidate,
    points_per_player,
    score_seen_by,
)

if TYPE_CHECKING:
    from card_classes.Cards import Card, Color
    from card_classes.CardPowerCalculator import CardPowerCalculator
    from player_classes.Player import Player
    from player_classes.team_knowledge import TeamKnowledge


# A trick worth at least this many points is worth spending a trump on, even
# if it's not strictly necessary to win the game.
_HIGH_VALUE_THRESHOLD = 10

# Leading a Sau is only considered "safe" (unlikely that someone is already
# void in that suit) during the first two of the eight tricks.
_EARLY_GAME_TRICKS = 6

_FULL_DECK: list[Card] = Cards().full_deck


@dataclass(frozen=True)
class CardPlayContext:
    """Everything a Bot needs to know to make an informed card decision."""

    current_trick: list[tuple[Player, Card]]
    trumps: list[Card]
    card_power_calculator: CardPowerCalculator
    played_cards_history: list[Card]
    team_knowledge: TeamKnowledge
    is_ramsch: bool
    is_tout: bool
    is_active_team: bool
    is_solo_mode: bool
    call_sau: Card | None
    tricks_remaining: int
    trick_history: list[list[tuple[Player, Card]]]
    # Players publicly known to hold no trumps from the start of play -
    # currently only the Hochzeit chooser, who hands their single trump to
    # the partner in the swap.
    known_trumpless: list[Player]
    # Players who shot, and players of the active team who shot back. Both
    # announce publicly which side they are on.
    shooters: list[Player] = field(default_factory=list)
    retaliators: list[Player] = field(default_factory=list)
    # Everybody in playing order, starting with the leader of this trick.
    table_order: list[Player] = field(default_factory=list)
    # Who plays the game, and who doubled its value before (None: unknown).
    game_chooser: Player | None = None
    doublers: list[Player] | None = None
    # The agreed Ramsch limit as a multiple of the price before doubling
    # (None: unlimited, or no Ramsch).
    ramsch_limit_in_prices: float | None = None

    @property
    def plays_for_chooser(self) -> bool:
        """Whether the player is on the side that chose the game.

        Not the same as `is_active_team`: a shot that isn't answered makes
        the other side the active one, but the cards don't move with it.
        """

        if self.is_solo_mode:
            return not self.team_knowledge.teammates
        was_flipped = bool(self.shooters) and not self.retaliators
        return self.is_active_team != was_flipped

    @property
    def is_callsau_wanted(self) -> bool:
        """Whether the callsau can still be forced out by leading its colour."""

        return (
            self.call_sau is not None
            and self.call_sau not in self.played_cards_history
            and not _call_sau_ran_away(self)
        )


def _remaining_unseen_cards(
    own_hand: list[Card],
    played_cards_history: list[Card],
    current_trick_cards: list[Card],
) -> list[Card]:
    """Cards that aren't in ``own_hand`` and haven't been played yet -
    i.e. cards that could still be in another player's hand."""

    seen = own_hand + played_cards_history + current_trick_cards
    return [card for card in _FULL_DECK if card not in seen]


def _is_highest_remaining(
    card: Card,
    unseen_cards: list[Card],
    trumps: list[Card],
    card_power_calculator: CardPowerCalculator,
) -> bool:
    """Whether no card still possibly held by another player could beat
    ``card`` if it were played."""

    card_power = card_power_calculator.get_card_power(card)

    if card in trumps:
        return not any(
            card_power_calculator.get_card_power(unseen) > card_power
            for unseen in unseen_cards
            if unseen in trumps
        )

    if any(unseen in trumps for unseen in unseen_cards):
        return False

    return not any(
        unseen.card_color == card.card_color
        and card_power_calculator.get_card_power(unseen) > card_power
        for unseen in unseen_cards
    )


def _safe_low_card(
    cards: list[Card],
    trumps: list[Card],
    card_power_calculator: CardPowerCalculator,
    hand: list[Card] | None = None,
) -> Card:
    """The least valuable card to part with - prefers shedding non-trumps
    and, among those, the lowest-point card. When ``hand`` is given, point
    ties go to the card from the shortest suit, working towards a void
    that can later be trumped; the lowest-power card decides last."""

    non_trump = [card for card in cards if card not in trumps]
    pool = non_trump or cards

    def shed_priority(card: Card) -> tuple[int, int, int]:
        suit_length = (
            _non_trump_suit_count(hand, card.card_color, trumps)
            if hand is not None and card not in trumps
            else 0
        )
        return (
            card.card_type.points,
            suit_length,
            card_power_calculator.get_card_power(card),
        )

    return min(pool, key=shed_priority)


def _non_trump_suit_count(cards: list[Card], color: Color, trumps: list[Card]) -> int:
    return sum(1 for card in cards if card.card_color == color and card not in trumps)


def _avoid_call_sau_leads(
    cards: list[Card],
    call_sau: Card,
    player: Player,
    plays_for_chooser: bool,
    ran_away: bool = False,
) -> list[Card]:
    """Cards that don't risk exposing the call sau to a Sau-Zwang.

    The call sau holder should never volunteer the Sau itself as a lead,
    and the chooser shouldn't lead the called colour at all - either would
    force the Sau into play and let the opposing team trump it away if
    they're void. Once the owner has run away, the unplayed Sau is simply
    the boss of its suit in somebody else's hand - don't lead into it.
    """

    if call_sau in player.player_cards:
        return [card for card in cards if card != call_sau]
    if plays_for_chooser or ran_away:
        return [card for card in cards if card.card_color != call_sau.card_color]
    return cards


def _players_void_of_trumps(context: CardPlayContext) -> set[Player]:
    """Players that everyone at the table knows hold no trumps - either
    from the start (see CardPlayContext.known_trumpless) or proven during
    play by following a trump lead with a non-trump card (Trumpfzwang)."""

    void = set(context.known_trumpless)
    for trick in context.trick_history:
        if not trick or trick[0][1] not in context.trumps:
            continue
        for trick_player, card in trick[1:]:
            if card not in context.trumps:
                void.add(trick_player)
    return void


def _players_void_of_suit(context: CardPlayContext, color: Color) -> set[Player]:
    """Players proven void of the non-trump suit ``color`` by failing to
    follow a lead of that suit (Farbzwang) - whether they trumped in or
    discarded another suit."""

    void: set[Player] = set()
    for trick in context.trick_history:
        if not trick:
            continue
        lead_card = trick[0][1]
        if lead_card in context.trumps or lead_card.card_color != color:
            continue
        for trick_player, card in trick[1:]:
            if card in context.trumps or card.card_color != color:
                void.add(trick_player)
    return void


def _threat_can_trump_suit(context: CardPlayContext, color: Color) -> bool:
    """Whether an opponent (or a player of unknown allegiance) is proven
    void of the non-trump suit ``color`` without being proven void of
    trumps - leading that suit invites them to trump the trick away."""

    threats = context.team_knowledge.opponents + context.team_knowledge.unknown
    suit_void = _players_void_of_suit(context, color)
    trump_void = _players_void_of_trumps(context)
    return any(
        threat in suit_void and threat not in trump_void for threat in threats
    )


def _teammate_can_trump_suit(context: CardPlayContext, color: Color) -> bool:
    """Whether a known teammate is proven void of the non-trump suit
    ``color`` while possibly still holding trumps - leading that suit
    gives them the chance to trump in and win the trick."""

    suit_void = _players_void_of_suit(context, color)
    trump_void = _players_void_of_trumps(context)
    return any(
        teammate in suit_void and teammate not in trump_void
        for teammate in context.team_knowledge.teammates
    )


def _trick_secured(
    strongest: Card,
    yet_to_act: list[Player],
    unseen_cards: list[Card],
    context: CardPlayContext,
) -> bool:
    """Whether nobody in ``yet_to_act`` can beat ``strongest``.

    Combines the cards that are still unseen with what the players still
    to act are proven unable to hold: trump-void players (Trumpfzwang, or
    the trumpless Hochzeit chooser) cannot overtrump, and suit-void
    players (Farbzwang) cannot beat a suit card with a higher one.
    """

    trumps = context.trumps
    cpc = context.card_power_calculator
    card_power = cpc.get_card_power(strongest)
    void_of_trumps = _players_void_of_trumps(context)

    if strongest in trumps:
        higher_trump_unseen = any(
            unseen in trumps and cpc.get_card_power(unseen) > card_power
            for unseen in unseen_cards
        )
        return not higher_trump_unseen or all(
            player in void_of_trumps for player in yet_to_act
        )

    trump_unseen = any(unseen in trumps for unseen in unseen_cards)
    higher_suit_card_unseen = any(
        unseen not in trumps
        and unseen.card_color == strongest.card_color
        and cpc.get_card_power(unseen) > card_power
        for unseen in unseen_cards
    )
    void_of_suit = _players_void_of_suit(context, strongest.card_color)
    return all(
        (not trump_unseen or player in void_of_trumps)
        and (not higher_suit_card_unseen or player in void_of_suit)
        for player in yet_to_act
    )


def _call_sau_safe_to_reveal(player: Player, context: CardPlayContext) -> bool:
    """Whether the team that owns the call sau no longer needs to avoid
    leading/seeking it.

    Avoiding the call sau is mainly an early-game precaution against a
    Sau-Zwang trump-stab. It stops mattering once either:

    - the player has no trumps left themselves (so they can't be forced
      into a Sau-Zwang on a later trick anyway), or
    - the known opponents have already proven (by following a trump lead
      with non-trump cards - Trumpfzwang) that they're void of trumps and
      so can't trump the Sau away.
    """

    trumps = context.trumps
    if not any(card in trumps for card in player.player_cards):
        return True

    opponents = context.team_knowledge.opponents
    if not opponents:
        return False

    void_of_trumps = _players_void_of_trumps(context)
    return all(opponent in void_of_trumps for opponent in opponents)


def _call_sau_ran_away(context: CardPlayContext) -> bool:
    """Whether the call sau's holder is known to have run away (Davonlaufen).

    Sau-Zwang forces the Sau out of the owner whenever anybody else leads
    the called colour, so a completed trick led with a non-Sau card of that
    colour where the Sau did not fall can only have been led by the owner
    running away - which lifts the Sau obligations for the rest of the game.
    """

    call_sau = context.call_sau
    if call_sau is None:
        return False

    for trick in context.trick_history:
        if not trick:
            continue
        _, lead = trick[0]
        if (
            lead.card_color == call_sau.card_color
            and lead not in context.trumps
            and lead != call_sau
            and not any(card == call_sau for _, card in trick)
        ):
            return True

    return False


def _call_sau_owner_forced_this_trick(context: CardPlayContext, lead_card: Card) -> bool:
    """Whether Sau-Zwang guarantees the call sau's holder must still play it
    on this trick - someone other than the holder led the called colour."""

    call_sau = context.call_sau
    if call_sau is None or call_sau in context.played_cards_history:
        return False

    if _call_sau_ran_away(context):
        return False

    return (
        lead_card not in context.trumps
        and lead_card.card_color == call_sau.card_color
        and lead_card != call_sau
    )


def _known_points(context: CardPlayContext) -> dict[Player, int]:
    return points_per_player(
        trick_history=context.trick_history,
        trumps=context.trumps,
        card_power_calculator=context.card_power_calculator,
    )


def _choose_winner_by_score(
    player: Player,
    winning_cards: list[Card],
    losing_cards: list[Card],
    secure_winners: list[Card],
    trick_points: int,
    is_last_to_act: bool,
    context: CardPlayContext,
) -> Card | None:
    """The card to take an opponent's trick with when the score or a safe
    full trump calls for it, or None if the usual trick-by-trick rules
    should decide.

    Which rule applies in which mode was measured with
    benchmarks/bot_duel.py; the numbers below are cents per hand and seat.
    """

    power = context.card_power_calculator.get_card_power
    score = score_seen_by(
        player=player,
        points=_known_points(context),
        team_knowledge=context.team_knowledge,
        is_active_team=context.is_active_team,
    )

    # Heimspielen: bring in the points that decide the game.
    game_winners = [
        card
        for card in secure_winners
        if score.wins_with(trick_points + card.card_type.points)
    ]
    if game_winners:
        return min(game_winners, key=power)

    # Last stand: leaving this trick to the opponents loses the game, so
    # nothing is worth saving. Only helps where the sides are known from the
    # start and one player stands alone (Solo +0.3, Wenz +0.6 to +1.1); no
    # measurable effect in Sauspiel and Hochzeit.
    points_given_up = trick_points + min(
        (card.card_type.points for card in losing_cards), default=0
    )
    if context.is_solo_mode and score.loses_with(points_given_up):
        if secure_winners:
            return min(secure_winners, key=power)
        return max(winning_cards, key=power)

    # Heimstechen: as the last to act, bring a full trump home instead of
    # risking to lose it to a higher one later (Sauspiel about +0.1, Solo
    # +1.4 to +2.0, Hochzeit +1.7). Wenz has no such trumps, and cashing its suit
    # Tens and Saus the same way costs money (-0.9): there they are needed to
    # win tricks of their own.
    full_trumps = [
        card
        for card in winning_cards
        if card in context.trumps and card.card_type in (Type.SAU, Type.TEN)
    ]
    if is_last_to_act and full_trumps:
        return max(full_trumps, key=lambda card: card.card_type.points)

    return None


def _choose_durchmarsch_card(
    winning_cards: list[Card], legal_cards: list[Card], context: CardPlayContext
) -> Card:
    """Fights for a Ramsch trick a Durchmarsch depends on, or gives up as few
    points as possible."""

    power = context.card_power_calculator.get_card_power
    if winning_cards:
        return max(winning_cards, key=power)
    return min(legal_cards, key=lambda card: (card.card_type.points, power(card)))


def _bring_home(legal_cards: list[Card], context: CardPlayContext) -> Card | None:
    """The fullest Herz to trump a plain trick with as the last to act, if it
    holds a full card and may belong to an opponent.

    A mere suspicion that the winner is our partner is no reason to let it go:
    the points of trick and Herz are ours either way.
    """

    trick = [card for _, card in context.current_trick]
    if (
        context.is_ramsch
        or context.is_tout
        or len(trick) < 3
        or trick[0] in context.trumps
        or sum(card.card_type.points for card in trick) < _HIGH_VALUE_THRESHOLD
    ):
        return None
    strongest_of = context.card_power_calculator.get_strongest_played_card
    strongest = strongest_of(played_cards=trick, trumps=context.trumps)
    winner = context.current_trick[trick.index(strongest)][0]
    if winner not in context.team_knowledge.unknown:
        return None
    herz_winners = [
        card
        for card in legal_cards
        if card in context.trumps
        and card.card_type not in (Type.OBER, Type.UNTER)
        and strongest_of(played_cards=[*trick, card], trumps=context.trumps) == card
    ]
    return max(herz_winners, key=lambda card: card.card_type.points, default=None)


def choose_card_to_play(
    player: Player, legal_cards: list[Card], context: CardPlayContext
) -> Card:
    """Picks the card a Bot should play, given everything it knows."""

    if len(legal_cards) == 1:
        return legal_cards[0]

    suspected = with_suspected_teams(player, context)
    choose_by_rules = (
        _choose_follow_card if context.current_trick else _choose_lead_card
    )
    rule_card = _bring_home(legal_cards, context) or choose_by_rules(
        player=player, legal_cards=legal_cards, context=suspected
    )
    return think_ahead(player, legal_cards, rule_card, context)


def _choose_lead_card(
    player: Player, legal_cards: list[Card], context: CardPlayContext
) -> Card:
    cpc = context.card_power_calculator
    trumps = context.trumps

    if context.is_ramsch:
        if durchmarsch_candidate(_known_points(context)) == player:
            # Ordinary Ramsch play would lose for certain: try to run through.
            return max(legal_cards, key=cpc.get_card_power)
        non_trump = [card for card in legal_cards if card not in trumps]
        if non_trump:
            # Low points first; on ties prefer the shortest suit to work
            # towards a void for dumping points later.
            return min(
                non_trump,
                key=lambda card: (
                    card.card_type.points,
                    _non_trump_suit_count(player.player_cards, card.card_color, trumps),
                    cpc.get_card_power(card),
                ),
            )
        return min(
            legal_cards,
            key=lambda card: (card.card_type.points, cpc.get_card_power(card)),
        )

    if context.is_tout and not context.team_knowledge.teammates:
        # The Tout chooser has no margin for error. Drain trumps while our
        # top trump is unbeatable; once a higher trump is outstanding, a
        # trump lead is a guaranteed loss against a rational defender
        # (Trumpfzwang lets them take it), so switch to suit tops that lose
        # only to a ruff - from the shortest suit, where the opponents hold
        # the most cards and are least likely to be void.
        tout_unseen = _remaining_unseen_cards(
            own_hand=player.player_cards,
            played_cards_history=context.played_cards_history,
            current_trick_cards=[],
        )
        guaranteed_tout_trumps = [
            card
            for card in legal_cards
            if card in trumps
            and _is_highest_remaining(card, tout_unseen, trumps, cpc)
        ]
        if guaranteed_tout_trumps:
            return max(guaranteed_tout_trumps, key=cpc.get_card_power)
        suit_bosses = [
            card
            for card in legal_cards
            if card not in trumps
            and not any(
                unseen.card_color == card.card_color
                and unseen not in trumps
                and cpc.get_card_power(unseen) > cpc.get_card_power(card)
                for unseen in tout_unseen
            )
        ]
        if suit_bosses:
            return min(
                suit_bosses,
                key=lambda card: _non_trump_suit_count(
                    player.player_cards, card.card_color, trumps
                ),
            )
        return max(legal_cards, key=cpc.get_card_power)

    call_sau = context.call_sau
    call_sau_in_play = (
        call_sau is not None and call_sau not in context.played_cards_history
    )
    if call_sau_in_play:
        if call_sau in player.player_cards:
            if (
                context.tricks_remaining >= _EARLY_GAME_TRICKS
                and _non_trump_suit_count(player.player_cards, call_sau.card_color, trumps)
                >= 4
            ):
                # Davonlaufen: our suit in the called colour is long enough
                # that we can lead a non-Sau card of it without giving the
                # Sau itself away - keep it hidden until it's safer to play.
                run_away_candidates = [
                    card
                    for card in legal_cards
                    if card.card_color == call_sau.card_color
                    and card not in trumps
                    and card != call_sau
                ]
                if run_away_candidates:
                    return min(
                        run_away_candidates,
                        key=lambda card: (card.card_type.points, cpc.get_card_power(card)),
                    )
        elif not context.plays_for_chooser and context.is_callsau_wanted:
            # Seeking: lead a low card of the called colour, hoping our
            # still-unknown partner is void and can trump the Sau away.
            # Pointless once the owner has run away - the Sau can no
            # longer be forced out.
            seek_candidates = [
                card
                for card in legal_cards
                if card.card_color == call_sau.card_color and card not in trumps
            ]
            if seek_candidates:
                return min(
                    seek_candidates,
                    key=lambda card: (card.card_type.points, cpc.get_card_power(card)),
                )

    unseen = _remaining_unseen_cards(
        own_hand=player.player_cards,
        played_cards_history=context.played_cards_history,
        current_trick_cards=[],
    )

    trump_legal = [card for card in legal_cards if card in trumps]

    threats = context.team_knowledge.opponents + context.team_knowledge.unknown
    if threats and all(
        player in _players_void_of_trumps(context) for player in threats
    ):
        # Every possible opponent is known to hold no trumps (the Hochzeit
        # chooser after the swap, or proven via Trumpfzwang) - any trump,
        # and any card no opponent can beat with a higher suit card, can
        # only be overtaken by a teammate. Cash the most valuable sure
        # winner (the weakest one on equal points).
        sure_winners = [
            card
            for card in legal_cards
            if _trick_secured(card, threats, unseen, context)
        ]
        if sure_winners:
            return max(
                sure_winners,
                key=lambda card: (card.card_type.points, -cpc.get_card_power(card)),
            )

    guaranteed_trumps = [
        card for card in trump_legal if _is_highest_remaining(card, unseen, trumps, cpc)
    ]
    is_early = context.tricks_remaining >= _EARLY_GAME_TRICKS
    if guaranteed_trumps and (
        context.plays_for_chooser
        or not is_early
        or dominates_trumps(
            [cpc.get_card_power(c) for c in player.player_cards if c in trumps],
            [cpc.get_card_power(c) for c in unseen if c in trumps],
        )
    ):
        # Drain the opponents' trumps with a card nobody can beat. Early on
        # that would only do the chooser's side a favour, unless we are
        # clearly the strongest at the table.
        return max(guaranteed_trumps, key=cpc.get_card_power)

    if context.plays_for_chooser and trump_legal and is_early:
        # As the side likely holding the trump majority, lead trumps early
        # ("Trumpf ziehen") to draw out the opponents' trumps while we're
        # still strong. Later in the game the other rules below take over.
        return max(trump_legal, key=cpc.get_card_power)

    non_trump_legal = [card for card in legal_cards if card not in trumps]
    if call_sau_in_play and not _call_sau_safe_to_reveal(player, context):
        filtered = _avoid_call_sau_leads(
            non_trump_legal,
            call_sau,
            player,
            context.plays_for_chooser,
            ran_away=_call_sau_ran_away(context),
        )
        if filtered:
            non_trump_legal = filtered

    if non_trump_legal:
        aces = [card for card in non_trump_legal if card.card_type == Type.SAU]
        if aces and context.tricks_remaining >= _EARLY_GAME_TRICKS:
            safe_aces = [
                ace
                for ace in aces
                if not _threat_can_trump_suit(context, ace.card_color)
            ]
            if safe_aces:
                # Early on, a Sau is unlikely to be trumped and is the
                # highest card of its suit - lead the one from our shortest
                # suit (skipping suits an opponent is proven able to trump).
                return min(
                    safe_aces,
                    key=lambda card: _non_trump_suit_count(
                        player.player_cards, card.card_color, trumps
                    ),
                )

        suit_counts = {
            color: _non_trump_suit_count(player.player_cards, color, trumps)
            for color in {card.card_color for card in non_trump_legal}
        }

        def lead_suit_priority(color: Color) -> tuple[bool, bool, int]:
            # Suits an opponent can trump away come last; suits a teammate
            # can trump in on come first; otherwise prefer the shortest
            # suit to work towards a void.
            return (
                _threat_can_trump_suit(context, color),
                not _teammate_can_trump_suit(context, color),
                suit_counts[color],
            )

        best_suit = min(suit_counts, key=lead_suit_priority)
        candidates = [card for card in non_trump_legal if card.card_color == best_suit]
        return min(
            candidates,
            key=lambda card: (card.card_type.points, cpc.get_card_power(card)),
        )

    return min(
        legal_cards, key=lambda card: (card.card_type.points, cpc.get_card_power(card))
    )


def _choose_follow_card(
    player: Player, legal_cards: list[Card], context: CardPlayContext
) -> Card:
    cpc = context.card_power_calculator
    trumps = context.trumps
    current_trick = context.current_trick

    cards_so_far = [card for _, card in current_trick]
    players_so_far = [trick_player for trick_player, _ in current_trick]

    strongest = cpc.get_strongest_played_card(played_cards=cards_so_far, trumps=trumps)
    winner_player = players_so_far[cards_so_far.index(strongest)]
    trick_points_so_far = sum(card.card_type.points for card in cards_so_far)
    is_last_to_act = len(current_trick) == 3

    winning_cards = [
        card
        for card in legal_cards
        if cpc.get_strongest_played_card(played_cards=cards_so_far + [card], trumps=trumps)
        == card
    ]
    losing_cards = [card for card in legal_cards if card not in winning_cards]

    unseen = _remaining_unseen_cards(
        own_hand=player.player_cards,
        played_cards_history=context.played_cards_history,
        current_trick_cards=cards_so_far,
    )
    team_knowledge = context.team_knowledge
    yet_to_act = [
        other
        for other in (
            team_knowledge.teammates + team_knowledge.opponents + team_knowledge.unknown
        )
        if other not in players_so_far
    ]

    if _call_sau_owner_forced_this_trick(context, current_trick[0][1]):
        call_sau = context.call_sau
        has_called_suit = any(
            card.card_color == call_sau.card_color and card not in trumps
            for card in player.player_cards
        )
        trump_winners = [card for card in winning_cards if card in trumps]
        if not has_called_suit and trump_winners:
            # The call sau's holder is forced to play it into this trick
            # (Sau-Zwang) - we can't follow suit, so trump in now to claim
            # those 11 points even though we can't be sure of overtaking
            # whoever else still has to act.
            return min(trump_winners, key=cpc.get_card_power)

    is_teammate_winning = winner_player in context.team_knowledge.teammates

    if context.is_tout:
        guaranteed_winners = [
            card
            for card in winning_cards
            if _is_highest_remaining(card, unseen, trumps, cpc)
        ]

        if not context.team_knowledge.teammates:
            # The Tout chooser must win every single trick - a cheap winner
            # that a later defender overtakes loses the whole game.
            if is_last_to_act and winning_cards:
                return min(winning_cards, key=cpc.get_card_power)
            if guaranteed_winners:
                return min(guaranteed_winners, key=cpc.get_card_power)
            if winning_cards:
                # Nothing is safe from being overtaken - the strongest card
                # is the best bet to stay ahead.
                return max(winning_cards, key=cpc.get_card_power)
            return _safe_low_card(legal_cards, trumps, cpc, hand=player.player_cards)

        # A defender only needs to win one trick to defeat the Tout.
        chooser_has_acted = any(
            trick_player in context.team_knowledge.opponents
            for trick_player in players_so_far
        )
        if chooser_has_acted and is_teammate_winning:
            # A teammate already beat the chooser - the trick (and with it
            # the game) belongs to the defense, don't waste anything.
            return _safe_low_card(legal_cards, trumps, cpc, hand=player.player_cards)
        if chooser_has_acted:
            if winning_cards:
                # Beating the chooser's card ends the Tout right here.
                return min(winning_cards, key=cpc.get_card_power)
            return _safe_low_card(legal_cards, trumps, cpc, hand=player.player_cards)
        # The chooser still has to act: commit a card nothing can beat if
        # we have one, otherwise raise the pressure cheaply.
        if guaranteed_winners:
            return min(guaranteed_winners, key=cpc.get_card_power)
        if winning_cards:
            return min(winning_cards, key=cpc.get_card_power)
        return _safe_low_card(legal_cards, trumps, cpc, hand=player.player_cards)

    if context.is_ramsch:
        candidate = durchmarsch_candidate(_known_points(context))
        if candidate is not None and (
            candidate in (player, winner_player) or candidate in yet_to_act
        ):
            # Either we need every trick for our own Durchmarsch, or this one
            # could go to somebody who does: now points are worth having.
            return _choose_durchmarsch_card(winning_cards, legal_cards, context)
        if losing_cards:
            # Ducking is final - a losing card can never end up taking the
            # trick - so dump the most points (and the most dangerous card
            # on ties) onto whoever wins it.
            return max(
                losing_cards,
                key=lambda card: (card.card_type.points, cpc.get_card_power(card)),
            )
        # Forced to take the trick - minimise the points taken, spending
        # the most dangerous card while doing so.
        return min(
            winning_cards,
            key=lambda card: (card.card_type.points, -cpc.get_card_power(card)),
        )

    if is_teammate_winning:
        if winning_cards:
            # Only opponents (or players of unknown allegiance) endanger a
            # teammate's trick - a teammate overtaking keeps it in the team.
            yet_to_act_threats = [
                other
                for other in yet_to_act
                if other not in team_knowledge.teammates
            ]
            if strongest not in trumps:
                sau_of_suit = next(
                    (
                        card
                        for card in winning_cards
                        if card.card_color == strongest.card_color
                        and card.card_type == Type.SAU
                    ),
                    None,
                )
                threat_can_trump = any(
                    threat in _players_void_of_suit(context, strongest.card_color)
                    and threat not in _players_void_of_trumps(context)
                    for threat in yet_to_act_threats
                )
                if sau_of_suit is not None and not threat_can_trump:
                    # Our teammate's non-trump card is winning, but a later
                    # opponent could still overtake it with a higher card of
                    # the same suit. Playing the Sau both secures the trick
                    # and adds the most possible points for the team - unless
                    # a threat is proven able to trump, which would gift the
                    # Sau's 11 points away.
                    return sau_of_suit
            if trick_points_so_far >= _HIGH_VALUE_THRESHOLD and not _trick_secured(
                strongest=strongest,
                yet_to_act=yet_to_act_threats,
                unseen_cards=unseen,
                context=context,
            ):
                # Uebernehmen: the teammate's card can still be beaten and
                # the trick is too fat to gamble on - take it over with the
                # cheapest winner nobody yet to act can overtake.
                secure_winners = [
                    card
                    for card in winning_cards
                    if _trick_secured(card, yet_to_act_threats, unseen, context)
                ]
                if secure_winners:
                    return min(secure_winners, key=cpc.get_card_power)
            # The trick is already ours - no need to spend a strong card.
            return _safe_low_card(legal_cards, trumps, cpc, hand=player.player_cards)

        secured = _trick_secured(
            strongest=strongest,
            yet_to_act=yet_to_act,
            unseen_cards=unseen,
            context=context,
        )
        if secured or is_last_to_act:
            # Schmieren: feed our teammate's winning trick as many points
            # as possible - but Ober/Unter are too valuable as trumps to
            # give away just for their modest point value.
            schmier_candidates = [
                card for card in legal_cards if card.card_type not in cpc.trump_types
            ]
            if schmier_candidates:

                def schmier_priority(card: Card) -> tuple[float, bool]:
                    # Feed the Ten before the Sau: nearly the same points,
                    # but a non-trump Sau is the boss of its suit and may
                    # still win a trick of its own later. On equal value,
                    # feed a non-trump rather than spend a trump.
                    if card.card_type == Type.SAU and card not in trumps:
                        return (9.5, True)
                    return (card.card_type.points, card not in trumps)

                return max(schmier_candidates, key=schmier_priority)
            return _safe_low_card(legal_cards, trumps, cpc, hand=player.player_cards)
        # Too risky - an opponent could still overtake, don't feed points.
        return _safe_low_card(legal_cards, trumps, cpc, hand=player.player_cards)

    # The current winner is an opponent (or not yet known to be a teammate).
    if winning_cards:
        secure_winners = [
            card
            for card in winning_cards
            if _trick_secured(card, yet_to_act, unseen, context)
        ]
        winner_by_score = _choose_winner_by_score(
            player=player,
            winning_cards=winning_cards,
            losing_cards=losing_cards,
            secure_winners=secure_winners,
            trick_points=trick_points_so_far,
            is_last_to_act=is_last_to_act,
            context=context,
        )
        if winner_by_score is not None:
            return winner_by_score

        cheapest = min(winning_cards, key=cpc.get_card_power)
        worth_it = (
            trick_points_so_far >= _HIGH_VALUE_THRESHOLD
            or (is_last_to_act and trick_points_so_far > 0)
            or trick_points_so_far >= cheapest.card_type.points
        )
        if worth_it:
            if trick_points_so_far >= _HIGH_VALUE_THRESHOLD:
                # A fat trick is worth taking with a card nobody still to
                # act can overtake, rather than gambling the cheapest
                # winner (and its points) away.
                if secure_winners:
                    return min(secure_winners, key=cpc.get_card_power)
            return cheapest
        if losing_cards:
            return _safe_low_card(losing_cards, trumps, cpc, hand=player.player_cards)
        return cheapest

    return _safe_low_card(legal_cards, trumps, cpc, hand=player.player_cards)
