"""Loads the portrait and suit artwork and builds the table's materials.

Everything is cached at canvas resolution; sizes are logical units.
"""

from __future__ import annotations

import math
import os
import random
from functools import lru_cache
from typing import Callable

import pygame

from card_classes.Cards import Color
from system.design import DEFAULT_TABLE
from system.gui import constants as c

S = c.RENDER_SCALE
RGB = tuple[int, int, int]
_ASSET_DIR = os.path.join(os.path.dirname(__file__), "assets")

_SUITS = {
    Color.EICHEL: "eichel.png",
    Color.GRUEN: "gruen.png",
    Color.HERZ: "herz.png",
    Color.SCHELLEN: "schellen.png",
}


def quick_to_draw(image: pygame.Surface) -> pygame.Surface:
    """Compresses a finished image, so that drawing it skips what is
    transparent and copies what is opaque instead of blending every pixel."""

    image.set_alpha(255, pygame.RLEACCEL)
    return image


@lru_cache(maxsize=None)
def load_artwork(*path: str) -> pygame.Surface:
    return pygame.image.load(os.path.join(_ASSET_DIR, *path)).convert_alpha()


@lru_cache(maxsize=None)
def suit_image(color: Color, size: int) -> pygame.Surface:
    """The suit symbol, scaled to fit a `size` x `size` square."""

    original = load_artwork("suits", _SUITS[color])
    factor = size * S / max(original.get_size())
    return pygame.transform.smoothscale(
        original, (round(original.get_width() * factor), round(original.get_height() * factor))
    )


def _round(picture: pygame.Surface, radius: int) -> pygame.Surface:
    """A square picture, cut to a circle."""

    diameter = radius * 2 * S
    image = pygame.transform.smoothscale(picture, (diameter, diameter)).convert_alpha()
    mask = pygame.Surface((diameter, diameter), pygame.SRCALPHA)
    pygame.draw.circle(mask, c.WHITE, (diameter // 2, diameter // 2), diameter // 2)
    image.blit(mask, (0, 0), special_flags=pygame.BLEND_RGBA_MIN)
    return quick_to_draw(image)


@lru_cache(maxsize=32)
def portrait(seat: int, picture: str, radius: int) -> pygame.Surface:
    """The round picture of the bot at a seat: the one the player has chosen,
    or the original if there is none or its file is gone."""

    if picture:
        try:
            return _round(pygame.image.load(picture), radius)
        except (OSError, pygame.error):
            pass
    original = load_artwork("bot_icons", f"Bot{seat}.png")
    width = original.get_width()
    # The artwork has a printed frame; crop to the face well inside of it.
    crop = pygame.Rect(int(width * 0.16), int(width * 0.05), int(width * 0.7), int(width * 0.7))
    return _round(original.subsurface(crop), radius)


# ----------------------------------------------------------------------
# the table
# ----------------------------------------------------------------------
def _planks(size: tuple[int, int], wood: RGB, joint: RGB, edge: RGB) -> pygame.Surface:
    """Oiled planks with grain."""

    width, height = size
    rng = random.Random(1516)  # own generator: must not disturb the shuffle
    surface = pygame.Surface(size).convert()
    planks = 5
    plank_height = height // planks
    for plank in range(planks):
        top = plank * plank_height
        shade = rng.uniform(0.9, 1.08)
        base = tuple(int(channel * shade) for channel in wood)
        pygame.draw.rect(surface, base, (0, top, width, plank_height))
        for _ in range(75):
            y = top + rng.uniform(0, plank_height)
            amplitude, phase = rng.uniform(1, 7), rng.uniform(0, math.tau)
            wavelength = rng.uniform(500, 1500)
            tone = rng.uniform(0.86, 1.09)
            color = tuple(int(channel * tone) for channel in base)
            points = [
                (x, min(top + plank_height - 1, max(top, y + amplitude * math.sin(x / wavelength * math.tau + phase))))
                for x in range(0, width + 40, 40)
            ]
            pygame.draw.lines(surface, color, False, points, rng.choice((1, 1, 2, 3)))
        pygame.draw.line(surface, joint, (0, top), (width, top), 5)
        pygame.draw.line(surface, edge, (0, top + 5), (width, top + 5), 2)
    return surface


def _cloth(size: tuple[int, int], color: RGB, checks: RGB | None = None) -> pygame.Surface:
    """Woven cloth, on request with darker checks."""

    surface = pygame.Surface(size).convert()
    surface.fill(color)
    if checks is not None:
        # Where two stripes cross, the cloth is darkest.
        stripes = pygame.Surface(size).convert()
        step = 56 * S
        for horizontal, length in ((False, size[0]), (True, size[1])):
            stripes.fill(c.WHITE)
            for start in range(0, length, 2 * step):
                rect = (0, start, size[0], step) if horizontal else (start, 0, step, size[1])
                stripes.fill(checks, rect)
            surface.blit(stripes, (0, 0), special_flags=pygame.BLEND_MULT)
    # The fibres: one small patch of noise, laid out like tiles.
    rng = random.Random(1516)
    side = 192
    grey = bytes(channel for level in rng.randbytes(side * side) for channel in (level // 11,) * 3)
    noise = pygame.image.frombytes(grey, (side, side), "RGB").convert()
    for x in range(0, size[0], side):
        for y in range(0, size[1], side):
            surface.blit(noise, (x, y), special_flags=pygame.BLEND_ADD)
    return surface


_TABLES: dict[str, Callable[[tuple[int, int]], pygame.Surface]] = {
    "oak": lambda size: _planks(size, c.OAK, c.OAK_DARK, (104, 68, 45)),
    "walnut": lambda size: _planks(size, (56, 39, 32), (24, 16, 13), (76, 56, 47)),
    "green_felt": lambda size: _cloth(size, (22, 82, 50)),
    "blue_felt": lambda size: _cloth(size, (27, 62, 104)),
    "checked": lambda size: _cloth(size, (140, 44, 42), (166, 152, 152)),
}


def _lit(surface: pygame.Surface) -> pygame.Surface:
    """The lamp hangs above the middle of the table."""

    light = pygame.Surface((32, 20))
    for x in range(32):
        for y in range(20):
            distance = math.hypot((x - 12.5) / 22, (y - 9) / 15)
            level = int(255 * max(0.45, 1 - 0.55 * distance**1.6))
            light.set_at((x, y), (level, level, level))
    surface.blit(
        pygame.transform.smoothscale(light, surface.get_size()),
        (0, 0),
        special_flags=pygame.BLEND_MULT,
    )
    return surface


@lru_cache(maxsize=1)
def table_top(
    table: str = DEFAULT_TABLE,
    width: int = c.WINDOW_WIDTH * S,
    height: int = c.WINDOW_HEIGHT * S,
) -> pygame.Surface:
    """The table seen from above. The size is in pixels, as it may have to
    fill the margins of a phone."""

    return _lit(_TABLES[table]((width, height)))


@lru_cache(maxsize=len(_TABLES))
def table_sample(table: str, width: int, height: int) -> pygame.Surface:
    """A small piece of a table to choose it by."""

    sample = _TABLES[table]((width * S * 2, height * S * 2))
    return pygame.transform.smoothscale(sample, (width * S, height * S))


@lru_cache(maxsize=32)
def slate(width: int, height: int) -> pygame.Surface:
    """A wood-framed writing slate with traces of wiped-off chalk."""

    rng = random.Random(width * 10007 + height)
    size = (width * S, height * S)
    surface = pygame.Surface(size, pygame.SRCALPHA)
    pygame.draw.rect(surface, c.SLATE_FRAME, surface.get_rect(), border_radius=10 * S)
    pygame.draw.rect(surface, (128, 88, 50), surface.get_rect(), 1 * S, border_radius=10 * S)
    inner = surface.get_rect().inflate(-18 * S, -18 * S)
    pygame.draw.rect(surface, c.SLATE, inner, border_radius=3 * S)

    # Broad, slanted wipes, blurred by scaling down and up again.
    smudge = pygame.Surface(inner.size, pygame.SRCALPHA)
    smudge.fill((*c.CHALK, 0))
    for _ in range(max(4, width * height // 9000)):
        x, y = rng.randrange(inner.width), rng.randrange(inner.height)
        reach = rng.randint(60, 220) * S
        end = (x + reach, y - reach * rng.uniform(0.15, 0.4))
        color = (*c.CHALK, rng.randint(9, 20))
        pygame.draw.line(smudge, color, (x, y), end, rng.randint(12, 34) * S)
    small = pygame.transform.smoothscale(smudge, (inner.width // 24, inner.height // 24))
    medium = pygame.transform.smoothscale(small, (inner.width // 6, inner.height // 6))
    surface.blit(pygame.transform.smoothscale(medium, inner.size), inner)
    pygame.draw.rect(surface, (24, 29, 30), inner, 2 * S, border_radius=3 * S)
    return quick_to_draw(surface)


@lru_cache(maxsize=8)
def pencil(color: tuple[int, int, int], size: int) -> pygame.Surface:
    """A pencil pointing to the lower left, `size` logical units long."""

    length = size * c.RENDER_SCALE * 4
    width = length // 4
    image = pygame.Surface((width, length), pygame.SRCALPHA)
    tip, cap, gap = width, length // 6, length // 16
    pygame.draw.rect(image, color, (0, 0, width, cap), border_radius=width // 5)
    pygame.draw.rect(image, color, (0, cap + gap, width, length - tip - cap - 2 * gap))
    pygame.draw.polygon(
        image, color, [(0, length - tip), (width - 1, length - tip), (width // 2, length - 1)]
    )
    return pygame.transform.rotozoom(image, -45, 1 / 4)
