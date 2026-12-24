"""Players whose decisions are noted in a MatchJournal, or repeated from it."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any, Callable

from player_classes.Player import Bot, Player

if TYPE_CHECKING:
    from card_classes.Cards import Card
    from schafkopf_classes.match_journal import MatchJournal


def _recorded(name: str) -> Callable[..., Any]:
    def decide(self: _RecordedDecisions, *args: Any, **kwargs: Any) -> Any:
        ask = getattr(super(_RecordedDecisions, self), name)
        return self.journal.decide(name, self.seat, lambda: ask(*args, **kwargs))

    return decide


def _recorded_card(name: str) -> Callable[..., Card]:
    def decide(
        self: _RecordedDecisions, move_validator: Callable[[Card], bool], **kwargs: Any
    ) -> Card:
        ask = getattr(super(_RecordedDecisions, self), name)
        card = self.journal.decide(
            name,
            self.seat,
            lambda: ask(move_validator=move_validator, **kwargs),
            is_possible=lambda card: card in self.player_cards and move_validator(card),
        )
        # Whoever was really asked has already put the card down.
        if card in self.player_cards:
            self.player_cards.remove(card)
        return card

    return decide


class _RecordedDecisions:
    """Mixin for a Player. Every method that decides something about a hand
    has to be listed here, or the hand can't be continued."""

    def __init__(self, journal: MatchJournal, seat: int, **kwargs: Any) -> None:
        super().__init__(**kwargs)
        self.journal = journal
        self.seat = seat

    ask_double_game_value = _recorded("ask_double_game_value")
    ask_want_choose_game = _recorded("ask_want_choose_game")
    choose_game_mode = _recorded("choose_game_mode")
    get_sau_color = _recorded("get_sau_color")
    get_trump_color = _recorded("get_trump_color")
    ask_for_hochzeit = _recorded("ask_for_hochzeit")
    ask_for_ramsch = _recorded("ask_for_ramsch")
    ask_shoot = _recorded("ask_shoot")
    get_card_swap_decision = _recorded_card("get_card_swap_decision")
    get_card_play_decision = _recorded_card("get_card_play_decision")

    def rename(self, player_name: str) -> None:
        super().rename(player_name)
        # The match only knows the name of the human; those of the bots belong
        # to the design of the table.
        if self.seat == 0:
            self.journal.rename_player(player_name)


class RecordedPlayer(_RecordedDecisions, Player):
    pass


class RecordedBot(_RecordedDecisions, Bot):
    pass
