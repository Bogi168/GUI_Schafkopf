from __future__ import annotations

from game_classes.game_modes.ColoredGeier import ColoredGeier
from game_classes.game_modes.GameRegistry import GameRegistry
from game_classes.game_modes.ToutGameMixin import ToutGameMixin


@GameRegistry.register_game
class ColoredGeierTout(ToutGameMixin, ColoredGeier):
    name = "Colored Geier Tout"
    rank = 9
    is_choosable = True
    is_tout = True
