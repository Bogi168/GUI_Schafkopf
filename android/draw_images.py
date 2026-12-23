"""Draws the app icon and the start picture from the artwork of the game.

Only needed when they should look different: `python3 -m android.draw_images`
from the project root. The results are kept in `android/images/`.
"""

from __future__ import annotations

import os
from pathlib import Path

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")

import pygame

from card_classes.Cards import Card, Color, Type
from system.gui import constants as c
from system.gui.cards import draw_card_face
from system.gui.images import table_top
from system.gui.painter import Painter
from system.translations import Language

_IMAGES = Path(__file__).parent / "images"
# Android cuts any shape it likes out of an icon, but leaves the middle 61 %.
_ICON_SIZE = 432
_CANVAS = 480
_CARDS = ((Color.EICHEL, -40, 4, 13), (Color.HERZ, 40, 4, -13))


def _cards(size: int, card_size: tuple[int, int]) -> pygame.Surface:
    canvas = pygame.Surface((_CANVAS * c.RENDER_SCALE,) * 2, pygame.SRCALPHA)
    paint = Painter(canvas)
    fonts = c.Fonts()
    for color, dx, dy, angle in _CARDS:
        rect = pygame.Rect((0, 0), card_size)
        rect.center = (_CANVAS // 2 + dx, _CANVAS // 2 + dy)
        draw_card_face(paint, rect, Card(color, Type.SAU), fonts, Language.GERMAN, angle=angle)
    return pygame.transform.smoothscale(canvas, (size, size))


def main() -> None:
    pygame.init()
    pygame.display.set_mode((1, 1))
    _IMAGES.mkdir(exist_ok=True)

    foreground = _cards(_ICON_SIZE, (120, 184))
    wood = table_top().subsurface((400, 200, 1000, 1000))
    background = pygame.transform.smoothscale(wood, (_ICON_SIZE, _ICON_SIZE))
    pygame.image.save(foreground, _IMAGES / "icon_foreground.png")
    pygame.image.save(background, _IMAGES / "icon_background.png")
    icon = background.copy()
    icon.blit(foreground, (0, 0))
    # The part of an adaptive icon that is visible.
    margin = _ICON_SIZE // 6
    icon = icon.subsurface(icon.get_rect().inflate(-2 * margin, -2 * margin))
    pygame.image.save(icon, _IMAGES / "icon.png")

    start_picture = pygame.Surface((720, 720), pygame.SRCALPHA)
    start_picture.blit(_cards(720, (138, 212)), (0, 0))
    pygame.image.save(start_picture, _IMAGES / "start_picture.png")


if __name__ == "__main__":
    main()
