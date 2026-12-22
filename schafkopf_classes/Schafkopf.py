from __future__ import annotations
import random
from pathlib import Path
from typing import Any

from system.Renderer import PlayAgainDecision, Renderer
from card_classes.Cards import Card, Cards
from player_classes.Player import Player
from player_classes.recorded_players import RecordedBot, RecordedPlayer
from player_classes.game_evaluation import Stakes
from game_classes.Game import Game

# The noqa imports look unused, but importing a mode registers it with the
# GameRegistry - without them the mode could not be chosen.
from game_classes.game_modes.Hochzeit import Hochzeit  # noqa: F401
from game_classes.game_modes.Sauspiel import Sauspiel
from game_classes.game_modes.ColoredGeier import ColoredGeier  # noqa: F401
from game_classes.game_modes.ColoredWenz import ColoredWenz  # noqa: F401
from game_classes.game_modes.Geier import Geier  # noqa: F401
from game_classes.game_modes.Wenz import Wenz  # noqa: F401
from game_classes.game_modes.Solo import Solo  # noqa: F401
from game_classes.game_modes.Ramsch import Ramsch
from game_classes.game_modes.SoloTout import SoloTout
from game_classes.game_modes.ColoredGeierTout import ColoredGeierTout  # noqa: F401
from game_classes.game_modes.ColoredWenzTout import ColoredWenzTout  # noqa: F401
from game_classes.game_modes.GeierTout import GeierTout  # noqa: F401
from game_classes.game_modes.WenzTout import WenzTout  # noqa: F401
from input_validators.GameDecisionValidator import GameDecisionValidator
from card_classes.CardPowerCalculator import SauspielCardPowerCalculator
from game_classes.game_modes.GameRegistry import GameRegistry
from schafkopf_classes.match_journal import MatchJournal, SavedMatch
from system.custom_exceptions import (
    GameNotPlayableError,
    MatchAbandonedError,
    PlayerIsNotInPlayersListError,
)
from system.text import (
    words_of_thanks,
    no_game_phrase,
)


class Schafkopf:
    def __init__(
        self,
        renderer: Renderer,
        base_price: int,
        call_price: int,
        alone_price: int,
        ramsch_limit: int | None = None,
        match_file: Path | None = None,
    ) -> None:

        self.cards = Cards()
        self.renderer = renderer
        self.base_price = base_price
        self.call_price = call_price
        self.alone_price = alone_price
        # The most a Ramsch can cost; None means unlimited.
        self.ramsch_limit = ramsch_limit

        # Keeps the match in `match_file`, if given, to be continued later.
        self.journal = MatchJournal(renderer=renderer, path=match_file)
        # Everybody from the human player on; `players` starts with the starter.
        self.seating: list[Player] = []
        self.players: list[Player] = []
        self.starter: Player | None = None
        self.game_choosers: list[Player] = []
        self.amount_game_value_doubles = 0

        self.implemented_games: list[dict[str, Any]] = (
            GameRegistry.get_game_mapping().copy()
        )
        self.choosable_game_rank_mapping: dict[type[Game], int] = {
            class_dict["class"]: class_dict["rank"]
            for class_dict in self.implemented_games
            if class_dict["is_choosable"]
        }
        self.game_decision_validator: GameDecisionValidator = GameDecisionValidator(
            choosable_game_rank_mapping=self.choosable_game_rank_mapping,
        )
        self.game_decision_validator.barred_games = frozenset(
            game for game in GameRegistry.all_games() if game.is_barred_by_default
        )

    def _create_players(self, player_name: str | None = None) -> list[Player]:
        players: list[Player] = []

        if player_name is None:
            player_name = self.renderer.ask_player_name()
        players.append(
            RecordedPlayer(
                journal=self.journal,
                seat=0,
                player_name=player_name,
                renderer=self.renderer,
                game_decision_validator=self.game_decision_validator,
            )
        )
        for i in range(3):
            players.append(
                RecordedBot(
                    journal=self.journal,
                    seat=i + 1,
                    bot_name=f"Bot {i + 1}",
                    renderer=self.renderer,
                    game_decision_validator=self.game_decision_validator,
                )
            )

        return players

    @staticmethod
    def sort_players(starter: Player, players: list[Player]) -> list[Player]:
        if starter not in players:
            raise PlayerIsNotInPlayersListError(
                "The starting player is not in players list"
            )
        starter_index = players.index(starter)
        players = players[starter_index:] + players[:starter_index]
        return players

    def deal_cards(self, cards_amount_per_player: int) -> None:
        deck = self.cards.deck
        deck[:] = self.journal.decide(
            "shuffle",
            None,
            self._shuffled_deck,
            is_possible=lambda noted: len(noted) == len(deck)
            and all(card in noted for card in deck),
        )
        for player in self.players:
            player.player_cards.extend(self.cards.deck[-cards_amount_per_player:])
            del self.cards.deck[-cards_amount_per_player:]

    def _shuffled_deck(self) -> list[Card]:
        random.shuffle(self.cards.deck)
        return self.cards.deck.copy()

    def prepare_cards(self) -> None:
        for player in self.players:
            player.player_cards.clear()
            player.collected_cards.clear()
        self.cards.reset_deck()
        cards_per_dealing_round = len(self.cards.deck) // 2
        cards_per_player_per_dealing_round = cards_per_dealing_round // len(
            self.players
        )
        self.renderer.render_shuffle_cards()
        self.deal_cards(cards_amount_per_player=cards_per_player_per_dealing_round)
        self.sort_player_hands()
        self.renderer.render_deal_cards(
            players=self.players,
            cards_per_player=cards_per_player_per_dealing_round,
        )
        self.amount_game_value_doubles = 0
        doublers: list[int] = []
        for player in self.players:
            player.doublers = tuple(doublers)
            doubles = player.ask_double_game_value()
            self.renderer.render_double_game_value_decision(player=player, doubles=doubles)
            if doubles:
                self.amount_game_value_doubles += 1
                doublers.append(player.table_position)
        for player in self.players:
            player.doublers = tuple(doublers)
        self.deal_cards(cards_amount_per_player=cards_per_player_per_dealing_round)
        self.sort_player_hands()
        self.renderer.render_deal_cards(
            players=self.players,
            cards_per_player=cards_per_player_per_dealing_round,
        )

    def prepare_players(self):
        assert self.starter is not None
        self.players = self.sort_players(starter=self.starter, players=self.players)
        self.game_choosers.clear()
        stakes = Stakes(
            base_price=self.base_price,
            call_price=self.call_price,
            alone_price=self.alone_price,
            ramsch_limit=self.ramsch_limit,
        )
        for position, player in enumerate(self.players):
            player.table_position = position
            player.stakes = stakes

    # sort cards for a Sauspiel -> easier to make game decisions
    def sort_player_hands(self) -> None:
        card_power_calculator = SauspielCardPowerCalculator()
        for player in self.players:
            player.player_cards.sort(
                key=card_power_calculator.get_card_power, reverse=True
            )

    def get_hochzeit_partner(self, game_chooser: Player) -> Player | None:
        temp_players: list[Player] = self.sort_players(
            starter=game_chooser, players=self.players
        )[1:]
        self.renderer.render_hochzeit_partner_search(candidates=temp_players)
        for player in temp_players:
            decision: bool = player.ask_for_hochzeit()
            self.renderer.render_hochzeit_partner_decision(
                player=player, accepts=decision
            )
            if decision:
                return player
        return None

    def get_game(self, game_mode: type[Game], chooser: Player | None) -> Game | None:
        try:
            return game_mode(**game_mode.gather_kwargs(chooser=chooser, schafkopf=self))
        except GameNotPlayableError:
            return None

    def players_choose_game(self) -> Game | None:
        game_mode: type[Game] | None = None
        game_chooser: Player | None = None
        if not self.game_choosers:
            if Ramsch in self.game_decision_validator.barred_games:
                return None
            play_ramsch: bool = self.players[-1].ask_for_ramsch()
            if play_ramsch:
                return self.get_game(game_mode=Ramsch, chooser=game_chooser)
            else:
                return None

        sauspiel_rank = self.choosable_game_rank_mapping[Sauspiel]
        for player in self.game_choosers:
            # Once a player has picked a game ranked above Sauspiel, later
            # players may pass (quit) and keep that pick instead of having
            # to overbid it.
            quitting_possible = (
                game_mode is not None
                and self.choosable_game_rank_mapping[game_mode] > sauspiel_rank
            )
            decision: type[Game] | None = player.choose_game_mode(
                prev_game_mode=game_mode,
                quitting_possible=quitting_possible,
            )
            self.renderer.render_game_mode_decision(player=player, game_mode=decision)

            if decision is None:
                continue

            game_mode = decision
            game_chooser = player

            if game_mode is SoloTout:
                break

        assert game_mode is not None
        return self.get_game(game_mode=game_mode, chooser=game_chooser)

    def get_new_starter(
        self, prev_starter_index: int
    ) -> Player:  # players list rotates each round
        if self.players[prev_starter_index] == self.players[-1]:
            return self.players[0]
        else:
            return self.players[prev_starter_index + 1]

    def ask_games(self) -> None:
        """Lets the player choose which games may be played at this table,
        starting from the previous choice."""

        # The Ramsch comes last: it is what remains when nobody plays.
        games = sorted(
            GameRegistry.all_games(),
            key=lambda game: (not game.is_choosable, game.rank),
        )
        validator = self.game_decision_validator
        validator.barred_games = self.renderer.ask_barred_games(
            games=games, barred=validator.barred_games
        )

    def start_new_match(self) -> None:
        """Resets everyone's balance for a fresh match and asks again which
        games may be played."""

        for player in self.players:
            player.money = 0
        self._begin_hand()
        self.ask_games()

    def _begin_hand(self) -> None:
        """From here on the match can be continued with the next hand."""

        assert self.starter is not None
        self.journal.begin_hand(
            SavedMatch(
                player_name=self.seating[0].player_name,
                money=[player.money for player in self.seating],
                starter_seat=self.seating.index(self.starter),
                base_price=self.base_price,
                call_price=self.call_price,
                alone_price=self.alone_price,
                ramsch_limit=self.ramsch_limit,
                barred_games=self.game_decision_validator.barred_games,
            )
        )

    def play_hand(self) -> None:
        """Deals the cards, lets the players choose a game and plays it."""

        if not self.journal.is_replaying:
            self._begin_hand()
        self.prepare_players()
        self.prepare_cards()
        self.renderer.render_game_mode(game_mode_name=None, chooser=None)
        for player in self.players:
            self.renderer.render_hand(player=player, cards=player.player_cards)
            wants_to_play = player.ask_want_choose_game(
                players_who_want_to_play_count=len(self.game_choosers)
            )
            self.renderer.render_want_to_play_decision(
                player=player, wants_to_play=wants_to_play
            )
            if wants_to_play:
                self.game_choosers.append(player)
        game: Game | None = self.players_choose_game()
        if game is not None:
            self.renderer.render_game_mode(
                game_mode_name=game.name,
                chooser=getattr(game, "game_chooser", None),
                detail=game.display_detail(),
                detail_color=game.display_detail_color(),
                partner=getattr(game, "partner", None),
            )
            self.renderer.render_game_mode_announcement(
                game_mode_name=game.name,
                chooser=getattr(game, "game_chooser", None),
                detail=game.display_detail(),
                detail_color=game.display_detail_color(),
            )
            game.play_game()
        else:
            self.renderer.render(message=no_game_phrase)
        assert self.starter is not None
        self.starter = self.get_new_starter(
            prev_starter_index=self.players.index(self.starter)
        )

    def _take_over_settings(self, saved: SavedMatch) -> None:
        self.base_price = saved.base_price
        self.call_price = saved.call_price
        self.alone_price = saved.alone_price
        self.ramsch_limit = saved.ramsch_limit
        self.game_decision_validator.barred_games = saved.barred_games

    def _continue_match(self, saved: SavedMatch) -> None:
        self.players = self._create_players(player_name=saved.player_name)
        self.seating = self.players.copy()
        for player, money in zip(self.seating, saved.money):
            player.money = money
        self.starter = self.seating[saved.starter_seat]
        self.renderer.set_players(self.players)
        self.journal.resume(saved)

    def _set_up_match(self) -> None:
        self.players = self._create_players()
        self.seating = self.players.copy()
        self.renderer.set_players(self.players)
        self.ask_games()
        self.base_price, self.call_price, self.alone_price, self.ramsch_limit = (
            self.renderer.ask_prices(
                base_price=self.base_price,
                call_price=self.call_price,
                alone_price=self.alone_price,
                ramsch_limit=self.ramsch_limit,
            )
        )
        self.starter = random.choice(self.players)

    def main(self) -> None:
        saved = self.journal.load()
        if saved is not None:
            # Even if the player starts over, these are what they are offered.
            self._take_over_settings(saved)
        if saved is not None and self.renderer.ask_continue_match(saved.player_name):
            self._continue_match(saved)
        else:
            self._set_up_match()
        is_new_match = False
        while True:
            try:
                if is_new_match:
                    self.start_new_match()
                self.play_hand()
                decision = self.renderer.ask_play_again()
            except MatchAbandonedError:
                decision = PlayAgainDecision.NEW_MATCH
            except Exception:
                if not self.journal.is_replaying:
                    raise
                # The hand was saved by a version with other rules, or the
                # file is damaged: deal it again. No money has moved yet.
                self._begin_hand()
                decision = PlayAgainDecision.PLAY_AGAIN
            if decision is PlayAgainDecision.QUIT:
                # The finished hand isn't shown again next time.
                self._begin_hand()
                break
            is_new_match = decision is PlayAgainDecision.NEW_MATCH

        self.renderer.render_farewell(message=words_of_thanks)
