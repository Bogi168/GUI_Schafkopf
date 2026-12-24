"""Draws the Bavarian deck. Pure presentation - no game logic.

As on real cards, the Ober carries its suit symbol at the top and the Unter
at the bottom; number cards show as many symbols as their number.
"""

from __future__ import annotations

from functools import lru_cache

import pygame

from card_classes.Cards import Card, Color, Type
from system.gui import constants as c
from system.gui.images import quick_to_draw, suit_image
from system.gui.painter import Painter
from system.translations import Language, translate

S = c.RENDER_SCALE

_COLUMNS = (0.3, 0.7)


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

    if dim:
        surface.fill((138, 130, 124, 255), special_flags=pygame.BLEND_RGBA_MULT)
    return quick_to_draw(pygame.transform.rotozoom(surface, angle, 1) if angle else surface)


@lru_cache(maxsize=512)
def _back(size: tuple[int, int], angle: int) -> pygame.Surface:
    """White and blue Bavarian lozenges."""

    width, height = size[0] * S, size[1] * S
    surface = pygame.Surface((width, height), pygame.SRCALPHA)
    pygame.draw.rect(surface, c.CARD_FACE, surface.get_rect(), border_radius=5 * S)
    inner = surface.get_rect().inflate(-6 * S, -6 * S)
    pattern = pygame.Surface(inner.size)
    pattern.fill(c.CARD_FACE)
    step_x, step_y = inner.width / 4, inner.height / 5
    for row in range(7):
        for column in range(5):
            x, y = column * step_x, row * step_y
            pygame.draw.polygon(
                pattern,
                c.BAVARIAN_BLUE,
                [
                    (x, y - step_y / 2),
                    (x + step_x / 2, y),
                    (x, y + step_y / 2),
                    (x - step_x / 2, y),
                ],
            )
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
) -> None:
    paint.shadow(rect, angle)
    name = translate(card.card_type.display_name, language)
    image = _face(card.card_color, card.card_type, name, rect.size, dim, angle, fonts)
    paint.image(image, rect.center)


def draw_card_back(paint: Painter, center: tuple[float, float], angle: int = 0) -> None:
    paint.image(_back(c.BACK_CARD_SIZE, angle), center)
