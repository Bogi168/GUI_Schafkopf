from __future__ import annotations
from typing import TYPE_CHECKING, Any

from game_classes.Game import Game
from system.translations import Phrase

if TYPE_CHECKING:
    from card_classes.Cards import Color
    from player_classes.Player import Player
    from schafkopf_classes.Schafkopf import Schafkopf


class ColoredGameMixin(Game):
    """Shared behaviour for games whose chooser picks a trump color (Solo,
    ColoredWenz, ColoredGeier)."""

    @classmethod
    def gather_kwargs(
        cls, chooser: Player | None, schafkopf: Schafkopf
    ) -> dict[str, Any]:
        kwargs: dict[str, Any] = super().gather_kwargs(
            chooser=chooser, schafkopf=schafkopf
        )
        assert chooser is not None
        kwargs.update(trump_color=chooser.get_trump_color(game_mode=cls))
        return kwargs

    def display_detail(self) -> str | None:
        assert self.trump_color is not None
        return Phrase("{color} trump", color=self.trump_color.display_name)

    def display_detail_color(self) -> Color | None:
        return self.trump_color
