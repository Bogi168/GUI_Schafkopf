from __future__ import annotations

from game_classes.game_modes.ColoredGameMixin import ColoredGameMixin
from game_classes.game_modes.GameRegistry import GameRegistry
from game_classes.game_modes.Wenz import Wenz


@GameRegistry.register_game
class ColoredWenz(ColoredGameMixin, Wenz):
    """
    A Wenz (Farbwenz) with a trump color chosen by the game chooser, whose
    cards are trumps below the four Unter.
    Every table has to agree on it first, so it is barred by default.
    """

    name = "Colored Wenz"
    rank = 5
    is_choosable = True
    is_barred_by_default = True
