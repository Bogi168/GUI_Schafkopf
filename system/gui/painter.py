"""Draws in logical coordinates onto a canvas of RENDER_SCALE times the size."""

from __future__ import annotations

from functools import lru_cache
from typing import Callable

import pygame

from system.gui import constants as c

S = c.RENDER_SCALE
RGB = tuple[int, int, int]
Point = tuple[float, float]


@lru_cache(maxsize=512)
def _render_text(font: pygame.font.Font, text: str, color: RGB) -> pygame.Surface:
    image = font.render(text, True, color).convert_alpha()
    image.set_alpha(255, pygame.RLEACCEL)  # mostly transparent
    return image


@lru_cache(maxsize=64)
def _shadow(width: int, height: int, angle: int) -> pygame.Surface:
    """A soft shadow for a card of the given logical size (8 units of blur)."""

    small = pygame.Surface(((width + 32) // 4, (height + 32) // 4), pygame.SRCALPHA)
    small.fill((0, 0, 0, 0))
    inner = pygame.Rect(3, 3, small.get_width() - 6, small.get_height() - 6)
    pygame.draw.rect(small, (0, 0, 0, 105), inner, border_radius=3)
    shadow = pygame.transform.smoothscale(small, ((width + 32) * S, (height + 32) * S))
    return pygame.transform.rotozoom(shadow, angle, 1) if angle else shadow


@lru_cache(maxsize=4)
def _veil(size: tuple[int, int], alpha: int) -> pygame.Surface:
    veil = pygame.Surface(size, pygame.SRCALPHA)
    veil.fill((*c.OAK_DARK, alpha))
    return veil


class Painter:
    """Thin wrapper around pygame drawing that takes logical units."""

    def __init__(self, surface: pygame.Surface) -> None:
        self.surface = surface

    @staticmethod
    def _rect(rect: pygame.Rect) -> pygame.Rect:
        return pygame.Rect(rect.x * S, rect.y * S, rect.width * S, rect.height * S)

    def rect(self, color: RGB, rect: pygame.Rect, radius: int = 0, width: float = 0) -> None:
        pygame.draw.rect(
            self.surface, color, self._rect(rect), int(width * S), border_radius=radius * S
        )

    def circle(self, color: RGB, center: Point, radius: float, width: float = 0) -> None:
        pygame.draw.circle(
            self.surface,
            color,
            (center[0] * S, center[1] * S),
            radius * S,
            int(width * S),
        )

    def lines(self, color: RGB, points: list[Point], width: float = 1) -> None:
        pygame.draw.lines(
            self.surface, color, False, [(x * S, y * S) for x, y in points], int(width * S)
        )

    def image(self, image: pygame.Surface, center: Point) -> None:
        """Draws a canvas-resolution image centered on a logical point."""

        self.surface.blit(image, image.get_rect(center=(center[0] * S, center[1] * S)))

    def shadow(self, rect: pygame.Rect, angle: int = 0) -> None:
        self.image(_shadow(rect.width, rect.height, angle), (rect.centerx, rect.centery + 4))

    @property
    def _whole_surface(self) -> pygame.Surface:
        """The canvas together with the margins around it, if it is a part of
        the window as on a phone."""

        return self.surface.get_abs_parent()

    def background(self, texture: Callable[[int, int], pygame.Surface]) -> None:
        """Covers everything with a texture made for the given size in pixels."""

        whole = self._whole_surface
        whole.blit(texture(*whole.get_size()), (0, 0))

    def veil(self, alpha: int) -> None:
        """Darkens everything drawn so far."""

        whole = self._whole_surface
        whole.blit(_veil(whole.get_size(), alpha), (0, 0))

    def text(
        self, text: str, font: pygame.font.Font, color: RGB, pos: Point, anchor: str = "center"
    ) -> int:
        """Draws text with the named rect anchor at `pos`; returns its logical width."""

        image = _render_text(font, text, color)
        rect = image.get_rect(**{anchor: (int(pos[0] * S), int(pos[1] * S))})
        self.surface.blit(image, rect)
        return image.get_width() // S


def text_width(text: str, font: pygame.font.Font) -> int:
    return font.size(text)[0] // S


def line_height(font: pygame.font.Font) -> int:
    return font.get_height() // S


def fit_text(text: str, font: pygame.font.Font, max_width: int) -> str:
    """Shortens `text` with an ellipsis until it fits `max_width` logical units."""

    if text_width(text, font) <= max_width:
        return text
    while text and text_width(text + "…", font) > max_width:
        text = text[:-1]
    return text + "…"
