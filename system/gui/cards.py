"""Draws the Bavarian deck. Pure presentation - no game logic.

As on real cards, the Ober carries its suit symbol at the top and the Unter
at the bottom; number cards show as many symbols as their number.
"""

from __future__ import annotations

import math
from functools import lru_cache
from typing import Callable

import pygame

from card_classes.Cards import Card, Color, Type
from system.design import DEFAULT_CARD_BACK, DEFAULT_CARD_SET
from system.gui import constants as c
from system.gui.card_sheets import card_sheet
from system.gui.images import quick_to_draw, suit_image
from system.gui.painter import Painter
from system.translations import Language, translate

S = c.RENDER_SCALE

_COLUMNS = (0.3, 0.7)
# Radius of the corners of a printed card as a fraction of its height
_PRINTED_CORNER = 0.055


def _columns(*rows: float) -> list[tuple[float, float]]:
    return [(x, y) for y in rows for x in _COLUMNS]


# Symbol positions of the number cards as fractions of the card size
_PIPS: dict[Type, list[tuple[float, float]]] = {
    Type.SEVEN: _columns(0.32, 0.52, 0.72) + [(0.5, 0.42)],
    Type.EIGHT: _columns(0.32, 0.52, 0.72) + [(0.5, 0.42), (0.5, 0.62)],
    Type.NINE: _columns(0.3, 0.443, 0.587, 0.73) + [(0.5, 0.515)],
    Type.TEN: _columns(0.3, 0.443, 0.587, 0.73) + [(0.5, 0.37), (0.5, 0.66)],
}


@lru_cache(maxsize=512)
def _face(
    color: Color,
    card_type: Type,
    name: str,
    size: tuple[int, int],
    dim: bool,
    angle: int,
    fonts: c.Fonts,
) -> pygame.Surface:
    width, height = size
    surface = pygame.Surface((width * S, height * S), pygame.SRCALPHA)
    paint = Painter(surface)
    full = pygame.Rect(0, 0, width, height)
    paint.rect(c.CARD_FACE, full, radius=8)
    paint.rect(c.CARD_EDGE, full, radius=8, width=1)

    ink = c.SUIT_COLORS[color]
    center_x = width / 2
    if card_type in _PIPS:
        pip = suit_image(color, round(width * 0.21))
        for x, y in _PIPS[card_type]:
            paint.image(pip, (x * width, y * height))
    elif card_type is Type.SAU:
        paint.image(suit_image(color, round(width * 0.68)), (center_x, height * 0.53))
    else:
        letter = fonts.card_letter.render(name[0], True, ink)
        letter = pygame.transform.smoothscale_by(letter, width / c.HAND_CARD_SIZE[0])
        symbol = suit_image(color, round(width * 0.34))
        letter_y, symbol_y = {
            Type.OBER: (0.68, 0.35),
            Type.UNTER: (0.41, 0.77),
            Type.KOENIG: (0.47, None),
        }[card_type]
        paint.image(letter, (center_x, height * letter_y))
        if symbol_y is not None:
            paint.image(symbol, (center_x, height * symbol_y))
        else:
            small = suit_image(color, round(width * 0.24))
            for x in (0.28, 0.72):
                paint.image(small, (x * width, height * 0.78))

    # Name in the corner, repeated upside down where the picture leaves room.
    is_number = card_type in (Type.SEVEN, Type.EIGHT, Type.NINE, Type.TEN)
    font = fonts.card_type if is_number else fonts.card_type_small
    index = font.render(name, True, ink)
    if width < c.HAND_CARD_SIZE[0]:
        index = pygame.transform.smoothscale_by(index, width / c.HAND_CARD_SIZE[0])
    surface.blit(index, (8 * S, 2 * S))
    if is_number or card_type is Type.SAU:
        flipped = pygame.transform.rotate(index, 180)
        surface.blit(flipped, flipped.get_rect(bottomright=((width - 8) * S, (height - 2) * S)))

    return _finished(surface, dim, angle)


def card_size(card_set: str, size: tuple[int, int]) -> tuple[int, int]:
    """The size of a card that is as high as `size`. Printed decks are narrower
    than the one the game draws."""

    sheet = card_sheet(card_set)
    if sheet is None:
        return size
    return (round(size[1] * sheet.size[0] / sheet.size[1]), size[1])


@lru_cache(maxsize=512)
def _printed_face(
    card_set: str, color: Color, card_type: Type, size: tuple[int, int], dim: bool, angle: int
) -> pygame.Surface:
    """A card cut out of the picture of its deck."""

    sheet = card_sheet(card_set)
    assert sheet is not None
    pixels = (size[0] * S, size[1] * S)
    surface = pygame.transform.smoothscale(sheet.card(color, card_type), pixels).convert_alpha()
    paint = Painter(surface)
    full = pygame.Rect((0, 0), size)
    radius = max(3, round(size[1] * _PRINTED_CORNER))
    corners = pygame.Surface(pixels, pygame.SRCALPHA)
    Painter(corners).rect(c.WHITE, full, radius=radius)
    surface.blit(corners, (0, 0), special_flags=pygame.BLEND_RGBA_MIN)
    paint.rect(c.CARD_EDGE, full, radius=radius, width=1)
    return _finished(surface, dim, angle)


def _finished(surface: pygame.Surface, dim: bool, angle: int) -> pygame.Surface:
    if dim:
        surface.fill((138, 130, 124, 255), special_flags=pygame.BLEND_RGBA_MULT)
    return quick_to_draw(pygame.transform.rotozoom(surface, angle, 1) if angle else surface)


# ----------------------------------------------------------------------
# backs
# ----------------------------------------------------------------------
def _lozenges(pattern: pygame.Surface, color: tuple[int, int, int]) -> None:
    """The Bavarian lozenges on white."""

    pattern.fill(c.CARD_FACE)
    step_x, step_y = pattern.get_width() / 4, pattern.get_height() / 5
    for row in range(7):
        for column in range(5):
            x, y = column * step_x, row * step_y
            pygame.draw.polygon(
                pattern,
                color,
                [
                    (x, y - step_y / 2),
                    (x + step_x / 2, y),
                    (x, y + step_y / 2),
                    (x - step_x / 2, y),
                ],
            )


def _crossed_lines(
    pattern: pygame.Surface, color: tuple[int, int, int], step: float, width: float
) -> None:
    right, bottom = pattern.get_size()
    for index in range(math.ceil((right + bottom) / (step * S)) + 1):
        x = index * step * S
        pygame.draw.line(pattern, color, (x, 0), (x - bottom, bottom), round(width * S))
        pygame.draw.line(pattern, color, (right - x, 0), (right - x + bottom, bottom), round(width * S))


def _lattice(pattern: pygame.Surface) -> None:
    pattern.fill((128, 30, 34))
    _crossed_lines(pattern, (236, 214, 188), step=8, width=1)
    pygame.draw.rect(pattern, (236, 214, 188), pattern.get_rect(), 2 * S)


def _acorn(pattern: pygame.Surface) -> None:
    pattern.fill((30, 84, 54))
    _crossed_lines(pattern, (44, 104, 70), step=5, width=0.5)
    middle = pattern.get_rect().center
    pygame.draw.circle(pattern, (232, 214, 160), middle, pattern.get_width() * 0.42)
    acorn = suit_image(Color.EICHEL, round(pattern.get_width() / S * 0.6))
    pattern.blit(acorn, acorn.get_rect(center=middle))


def _night(pattern: pygame.Surface) -> None:
    gold = (206, 168, 84)
    pattern.fill((28, 27, 32))
    frame = pattern.get_rect().inflate(-5 * S, -5 * S)
    pygame.draw.rect(pattern, gold, frame, S)
    x, y = frame.center
    for width, height, thickness in ((14, 24, S), (8, 14, 0)):
        points = [(x, y - height * S), (x + width * S, y), (x, y + height * S), (x - width * S, y)]
        pygame.draw.polygon(pattern, gold, points, thickness)


_BACKS: dict[str, Callable[[pygame.Surface], None]] = {
    "blue_lozenges": lambda pattern: _lozenges(pattern, c.BAVARIAN_BLUE),
    "red_lozenges": lambda pattern: _lozenges(pattern, (178, 36, 40)),
    "lattice": _lattice,
    "acorn": _acorn,
    "night": _night,
}


@lru_cache(maxsize=512)
def _back(card_back: str, size: tuple[int, int], angle: int) -> pygame.Surface:
    width, height = size[0] * S, size[1] * S
    surface = pygame.Surface((width, height), pygame.SRCALPHA)
    pygame.draw.rect(surface, c.CARD_FACE, surface.get_rect(), border_radius=5 * S)
    inner = surface.get_rect().inflate(-6 * S, -6 * S)
    pattern = pygame.Surface(inner.size)
    _BACKS[card_back](pattern)
    surface.blit(pattern, inner)
    pygame.draw.rect(surface, c.CARD_EDGE, surface.get_rect(), S, border_radius=5 * S)
    return quick_to_draw(pygame.transform.rotozoom(surface, angle, 1) if angle else surface)


def draw_card_face(
    paint: Painter,
    rect: pygame.Rect,
    card: Card,
    fonts: c.Fonts,
    language: Language,
    dim: bool = False,
    angle: int = 0,
    card_set: str = DEFAULT_CARD_SET,
) -> None:
    """A card in the middle of `rect` and as high as it."""

    if card_sheet(card_set) is None:
        name = translate(card.card_type.display_name, language)
        image = _face(card.card_color, card.card_type, name, rect.size, dim, angle, fonts)
    else:
        middle = rect.center
        rect = pygame.Rect((0, 0), card_size(card_set, rect.size))
        rect.center = middle
        image = _printed_face(card_set, card.card_color, card.card_type, rect.size, dim, angle)
    paint.shadow(rect, angle)
    paint.image(image, rect.center)


def draw_card_back(
    paint: Painter,
    center: tuple[float, float],
    angle: int = 0,
    card_back: str = DEFAULT_CARD_BACK,
) -> None:
    paint.image(_back(card_back, c.BACK_CARD_SIZE, angle), center)
