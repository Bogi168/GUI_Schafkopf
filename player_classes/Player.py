from __future__ import annotations
from typing import Callable, TYPE_CHECKING
from card_classes.Cards import Color, Type
from system.Renderer import YesNoKind, ColorChoiceKind
from player_classes.bot_strategy import (
    best_hochzeit_swap_card,
    wants_to_double_game_value,
)
from player_classes.card_play_strategy import choose_card_to_play
from player_classes.game_choice import (
    HandValue,
    accepts_hochzeit,
    accepts_ramsch,
    choose_game_mode,
    wants_to_play,
)
from player_classes.game_evaluation import Stakes
from player_classes.shooting import wants_to_shoot
import random

if TYPE_CHECKING:
    from game_classes.Game import Game
    from system.Renderer import Renderer
    from card_classes.Cards import Card
    from input_validators.GameDecisionValidator import GameDecisionValidator
    from player_classes.card_play_strategy import CardPlayContext


class Player:
    """An object that represents a player on the game"""

    def __init__(
        self,
        player_name: str,
        renderer: Renderer,
        game_decision_validator: GameDecisionValidator,
    ) -> None:
        """
        :param player_name: The player's name
        :type player_name: str
        :param renderer: An object to render information
        :type renderer: Renderer
        :param game_decision_validator: An object to validate the game decisions made by the player
        :type game_decision_validator: GameDecisionValidator
        """

        self.player_name: str = player_name
        self.renderer: Renderer = renderer
        self.game_decision_validator: GameDecisionValidator = game_decision_validator
        self.player_cards: list[Card] = []
        self.collected_cards: list[Card] = []
        self.money: int = 0
        # Set for every hand (see Schafkopf.prepare_players): the place in the
        # playing order, 0 leads the first trick, and the agreed prices.
        self.table_position: int = 0
        self.stakes: Stakes = Stakes()
        # Table positions of everybody who has doubled the game value so far;
        # None while that is unknown.
        self.doublers: tuple[int, ...] | None = None

    def __repr__(self) -> str:
        return self.player_name

    @property
    def points(self) -> int:
        """Returns the total points of the player"""

        return sum(card.card_type.points for card in self.collected_cards)

    def rename(self, player_name: str) -> None:
        self.player_name = player_name

    @property
    def is_bot(self) -> bool:
        """Returns whether the player is controlled by the computer"""

        return False

    def ask_double_game_value(self) -> bool:
        """
        Asks the player whether he wants to double the game value or not
        :return: A boolean indicating whether the player wants to double the game value or not
        :rtype: bool
        """

        self.renderer.render_hand(player=self, cards=self.player_cards)
        return self.renderer.ask_yes_no(player=self, kind=YesNoKind.DOUBLE_GAME_VALUE)

    def ask_want_choose_game(self, players_who_want_to_play_count: int) -> bool:
        """
        Asks the player whether he wants to choose a game or not
        :param players_who_want_to_play_count: The number of players asked before this one who already want to play
        :type players_who_want_to_play_count: int
        :return: A boolean indicating whether the player wants to choose a game or not
        :rtype: bool
        """

        return self.renderer.ask_yes_no(
            player=self,
            kind=YesNoKind.CHOOSE_GAME,
            allow_yes=self.game_decision_validator.may_volunteer(
                player_cards=self.player_cards,
                earlier_volunteers=players_who_want_to_play_count,
            ),
        )

    def ask_for_hochzeit(self) -> bool:
        """
        Asks the player whether he wants to be the partner of a Hochzeit or not
        :return: A boolean indicating whether the player wants to be the partner of a Hochzeit or not
        :rtype: bool
        """

        self.renderer.render_hand(player=self, cards=self.player_cards)

        allow_yes: bool = not all(
            card.card_type in [Type.OBER, Type.UNTER] or card.card_color == Color.HERZ
            for card in self.player_cards
        )

        return self.renderer.ask_yes_no(
            player=self, kind=YesNoKind.HOCHZEIT, allow_yes=allow_yes
        )

    def get_sau_color(self) -> Color:
        """
        Asks the player for a sau color
        :return: The sau color chosen by the player
        :rtype: Color
        """

        valid_color_inputs: dict[str, Color] = (
            self.game_decision_validator.get_valid_call_sau_color_inputs(
                player_cards=self.player_cards
            )
        )

        return self.renderer.ask_color(
            player=self, options=valid_color_inputs, kind=ColorChoiceKind.SAU
        )

    def get_trump_color(self, game_mode: type[Game]) -> Color:
        """
        Asks the player for a trump color
        :return: The trump color chosen by the player
        :rtype: Color
        """

        valid_color_inputs: dict[str, Color] = (
            self.game_decision_validator.get_valid_solo_color_inputs()
        )

        return self.renderer.ask_color(
            player=self, options=valid_color_inputs, kind=ColorChoiceKind.TRUMP
        )

    def choose_game_mode(
        self,
        prev_game_mode: type[Game] | None,
        quitting_possible: bool = False,
    ) -> type[Game] | None:
        """
        Returns a valid game decision made by the player
        :param prev_game_mode: The previously chosen game mode by another player
        :type prev_game_mode: type[Game] | None
        :param quitting_possible: A boolean value that indicates whether quitting the game choosing process is legal
        :type quitting_possible: bool
        :return: A game_mode decision or nothing if the player decides to quit the choosing process
        :rtype: type[Game] | None
        """

        valid_game_mode_decisions = (
            self.game_decision_validator.get_valid_game_mode_decisions(
                prev_game_mode=prev_game_mode, player_cards=self.player_cards
            )
        )
        if not valid_game_mode_decisions:
            # Nothing that is allowed outbids the previous game.
            return None
        return self.renderer.ask_game_mode(
            player=self,
            options=valid_game_mode_decisions,
            quitting_possible=quitting_possible,
        )

    def ask_for_ramsch(self) -> bool:
        """
        Asks the player whether he wants to play a Ramsch or draw the cards again.
        :return: A boolean indicating whether the player wants to play a Ramsch.
        :rtype: bool
        """

        return self.renderer.ask_yes_no(player=self, kind=YesNoKind.RAMSCH)

    def ask_shoot(
        self,
        ask_shoot_back: bool = False,
        trumps: list[Card] | None = None,
        is_tout: bool = False,
        is_ramsch: bool = False,
        context: CardPlayContext | None = None,
    ) -> bool:
        """
        Asks the player whether he wants to shoot or not.
        By shooting, the player doubles the game value and his team turns to the active team.
        :param ask_shoot_back: If the player is asked to shoot back, it should be set to True
        :type ask_shoot_back: bool
        :param trumps: The trumps of the current game mode, used by Bots to judge their hand.
            Ignored by human players.
        :type trumps: list[Card] | None
        :param is_tout: Whether the current game mode is a Tout, used by Bots to judge their
            hand. Ignored by human players.
        :type is_tout: bool
        :param is_ramsch: Whether the current round is a Ramsch, used by Bots to judge their
            hand. Ignored by human players.
        :type is_ramsch: bool
        :param context: What the table has seen so far, used by Bots to judge their hand.
            Ignored by human players.
        :type context: CardPlayContext | None
        :return: A boolean indicating whether the player wants to shoot or not
        :rtype: bool
        """

        self.renderer.render_hand(player=self, cards=self.player_cards)
        kind = YesNoKind.SHOOT_BACK if ask_shoot_back else YesNoKind.SHOOT
        return self.renderer.ask_yes_no(player=self, kind=kind)

    def get_card_swap_decision(
        self,
        move_validator: Callable[[Card], bool],
    ) -> Card:
        """
        Asks the player to make a card decision for the Hochzeit swap
        :param move_validator: A function that checks whether the decision by the player is legal
        :type move_validator: Callable[[Card], bool]
        :return: A valid card decision made by the player
        :rtype: Card
        """

        self.renderer.render_hand(player=self, cards=self.player_cards)
        legal_mask = [move_validator(card) for card in self.player_cards]
        index_decision = self.renderer.ask_card(
            player=self,
            player_cards=self.player_cards,
            legal_mask=legal_mask,
            is_swap=True,
        )
        return self.player_cards.pop(index_decision)

    def get_card_play_decision(
        self,
        move_validator: Callable[[Card], bool],
        context: CardPlayContext | None = None,
    ) -> Card:
        """
        Asks the player to make a card decision
        :param move_validator: A function that checks whether the decision by the player is legal
        :type move_validator: Callable[[Card], bool]
        :param context: Information about the game state, used by Bots to make
            informed decisions. Ignored by human players.
        :type context: CardPlayContext | None
        :return: A valid card decision made by the player
        :rtype: Card
        """

        self.renderer.render_hand(player=self, cards=self.player_cards)
        legal_mask = [move_validator(card) for card in self.player_cards]
        index_decision = self.renderer.ask_card(
            player=self, player_cards=self.player_cards, legal_mask=legal_mask
        )
        return self.player_cards.pop(index_decision)


class Bot(Player):
    def __init__(
        self,
        bot_name: str,
        renderer: Renderer,
        game_decision_validator: GameDecisionValidator,
    ):
        super().__init__(
            player_name=bot_name,
            renderer=renderer,
            game_decision_validator=game_decision_validator,
        )
        self._valued_hand: tuple[object, HandValue] | None = None

    @property
    def is_bot(self) -> bool:
        return True

    def ask_double_game_value(self) -> bool:
        return wants_to_double_game_value(
            player_cards=self.player_cards, earlier_doubles=len(self.doublers or ())
        )

    def _hand_value(self) -> HandValue:
        """What the current hand is worth, remembered until it changes."""

        barred_ranks = frozenset(
            game.rank for game in self.game_decision_validator.barred_games
        )
        key = (
            tuple(self.player_cards),
            self.table_position,
            self.stakes,
            self.doublers,
            barred_ranks,
        )
        if self._valued_hand is None or self._valued_hand[0] != key:
            self._valued_hand = (
                key,
                HandValue(
                    player_cards=self.player_cards,
                    position=self.table_position,
                    stakes=self.stakes,
                    doublers=self.doublers,
                    barred_ranks=barred_ranks,
                    call_colors=self.game_decision_validator.get_valid_call_sau_colors(
                        player_cards=self.player_cards
                    ),
                ),
            )
        return self._valued_hand[1]

    def ask_want_choose_game(self, players_who_want_to_play_count: int) -> bool:
        return wants_to_play(
            hand=self._hand_value(),
            players_who_want_to_play_count=players_who_want_to_play_count,
        )

    def choose_game_mode(
        self,
        prev_game_mode: type[Game] | None,
        quitting_possible: bool = False,
    ) -> type[Game] | None:
        valid = self.game_decision_validator.get_valid_game_mode_decisions(
            prev_game_mode=prev_game_mode, player_cards=self.player_cards
        )
        return choose_game_mode(
            hand=self._hand_value(),
            options=valid,
            can_pass=quitting_possible,
        )

    def get_sau_color(self) -> Color:
        sauspiel = self._hand_value().sauspiel
        assert sauspiel is not None and sauspiel.color is not None
        return sauspiel.color

    def get_trump_color(self, game_mode: type[Game]) -> Color:
        color = self._hand_value().trump_color(game_mode.rank)
        assert color is not None
        return color

    def ask_for_hochzeit(self) -> bool:
        return accepts_hochzeit(self._hand_value())

    def ask_for_ramsch(self) -> bool:
        return accepts_ramsch(self._hand_value())

    def get_card_swap_decision(
        self,
        move_validator: Callable[[Card], bool],
    ) -> Card:
        legal_cards = [card for card in self.player_cards if move_validator(card)]
        decision = best_hochzeit_swap_card(
            player_cards=self.player_cards, legal_cards=legal_cards
        )
        self.player_cards.remove(decision)
        return decision

    def get_card_play_decision(
        self,
        move_validator: Callable[[Card], bool],
        context: CardPlayContext | None = None,
    ) -> Card:
        legal_cards = [card for card in self.player_cards if move_validator(card)]
        if context is None:
            decision = random.choice(legal_cards)
        else:
            decision = choose_card_to_play(
                player=self, legal_cards=legal_cards, context=context
            )
        self.player_cards.remove(decision)
        return decision

    def ask_shoot(
        self,
        ask_shoot_back: bool = False,
        trumps: list[Card] | None = None,
        is_tout: bool = False,
        is_ramsch: bool = False,
        context: CardPlayContext | None = None,
    ) -> bool:
        if context is None:
            return False
        return wants_to_shoot(
            player=self, context=context, shoots_back=ask_shoot_back
        )
