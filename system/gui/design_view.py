"""The screen on which the player changes the bots and the look of the table."""

from __future__ import annotations

from typing import TYPE_CHECKING

import pygame

from card_classes.Cards import Card, Color, Type
from system.design import CARD_BACKS, CARD_SETS, TABLES
from system.gui import constants as c
from system.gui.card_sheets import available_card_sets
from system.gui.cards import draw_card_back, draw_card_face
from system.gui.images import portrait, slate, table_sample
from system.gui.painter import Painter, fit_text, text_width
from system.gui.widgets import Button

if TYPE_CHECKING:
    from system.gui.state import TableState

_SIZE = (1204, 564)
_SAMPLE_CARDS = (
    Card(Color.EICHEL, Type.OBER),
    Card(Color.HERZ, Type.SAU),
    Card(Color.SCHELLEN, Type.SEVEN),
)
_SAMPLE_CARD_SIZE = (68, 104)
_TABLE_SAMPLE_SIZE = (92, 58)
_PLACES = {c.LEFT: "on the left", c.TOP: "opposite you", c.RIGHT: "on the right"}


class DesignView:
    """Draws the screen and records its buttons. The value of a button is what
    it changes and to what."""

    def __init__(self, paint: Painter, fonts: c.Fonts, state: TableState) -> None:
        self.paint = paint
        self.fonts = fonts
        self.state = state
        self.buttons: list[Button] = []

    def reset(self) -> None:
        self.buttons = []

    def draw(self, mouse_pos: tuple[int, int]) -> None:
        rect = pygame.Rect((0, 0), _SIZE)
        rect.center = (c.WINDOW_WIDTH // 2, c.WINDOW_HEIGHT // 2)
        self.paint.shadow(rect)
        self.paint.image(slate(*rect.size), rect.center)

        middle = rect.left + 598
        self._draw_bots(pygame.Rect(rect.left + 40, rect.top, 530, rect.height), mouse_pos)
        self.paint.lines(
            c.CHALK_DIM, [(middle, rect.top + 40), (middle, rect.bottom - 40)], 1
        )
        self._draw_look(pygame.Rect(middle + 28, rect.top, 540, rect.height), mouse_pos)

    def _t(self, text: str) -> str:
        return self.state.translate(text)

    def _button(self, button: Button, mouse_pos: tuple[int, int]) -> None:
        button.draw(self.paint, self.fonts, mouse_pos)
        self.buttons.append(button)

    def _title(self, text: str, area: pygame.Rect) -> None:
        self.paint.text(
            self._t(text), self.fonts.title, c.CHALK, (area.left, area.top + 48), "midleft"
        )

    # ------------------------------------------------------------------
    # the bots
    # ------------------------------------------------------------------
    def _draw_bots(self, area: pygame.Rect, mouse_pos: tuple[int, int]) -> None:
        self._title("Fellow players", area)
        for seat in (c.LEFT, c.TOP, c.RIGHT):
            self._draw_bot(seat, area, area.top + 138 + (seat - 1) * 130, mouse_pos)
        if self.state.design_message:
            self.paint.text(
                self._t(self.state.design_message),
                self.fonts.body,
                c.CHALK_RED,
                (area.left, area.bottom - 50),
                "midleft",
            )

    def _draw_bot(
        self, seat: int, area: pygame.Rect, y: int, mouse_pos: tuple[int, int]
    ) -> None:
        design = self.state.design
        picture = design.bot_pictures[seat - 1]
        center = (area.left + 50, y)
        self.paint.circle(c.OAK_DARK, (center[0], center[1] + 2), c.COASTER_RADIUS + 2)
        self.paint.circle(c.CARD_FACE, center, c.COASTER_RADIUS)
        self.paint.circle(c.BAVARIAN_BLUE, center, c.COASTER_RADIUS - 3, width=2)
        self.paint.image(portrait(seat, picture, c.COASTER_RADIUS - 7), center)

        left = area.left + 118
        place = self._t(_PLACES[seat])
        name = fit_text(
            self.state.bot_name(seat),
            self.fonts.heading,
            area.right - left - text_width(place, self.fonts.small) - 12,
        )
        self.paint.text(name, self.fonts.heading, c.CHALK, (left, y - 28), "midleft")
        self.paint.text(place, self.fonts.small, c.CHALK_DIM, (area.right, y - 27), "midright")
        is_changed = bool(design.bot_names[seat - 1] or picture)
        for index, (label, what, enabled) in enumerate(
            (
                ("Name", "bot_name", True),
                ("Picture", "bot_picture", True),
                ("Restore", "original_bot", is_changed),
            )
        ):
            self._button(
                Button(
                    rect=pygame.Rect(left + index * 140, y + 2, 132, 46),
                    label=self._t(label),
                    value=(what, seat),
                    enabled=enabled,
                ),
                mouse_pos,
            )

    # ------------------------------------------------------------------
    # table and cards
    # ------------------------------------------------------------------
    def _draw_look(self, area: pygame.Rect, mouse_pos: tuple[int, int]) -> None:
        design = self.state.design
        self._title("Table and cards", area)

        self._heading("Table", TABLES[design.table], area, 92)
        for index, table in enumerate(TABLES):
            rect = pygame.Rect((area.left + 8 + index * 107, area.top + 112), _TABLE_SAMPLE_SIZE)
            self._frame(("table", table), rect, design.table == table, mouse_pos)
            self.paint.image(table_sample(table, *rect.size), rect.center)

        self._heading("Card back", CARD_BACKS[design.card_back], area, 200)
        for index, back in enumerate(CARD_BACKS):
            rect = pygame.Rect((0, 0), c.BACK_CARD_SIZE)
            rect.center = (area.left + 54 + index * 107, area.top + 256)
            self._frame(("card_back", back), rect, design.card_back == back, mouse_pos)
            draw_card_back(self.paint, rect.center, card_back=back)

        self._heading("Cards", CARD_SETS[design.card_set], area, 322)
        for index, card_set in enumerate(available_card_sets()):
            rect = pygame.Rect((0, 0), (164, _SAMPLE_CARD_SIZE[1]))
            rect.topleft = (area.left + 8 + index * 182, area.top + 346)
            self._frame(("card_set", card_set), rect, design.card_set == card_set, mouse_pos)
            for number, card in enumerate(_SAMPLE_CARDS):
                card_rect = pygame.Rect((0, 0), _SAMPLE_CARD_SIZE)
                card_rect.center = (rect.centerx + (number - 1) * 48, rect.centery)
                draw_card_face(
                    self.paint,
                    card_rect,
                    card,
                    self.fonts,
                    self.state.language,
                    card_set=card_set,
                )

        self._button(
            Button(
                rect=pygame.Rect(area.left, area.bottom - 78, 260, 48),
                label=self._t("Standard design"),
                value=("standard_look", None),
                enabled=not design.is_standard,
            ),
            mouse_pos,
        )
        self._button(
            Button(
                rect=pygame.Rect(area.right - 180, area.bottom - 78, 172, 48),
                label=self._t("Done"),
                value=("close", None),
                primary=True,
            ),
            mouse_pos,
        )

    def _heading(self, text: str, chosen: str, area: pygame.Rect, y: int) -> None:
        width = self.paint.text(
            self._t(text), self.fonts.name, c.CHALK, (area.left, area.top + y), "midleft"
        )
        self.paint.text(
            self._t(chosen),
            self.fonts.body,
            c.CHALK_DIM,
            (area.left + width + 12, area.top + y),
            "midleft",
        )

    def _frame(
        self,
        value: tuple[str, str],
        rect: pygame.Rect,
        is_chosen: bool,
        mouse_pos: tuple[int, int],
    ) -> None:
        """Shows which sample is chosen and makes it a button."""

        frame = rect.inflate(12, 12)
        if is_chosen:
            self.paint.rect(c.CHALK_YELLOW, frame, radius=9)
        elif frame.collidepoint(mouse_pos):
            self.paint.rect(c.CHALK_DIM, frame, radius=9)
        self.buttons.append(Button(rect=frame, label="", value=value))
