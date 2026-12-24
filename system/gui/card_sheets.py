"""Printed decks: one picture for each with all of its cards.

The pictures lie in `assets/card_sets/`, made by `tools/prepare_card_sets.py`.
They are the work of others and not in the public repository, so any of them may
be missing; the deck can't be chosen then.
"""

from __future__ import annotations

import os

import pygame

from card_classes.Cards import Color, Type
from system.design import CARD_SETS, DEFAULT_CARD_SET
from system.gui.images import load_artwork

_DIRECTORY = os.path.join(os.path.dirname(__file__), "assets", "card_sets")

# In pixels: as large as a card in the hand on the canvas, so that it is drawn
# as sharp as it is. A row for each color and a column for each type.
SHEET_CARD_SIZE = (188, 332)
_ROWS = (Color.EICHEL, Color.GRUEN, Color.HERZ, Color.SCHELLEN)
_COLUMNS = (Type.SAU, Type.TEN, Type.KOENIG, Type.OBER, Type.UNTER)
_COLUMNS += (Type.NINE, Type.EIGHT, Type.SEVEN)


def is_printed(card_set: str) -> bool:
    """Whether the deck comes from a picture instead of being drawn."""

    return card_set != DEFAULT_CARD_SET


def available_card_sets() -> list[str]:
    return [
        card_set
        for card_set in CARD_SETS
        if not is_printed(card_set)
        or os.path.exists(os.path.join(_DIRECTORY, f"{card_set}.png"))
    ]


def sheet_rect(color: Color, card_type: Type) -> pygame.Rect:
    width, height = SHEET_CARD_SIZE
    return pygame.Rect(
        _COLUMNS.index(card_type) * width, _ROWS.index(color) * height, width, height
    )


def printed_card(card_set: str, color: Color, card_type: Type) -> pygame.Surface:
    return load_artwork("card_sets", f"{card_set}.png").subsurface(sheet_rect(color, card_type))
