"""Remembers the running match, so that it can be continued after a restart.

The state of a hand is spread over the call stack of the game and can't be
stored. Instead the journal notes how things stood before the hand and
everything that was decided since: every shuffled deck and every answer of a
player. To continue, the hand is played again with the noted decisions, which
takes no time, until the first one that wasn't made yet.
"""

from __future__ import annotations

import json
import os
import threading
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING, Any, Callable, TypeVar

from card_classes.Cards import Card, Color, Type
from game_classes.game_modes.GameRegistry import GameRegistry
from system.custom_exceptions import SavedHandMismatchError

if TYPE_CHECKING:
    from game_classes.Game import Game
    from system.Renderer import Renderer

MATCH_FILE = Path.home() / ".schafkopf" / "match.json"
# To be raised when older files can't be read any more.
_FORMAT = 1
_SEATS = 4

T = TypeVar("T")


@dataclass
class SavedMatch:
    """How the match stood before the current hand, and the decisions since.

    Seats count from the human player on in turn order."""

    player_name: str
    money: list[int]
    starter_seat: int
    base_price: int
    call_price: int
    alone_price: int
    ramsch_limit: int | None
    barred_games: frozenset[type[Game]]
    # What was decided, by which seat (None for the deck), and the outcome.
    decisions: list[tuple[str, int | None, Any]] = field(default_factory=list)


def _encode(value: Any) -> Any:
    if isinstance(value, Card):
        return {"card": [value.card_color.name, value.card_type.name]}
    if isinstance(value, Color):
        return {"color": value.name}
    if isinstance(value, type):
        return {"game": value.name}
    if isinstance(value, list):
        return [_encode(item) for item in value]
    return value


def _decode(value: Any) -> Any:
    if isinstance(value, list):
        return [_decode(item) for item in value]
    if not isinstance(value, dict):
        return value
    [(kind, content)] = value.items()
    if kind == "card":
        return Card(card_color=Color[content[0]], card_type=Type[content[1]])
    if kind == "color":
        return Color[content]
    return _game(content)


def _game(name: str) -> type[Game]:
    return {game.name: game for game in GameRegistry.all_games()}[name]


def _to_json(match: SavedMatch) -> str:
    content = {
        "format": _FORMAT,
        "player_name": match.player_name,
        "money": match.money,
        "starter_seat": match.starter_seat,
        "base_price": match.base_price,
        "call_price": match.call_price,
        "alone_price": match.alone_price,
        "ramsch_limit": match.ramsch_limit,
        "barred_games": sorted(game.name for game in match.barred_games),
        "decisions": [
            [kind, seat, _encode(value)] for kind, seat, value in match.decisions
        ],
    }
    return json.dumps(content, ensure_ascii=False)


def _from_json(text: str) -> SavedMatch:
    content = json.loads(text)
    limit = content["ramsch_limit"]
    match = SavedMatch(
        player_name=str(content["player_name"]),
        money=[int(amount) for amount in content["money"]],
        starter_seat=int(content["starter_seat"]),
        base_price=int(content["base_price"]),
        call_price=int(content["call_price"]),
        alone_price=int(content["alone_price"]),
        ramsch_limit=None if limit is None else int(limit),
        barred_games=frozenset(_game(name) for name in content["barred_games"]),
        decisions=[
            (kind, seat, _decode(value)) for kind, seat, value in content["decisions"]
        ],
    )
    if (
        content["format"] != _FORMAT
        or len(match.money) != _SEATS
        or match.starter_seat not in range(_SEATS)
    ):
        raise ValueError("Not a match of this version")
    return match


class MatchJournal:
    """Notes the decisions of the current hand, or repeats noted ones."""

    def __init__(self, renderer: Renderer, path: Path | None = None) -> None:
        """
        :param renderer: Told to skip all waiting while decisions are repeated
        :type renderer: Renderer
        :param path: Where the match is saved; None keeps it off the disk
        :type path: Path | None
        """

        self.renderer = renderer
        self.path = path
        self._match: SavedMatch | None = None
        # How many of the noted decisions the running game has made (again).
        self._position = 0
        # The GUI renames the player on its own thread.
        self._lock = threading.Lock()

    @property
    def is_replaying(self) -> bool:
        return self._match is not None and self._position < len(self._match.decisions)

    def load(self) -> SavedMatch | None:
        """The saved match; None if there is none that can be read."""

        if self.path is None:
            return None
        try:
            return _from_json(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError, LookupError, TypeError, AttributeError):
            return None

    def resume(self, match: SavedMatch) -> None:
        """From now on `decide` repeats the decisions of `match`."""

        self._match = match
        self._position = 0
        self.renderer.set_fast_forward(True)

    def begin_hand(self, match: SavedMatch) -> None:
        """Forgets the hand before; it can't be continued any more."""

        self.renderer.set_fast_forward(False)
        with self._lock:
            self._match = match
            self._position = 0
            self._save()

    def decide(
        self,
        kind: str,
        seat: int | None,
        ask: Callable[[], T],
        is_possible: Callable[[T], bool] = lambda value: True,
    ) -> T:
        """
        Returns the noted decision if there is one, otherwise asks for it and
        notes it.
        :param kind: What is decided
        :type kind: str
        :param seat: The seat of whoever decides, None for the deck
        :type seat: int | None
        :param ask: Makes the decision
        :type ask: Callable[[], T]
        :param is_possible: Whether a noted decision fits the running game
        :type is_possible: Callable[[T], bool]
        """

        if self.is_replaying:
            assert self._match is not None
            noted_kind, noted_seat, value = self._match.decisions[self._position]
            if (noted_kind, noted_seat) != (kind, seat) or not is_possible(value):
                raise SavedHandMismatchError(f"{noted_kind} is noted instead of {kind}")
            self._position += 1
            return value

        self.renderer.set_fast_forward(False)
        value = ask()
        if self._match is not None:
            with self._lock:
                self._match.decisions.append((kind, seat, value))
                self._position += 1
                self._save()
        return value

    def rename_player(self, player_name: str) -> None:
        with self._lock:
            if self._match is not None:
                self._match.player_name = player_name
                self._save()

    def _save(self) -> None:
        """Replaces the file in one step, so that it is complete whenever the
        game is closed. Without a writable file the match just isn't kept."""

        if self.path is None or self._match is None:
            return
        unfinished = self.path.with_suffix(".tmp")
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            unfinished.write_text(_to_json(self._match), encoding="utf-8")
            os.replace(unfinished, self.path)
        except OSError:
            pass
