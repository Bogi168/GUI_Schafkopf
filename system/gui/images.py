"""Loads the portrait and suit artwork and builds the table's materials.

Everything is cached at canvas resolution; sizes are logical units.
"""

from __future__ import annotations

import math
import os
import random
from functools import lru_cache

import pygame

from card_classes.Cards import Color
from system.gui import constants as c

S = c.RENDER_SCALE
_ASSET_DIR = os.path.join(os.path.dirname(__file__), "assets")

_PORTRAITS = {"Bot 1": "Bot1.png", "Bot 2": "Bot2.png", "Bot 3": "Bot3.png"}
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
def _load(*path: str) -> pygame.Surface:
    return pygame.image.load(os.path.join(_ASSET_DIR, *path)).convert_alpha()


@lru_cache(maxsize=None)
def suit_image(color: Color, size: int) -> pygame.Surface:
    """The suit symbol, scaled to fit a `size` x `size` square."""

    original = _load("suits", _SUITS[color])
    factor = size * S / max(original.get_size())
    return pygame.transform.smoothscale(
        original, (round(original.get_width() * factor), round(original.get_height() * factor))
    )


@lru_cache(maxsize=None)
def portrait(name: str, radius: int) -> pygame.Surface | None:
    """The round head-and-shoulders crop of a bot, or None if it has no picture."""

    filename = _PORTRAITS.get(name)
    if filename is None:
        return None
    original = _load("bot_icons", filename)
    width = original.get_width()
    # The artwork has a printed frame; crop to the face well inside of it.
    crop = pygame.Rect(int(width * 0.16), int(width * 0.05), int(width * 0.7), int(width * 0.7))
    diameter = radius * 2 * S
    image = pygame.transform.smoothscale(original.subsurface(crop), (diameter, diameter))
    mask = pygame.Surface((diameter, diameter), pygame.SRCALPHA)
    pygame.draw.circle(mask, c.WHITE, (diameter // 2, diameter // 2), diameter // 2)
    image.blit(mask, (0, 0), special_flags=pygame.BLEND_RGBA_MIN)
    return quick_to_draw(image)


@lru_cache(maxsize=1)
def table_top(
    width: int = c.WINDOW_WIDTH * S, height: int = c.WINDOW_HEIGHT * S
) -> pygame.Surface:
    """Oiled oak planks with grain, brighter in the middle of the table. The
    size is in pixels, as it may have to fill the margins of a phone."""

    rng = random.Random(1516)  # own generator: must not disturb the shuffle
    surface = pygame.Surface((width, height)).convert()
    planks = 5
    plank_height = height // planks
    for plank in range(planks):
        top = plank * plank_height
        shade = rng.uniform(0.9, 1.08)
        base = tuple(int(channel * shade) for channel in c.OAK)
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
        pygame.draw.line(surface, c.OAK_DARK, (0, top), (width, top), 5)
        pygame.draw.line(surface, (104, 68, 45), (0, top + 5), (width, top + 5), 2)

    light = pygame.Surface((32, 20))
    for x in range(32):
        for y in range(20):
            distance = math.hypot((x - 12.5) / 22, (y - 9) / 15)
            level = int(255 * max(0.45, 1 - 0.55 * distance**1.6))
            light.set_at((x, y), (level, level, level))
    surface.blit(
        pygame.transform.smoothscale(light, (width, height)), (0, 0), special_flags=pygame.BLEND_MULT
    )
    return surface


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
