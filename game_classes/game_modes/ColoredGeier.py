from __future__ import annotations

from game_classes.game_modes.ColoredGameMixin import ColoredGameMixin
from game_classes.game_modes.GameRegistry import GameRegistry
from game_classes.game_modes.Geier import Geier


@GameRegistry.register_game
class ColoredGeier(ColoredGameMixin, Geier):
    """
    A Geier (Farbgeier) with a trump color chosen by the game chooser, whose
    cards are trumps below the four Ober.
    Every table has to agree on it first, so it is barred by default.
    """

    name = "Colored Geier"
    rank = 4
    is_choosable = True
    is_barred_by_default = True
