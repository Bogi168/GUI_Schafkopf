from __future__ import annotations

from game_classes.game_modes.ColoredWenz import ColoredWenz
from game_classes.game_modes.GameRegistry import GameRegistry
from game_classes.game_modes.ToutGameMixin import ToutGameMixin


@GameRegistry.register_game
class ColoredWenzTout(ToutGameMixin, ColoredWenz):
    name = "Colored Wenz Tout"
    rank = 10
    is_choosable = True
    is_tout = True
