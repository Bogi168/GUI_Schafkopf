from __future__ import annotations

from card_classes.CardPowerCalculator import GeierCardPowerCalculator
from card_classes.Cards import Type
from game_classes.game_modes.GameRegistry import GameRegistry
from game_classes.game_modes.Wenz import Wenz
from input_validators.CardDecisionValidator import GeierCardDecisionValidator


@GameRegistry.register_game
class Geier(Wenz):
    """
    A Wenz with the Ober instead of the Unter as the only trump type.
    The Unter are regular color cards between the 9 and the König.
    Every table has to agree on it first, so it is barred by default.
    """

    name = "Geier"
    rank = 4
    is_choosable = True
    is_barred_by_default = True

    trump_type = Type.OBER
    card_power_calculator_class = GeierCardPowerCalculator
    card_decision_validator_class = GeierCardDecisionValidator
