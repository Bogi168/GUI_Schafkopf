from __future__ import annotations

from game_classes.game_modes.GameRegistry import GameRegistry
from game_classes.game_modes.Geier import Geier
from game_classes.game_modes.ToutGameMixin import ToutGameMixin


@GameRegistry.register_game
class GeierTout(ToutGameMixin, Geier):
    name = "Geier Tout"
    rank = 11
    is_choosable = True
    is_tout = True
