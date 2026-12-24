"""Shared mutable state describing what the GUI should currently display.

Instances are written by the game thread (via GUIRenderer's render_*/ask_*
methods) and read by the pygame main loop. All access must go through
GUIRenderer.lock.
"""

from __future__ import annotations

from dataclasses import dataclass, field, fields
from typing import TYPE_CHECKING, Any

from system.design import BOTS, Design
from system.translations import DEFAULT_LANGUAGE, Language, translate

if TYPE_CHECKING:
    from card_classes.Cards import Card, Color
    from game_classes.Game import Game
    from player_classes.Player import Player
    from system.Renderer import GameResult


@dataclass
class PlayedCardEntry:
    """A card that one of the players has played in the current trick."""

    seat: int
    card: Card


@dataclass
class DealAnimation:
    """An in-flight card animation from the deck to a seat while dealing."""

    seat: int
    start_time: float
    duration: float


@dataclass
class SwapAnimation:
    """Two face-down cards sliding between the Hochzeit partners' seats."""

    seat_a: int
    seat_b: int
    start_time: float
    duration: float


@dataclass
class CardSlideAnimation:
    """A just-played card sliding face-up from a seat to its center slot."""

    seat: int
    card: Card
    start_time: float
    duration: float


@dataclass
class TrickCollectAnimation:
    """The finished trick's cards sweeping from the center to the winner."""

    winner_seat: int
    start_time: float
    duration: float


@dataclass
class PendingRequest:
    """A blocking request for input from the human player."""

    kind: str
    player_name: str = ""
    title: str = ""
    options: list[tuple[str, Any]] = field(default_factory=list)
    legal_mask: list[bool] | None = None
    is_swap: bool = False


def _frozen(value: Any) -> Any:
    """A copy that doesn't change together with the value."""

    if isinstance(value, list):
        return tuple(value)
    if isinstance(value, set):
        return frozenset(value)
    if isinstance(value, dict):
        return tuple(value.items())
    return value


# What stays when a match is abandoned: the rest belongs to the hand.
_KEPT_FOR_A_NEW_MATCH = (
    "language",
    "design",
    "original_bot_names",
    "seat_names",
    "seat_players",
)


@dataclass
class TableState:
    """The full state of the table as the GUI should render it.

    Texts are stored in English; `translate` is for drawing them."""

    language: Language = DEFAULT_LANGUAGE
    design: Design = Design()
    # What the bots are called unless the player gives them other names.
    original_bot_names: list[str] = field(
        default_factory=lambda: [f"Bot {number + 1}" for number in range(BOTS)]
    )

    seat_names: list[str] = field(default_factory=lambda: ["", "", "", ""])
    seat_players: list[Player | None] = field(default_factory=lambda: [None, None, None, None])
    hand_sizes: list[int] = field(default_factory=lambda: [0, 0, 0, 0])
    human_hand: list[Card] = field(default_factory=list)
    center_cards: list[PlayedCardEntry] = field(default_factory=list)
    previous_round_cards: list[PlayedCardEntry] = field(default_factory=list)
    show_previous_round: bool = False
    trick_winner_seat: int | None = None
    # Seat currently to act (a bot "thinking" before its card drops, or the
    # human while the play-a-card request is pending). None between turns.
    active_seat: int | None = None
    current_game_mode: str | None = None
    current_game_mode_chooser_seat: int | None = None
    # Only set if the partner is public, i.e. in a Hochzeit.
    current_game_mode_partner_seat: int | None = None
    current_game_mode_detail: str | None = None
    current_game_mode_detail_color: Color | None = None
    choice_announcement: str | None = None
    choice_announcement_detail: str | None = None
    choice_announcement_detail_color: Color | None = None
    # The last words before the window closes; everything else is over then.
    farewell: str | None = None
    message: str = ""
    # Per-seat "lamp" shown next to a bot's avatar while players decide
    # whether to choose the game: "pending" | "yes" | "no". Only populated
    # for bot seats, and only during the choosing process.
    game_choice_lamps: dict[int, str] = field(default_factory=dict)
    # Seats that doubled the game value or shot (back) this hand. Their marks
    # stay on the table until the cards are shuffled again.
    doubler_seats: set[int] = field(default_factory=set)
    shooter_seats: set[int] = field(default_factory=set)
    game_result: GameResult | None = None
    pending: PendingRequest | None = None
    # Between two pages before the match, or while a saved hand is repeated:
    # there is nothing sensible to draw for a moment.
    is_changing_screen: bool = False
    # Whether hands are being played, so that there is a match to abandon.
    match_running: bool = False
    # Whether the in-game menu overlay is open.
    menu_open: bool = False
    # Whether the screen for bots and design is open. It belongs to the menu,
    # which stays open behind it.
    design_open: bool = False
    # What went wrong on that screen.
    design_message: str = ""
    # Whether somebody's name is being changed, and whose.
    name_editor_open: bool = False
    name_editor_seat: int = 0
    # Working stake values while the pre-game settings screen is shown,
    # keyed by label ("Base"/"Call"/"Alone"); None when not on that screen.
    settings_prices: dict[str, int] | None = None
    # The Ramsch limit chosen on the same screen; None means unlimited.
    settings_ramsch_limit: int | None = None
    # Games on the pre-match games screen, and those crossed out so far.
    settings_games: list[type[Game]] = field(default_factory=list)
    settings_barred_games: set[type[Game]] = field(default_factory=set)
    # Card-dealing animation state, written by render_shuffle_cards /
    # render_deal_cards and read by the draw loop.
    shuffle_start_time: float | None = None
    shuffle_duration: float = 0.0
    dealing_card: DealAnimation | None = None
    # Hochzeit card-swap animation, written by render_hochzeit_card_swap.
    swap_animation: SwapAnimation | None = None
    # A played card in flight from its seat to the center, written by
    # render_played_card while it slides in (before it joins center_cards).
    sliding_card: CardSlideAnimation | None = None
    # The finished trick sweeping to the winner, written by
    # render_trick_winner; while set, the center cards animate toward them.
    trick_collect: TrickCollectAnimation | None = None
    # Set by GUIRenderer._run_game if the game-logic thread crashes.
    game_error: str | None = None

    def bot_name(self, seat: int) -> str:
        return self.design.bot_names[seat - 1] or self.original_bot_names[seat - 1]

    @property
    def is_animated(self) -> bool:
        """Whether something is moving on the table."""

        return (
            self.shuffle_start_time is not None
            or self.dealing_card is not None
            or self.swap_animation is not None
            or self.sliding_card is not None
            or self.trick_collect is not None
        )

    def snapshot(self) -> tuple[Any, ...]:
        """Everything a picture shows. Two equal snapshots look the same."""

        values = tuple(_frozen(getattr(self, state_field.name)) for state_field in fields(self))
        players = [player for player in self.seat_players if player is not None]
        return values + tuple((player.player_name, player.money) for player in players)

    def clear_table(self) -> None:
        """Forgets everything about the abandoned match."""

        empty = TableState()
        for state_field in fields(self):
            if state_field.name not in _KEPT_FOR_A_NEW_MATCH:
                setattr(self, state_field.name, getattr(empty, state_field.name))

    def translate(self, text: str) -> str:
        return translate(text, self.language)
