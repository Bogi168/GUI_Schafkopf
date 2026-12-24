"""Chalk-drawn controls for the slates. Pure presentation - no game logic."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import pygame

from system.gui import constants as c
from system.gui.painter import Painter, text_width


@dataclass
class Button:
    """A clickable chalk box with a label and optionally an image before it."""

    rect: pygame.Rect
    label: str
    value: Any = None
    enabled: bool = True
    image: pygame.Surface | None = None
    primary: bool = False
    # Still clickable, but struck through: a choice that is switched off.
    crossed_out: bool = False

    def draw(self, paint: Painter, fonts: c.Fonts, mouse_pos: tuple[int, int]) -> None:
        hovered = self.enabled and self.rect.collidepoint(mouse_pos)
        accent = c.CHALK_YELLOW if self.primary else c.CHALK
        if not self.enabled:
            text_color = c.CHALK_DIM
            paint.rect(c.CHALK_DIM, self.rect, radius=6, width=1)
        elif self.primary or hovered:
            text_color = c.TEXT_DARK
            paint.rect(c.WHITE if self.primary and hovered else accent, self.rect, radius=6)
        else:
            text_color = accent = c.CHALK_DIM if self.crossed_out else c.CHALK
            paint.rect(c.SLATE, self.rect, radius=6)
            paint.rect(accent, self.rect, radius=6, width=1.5)

        center_x = self.rect.centerx
        if self.image is not None:
            image_width = self.image.get_width() // c.RENDER_SCALE
            left = center_x - (image_width + 10 + text_width(self.label, fonts.button)) / 2
            paint.image(self.image, (left + image_width / 2, self.rect.centery))
            paint.text(
                self.label,
                fonts.button,
                text_color,
                (left + image_width + 10, self.rect.centery),
                "midleft",
            )
        else:
            paint.text(self.label, fonts.button, text_color, (center_x, self.rect.centery))
        if self.crossed_out:
            reach = text_width(self.label, fonts.button) / 2 + 8
            y = self.rect.centery
            color = c.TEXT_DARK if hovered else c.CHALK_RED
            paint.lines(color, [(center_x - reach, y + 4), (center_x + reach, y - 2)], 2)

    def is_clicked(self, pos: tuple[int, int]) -> bool:
        return self.enabled and self.rect.collidepoint(pos)


def wrap_text(text: str, font: pygame.font.Font, max_width: int) -> list[str]:
    """Splits `text` into lines of at most `max_width` font pixels."""

    lines: list[str] = []
    current = ""
    for word in text.split(" "):
        candidate = f"{current} {word}".strip()
        if font.size(candidate)[0] <= max_width:
            current = candidate
        else:
            if current:
                lines.append(current)
            current = word
    if current:
        lines.append(current)
    return lines or [""]


@dataclass
class TextInput:
    """A single line written in chalk, with a blinking cursor."""

    rect: pygame.Rect
    text: str = ""
    max_length: int = 20

    def handle_event(self, event: pygame.event.Event) -> bool:
        """Updates the text on key events. Returns True if Enter was pressed with non-empty text."""

        if event.type == pygame.TEXTINPUT:
            # The keyboard of a phone writes whole words at once and has no
            # keys to speak of; a real one does both, so only one may count.
            if c.IS_PHONE:
                self._write(event.text)
        elif event.type != pygame.KEYDOWN:
            return False
        elif event.key == pygame.K_BACKSPACE:
            self.text = self.text[:-1]
        elif event.key in (pygame.K_RETURN, pygame.K_KP_ENTER):
            return bool(self.text.strip())
        elif not c.IS_PHONE:
            self._write(event.unicode)
        return False

    @property
    def is_cursor_visible(self) -> bool:
        return (pygame.time.get_ticks() // 500) % 2 == 0

    def _write(self, text: str) -> None:
        if text and text.isprintable():
            self.text = (self.text + text)[: self.max_length]

    def draw(self, paint: Painter, fonts: c.Fonts) -> None:
        center = self.rect.center
        width = paint.text(self.text, fonts.title, c.CHALK, center) if self.text else 0
        paint.lines(c.CHALK_DIM, [self.rect.bottomleft, self.rect.bottomright], 1.5)
        if self.is_cursor_visible:
            x = center[0] + width / 2 + 3
            paint.lines(c.CHALK_YELLOW, [(x, self.rect.top + 8), (x, self.rect.bottom - 8)], 2)
