"""Decks cut out of a picture that shows all of their cards.

The pictures lie in `assets/card_sets/`. They are the work of others and not in
the public repository, so any of them may be missing; the deck can't be chosen
then.
"""

from __future__ import annotations

import os
from dataclasses import dataclass

import pygame

from card_classes.Cards import Color, Type
from system.design import CARD_SETS, DEFAULT_CARD_SET
from system.gui.images import load_artwork

_DIRECTORY = os.path.join(os.path.dirname(__file__), "assets", "card_sets")


@dataclass(frozen=True)
class CardSheet:
    """Where the cards lie on a picture, in pixels. `cells` names them row by
    row; None is a card that isn't needed."""

    filename: str
    first: tuple[float, float]
    step: tuple[float, float]
    size: tuple[int, int]
    columns: int
    cells: tuple[tuple[Color, Type] | None, ...]

    @property
    def is_available(self) -> bool:
        return os.path.exists(os.path.join(_DIRECTORY, self.filename))

    def rect(self, color: Color, card_type: Type) -> pygame.Rect:
        row, column = divmod(self.cells.index((color, card_type)), self.columns)
        left = self.first[0] + column * self.step[0]
        top = self.first[1] + row * self.step[1]
        return pygame.Rect((round(left), round(top)), self.size)

    def card(self, color: Color, card_type: Type) -> pygame.Surface:
        return load_artwork("card_sets", self.filename).subsurface(self.rect(color, card_type))


def _cells(
    colors: tuple[Color, ...], types: tuple[Type | None, ...]
) -> tuple[tuple[Color, Type] | None, ...]:
    return tuple(
        None if card_type is None else (color, card_type)
        for color in colors
        for card_type in types
    )


# None is the Sechser, which nobody needs for Schafkopf.
_RISING = (None, Type.SEVEN, Type.EIGHT, Type.NINE, Type.TEN)
_RISING += (Type.UNTER, Type.OBER, Type.KOENIG, Type.SAU)
_FALLING = (Type.SAU, Type.TEN, Type.KOENIG, Type.OBER, Type.UNTER)
_FALLING += (Type.NINE, Type.EIGHT, Type.SEVEN)

_SHEETS = {
    "old_bavarian": CardSheet(
        filename="old_bavarian.jpg",
        first=(13, 186),
        step=(116.85, 208.8),
        size=(115, 204),
        columns=10,
        cells=_cells((Color.EICHEL, Color.SCHELLEN, Color.HERZ, Color.GRUEN), _RISING),
    ),
    "tavern": CardSheet(
        filename="tavern.jpg",
        first=(154, 18),
        step=(101.85, 166.65),
        size=(90, 159),
        columns=8,
        cells=_cells((Color.EICHEL, Color.GRUEN, Color.HERZ, Color.SCHELLEN), _FALLING),
    ),
}


def card_sheet(card_set: str) -> CardSheet | None:
    """None for the deck that the game draws itself."""

    return _SHEETS.get(card_set)


def available_card_sets() -> list[str]:
    return [
        card_set
        for card_set in CARD_SETS
        if card_set == DEFAULT_CARD_SET or _SHEETS[card_set].is_available
    ]
