"""Draws the inn table: seats, cards, trick, animations and the side slate.

GUIRenderer owns the Renderer interface and the request/response plumbing;
TableView only reads `state` (under the shared lock) and draws to `screen`.
Dialogs live in panels.py. `draw()` also records the interactive elements it
drew; GUIRenderer's input handlers read them back via `hit_test()`,
`text_input_value`, `handle_text_input_event()` and `reset_text_input()`.
"""

from __future__ import annotations

import math
import threading
import time
from functools import partial
from typing import TYPE_CHECKING, NamedTuple

import pygame

from system.gui import constants as c
from system.gui.cards import card_size, draw_card_back, draw_card_face
from system.gui.design_view import DesignView
from system.gui.images import pencil, portrait, slate, suit_image, table_top
from system.gui.painter import Painter, fit_text, text_width
from system.gui.panels import Panels
from system.gui.widgets import Button, TextInput
from system.translations import Phrase

if TYPE_CHECKING:
    from card_classes.Cards import Card
    from system.gui.state import PlayedCardEntry, TableState

# How often per second the highlight of whose turn it is changes.
PULSE_STEPS = 20

SETUP_SCREENS = ("continue_match", "player_name", "games", "prices")


class HitTestTargets(NamedTuple):
    """The interactive elements drawn during the last `draw()` call."""

    buttons: list[Button]
    card_rects: list[pygame.Rect]
    previous_round_button: Button | None
    menu_button: Button | None
    menu_buttons: list[Button]
    language_buttons: list[Button]
    edit_name_button: Button | None
    name_editor_buttons: list[Button]
    design_buttons: list[Button]


def _progress(start_time: float, duration: float) -> float:
    return max(0.0, min(1.0, (time.time() - start_time) / duration))


def pulse_step() -> int:
    """Changes whenever the pulsing highlight does. That is often enough to
    look smooth, and saves a phone from drawing all the time."""

    return int(time.time() * PULSE_STEPS)


def _ease_out(progress: float) -> float:
    return 1 - (1 - progress) ** 2


def _between(
    start: tuple[float, float], end: tuple[float, float], amount: float
) -> tuple[float, float]:
    return (start[0] + (end[0] - start[0]) * amount, start[1] + (end[1] - start[1]) * amount)


class TableView:
    """Draws the table for the current `TableState` onto `screen`."""

    def __init__(
        self,
        screen: pygame.Surface,
        fonts: c.Fonts,
        state: TableState,
        lock: threading.RLock,
    ) -> None:
        self.paint = Painter(screen)
        self.fonts = fonts
        self.state = state
        self.lock = lock
        self._text_input = TextInput(rect=pygame.Rect(0, 0, 1, 1))
        self._panels = Panels(self.paint, fonts, state, self._text_input)
        self._design_view = DesignView(self.paint, fonts, state)
        self._card_rects: list[pygame.Rect] = []
        self._previous_round_button: Button | None = None
        self._menu_button: Button | None = None
        self._edit_name_button: Button | None = None

    # ------------------------------------------------------------------
    # what the input handlers need
    # ------------------------------------------------------------------
    def hit_test(self) -> HitTestTargets:
        """Returns the interactive elements drawn during the last `draw()` call."""

        return HitTestTargets(
            buttons=self._panels.buttons,
            card_rects=self._card_rects,
            previous_round_button=self._previous_round_button,
            menu_button=self._menu_button,
            menu_buttons=self._panels.menu_buttons,
            language_buttons=self._panels.language_buttons,
            edit_name_button=self._edit_name_button,
            name_editor_buttons=self._panels.name_editor_buttons,
            design_buttons=self._design_view.buttons,
        )

    @property
    def text_input_value(self) -> str:
        return self._text_input.text.strip().capitalize()

    @property
    def text_input_as_written(self) -> str:
        return self._text_input.text.strip()

    @property
    def text_input_rect(self) -> pygame.Rect:
        return self._text_input.rect

    @property
    def text_input_look(self) -> tuple[str, bool]:
        return (self._text_input.text, self._text_input.is_cursor_visible)

    def reset_text_input(self, text: str = "") -> None:
        self._text_input.text = text

    def handle_text_input_event(self, event: pygame.event.Event) -> bool:
        """Updates the text input on key events. Returns True if Enter was pressed with non-empty text."""

        return self._text_input.handle_event(event)

    # ------------------------------------------------------------------
    # frame
    # ------------------------------------------------------------------
    def draw(self, mouse_pos: tuple[int, int]) -> None:
        self._card_rects = []
        self._previous_round_button = None
        self._menu_button = None
        self._edit_name_button = None
        self._panels.reset()
        self._design_view.reset()
        with self.lock:
            state = self.state
            if state.is_changing_screen:
                # The last picture stays until there is a new one to show.
                return
            self.draw_bare_table()
            if state.design_open:
                self._design_view.draw(mouse_pos)
                if state.name_editor_open:
                    self._panels.draw_name_editor(mouse_pos)
                return

            pending = state.pending
            if state.farewell is not None:
                self._panels.draw_farewell(state.farewell)
            elif pending is not None and pending.kind in SETUP_SCREENS:
                self._panels.draw_setup(pending, mouse_pos)
                self._draw_menu_button(mouse_pos)
            else:
                self._draw_table(mouse_pos)
                self._panels.draw_table_dialogs(mouse_pos)
                self._draw_side_slate(mouse_pos)

            if state.game_error:
                self._panels.draw_error(state.game_error)
            if state.name_editor_open:
                self._panels.draw_name_editor(mouse_pos)
            if state.menu_open:
                self._panels.draw_menu(mouse_pos)

    def draw_bare_table(self) -> None:
        self.paint.background(partial(table_top, self.state.design.table))

    def _draw_table(self, mouse_pos: tuple[int, int]) -> None:
        for seat in (c.LEFT, c.TOP, c.RIGHT):
            self._draw_bot_seat(seat)
        self._draw_human_seat(mouse_pos)
        if self.state.show_previous_round:
            self._draw_previous_round()
        else:
            self._draw_center()
        self._draw_card_slide()
        self._draw_shuffle()
        self._draw_dealing_card()
        self._draw_swap_animation()

    def _draw_card_face(
        self, rect: pygame.Rect, card: Card, dim: bool = False, angle: int = 0
    ) -> None:
        draw_card_face(
            self.paint,
            rect,
            card,
            self.fonts,
            self.state.language,
            dim=dim,
            angle=angle,
            card_set=self.state.design.card_set,
        )

    def _draw_card_back(self, center: tuple[float, float], angle: int = 0) -> None:
        draw_card_back(self.paint, center, angle, self.state.design.card_back)

    # ------------------------------------------------------------------
    # seats
    # ------------------------------------------------------------------
    def _seat_highlight(self, seat: int) -> tuple[int, int, int] | None:
        """Yellow for the trick winner, a pulsing chalk white for whose turn it is."""

        if self.state.trick_winner_seat == seat:
            return c.CHALK_YELLOW
        if self.state.active_seat == seat:
            level = 0.75 + 0.25 * math.sin(pulse_step() / PULSE_STEPS * 4.5)
            return tuple(int(channel * level) for channel in c.CHALK)
        return None

    def _draw_bot_seat(self, seat: int) -> None:
        center = c.SEAT_AVATAR_POS[seat]
        amount = self.state.hand_sizes[seat]
        for index in range(amount):
            direction = c.SEAT_FAN_DIRECTION[seat] + (index - (amount - 1) / 2) * c.FAN_STEP
            angle = math.radians(direction)
            position = (
                center[0] + c.SEAT_FAN_RADIUS[seat] * math.cos(angle),
                center[1] + c.SEAT_FAN_RADIUS[seat] * math.sin(angle),
            )
            self._draw_card_back(position, angle=round(-direction - 90))

        name = self.state.seat_names[seat]
        radius = c.COASTER_RADIUS
        highlight = self._seat_highlight(seat)
        if highlight is not None:
            self.paint.circle(highlight, center, radius + 7)
        self.paint.circle(c.OAK_DARK, (center[0], center[1] + 2), radius + 2)
        self.paint.circle(c.CARD_FACE, center, radius)
        self.paint.circle(c.BAVARIAN_BLUE, center, radius - 3, width=2)
        picture = self.state.design.bot_pictures[seat - 1]
        self.paint.image(portrait(seat, picture, radius - 7), center)

        anchor = "midleft" if seat == c.TOP else "center"
        name = fit_text(name, self.fonts.name, c.SEAT_NAME_MAX_WIDTH)
        self.paint.text(name, self.fonts.name, c.CHALK, c.SEAT_NAME_POS[seat], anchor)
        x, y = center
        self._draw_lamp(seat, (x + c.LAMP_OFFSET[0], y + c.LAMP_OFFSET[1]))
        if seat in self.state.doubler_seats:
            dx, dy = c.DOUBLE_MARK_OFFSET
            self._draw_double_mark((x + dx, y + dy))
        if seat in self.state.shooter_seats:
            dx, dy = c.SHOT_MARK_OFFSET
            self._draw_shot_mark((x + dx, y + dy))

    def _draw_lamp(self, seat: int, center: tuple[int, int]) -> None:
        """Whether a bot wants to play: dots while undecided, then a tick or a cross."""

        lamp = self.state.game_choice_lamps.get(seat)
        if lamp is None:
            return
        x, y = center
        self._draw_mark_disc(center, c.LAMP_COLORS[lamp])
        if lamp == "pending":
            for offset in (-6, 0, 6):
                self.paint.circle(c.WHITE, (x + offset, y), 2)
        elif lamp == "yes":
            self.paint.lines(c.WHITE, [(x - 6, y), (x - 1, y + 5), (x + 6, y - 5)], 3)
        else:
            self.paint.lines(c.WHITE, [(x - 5, y - 5), (x + 5, y + 5)], 3)
            self.paint.lines(c.WHITE, [(x - 5, y + 5), (x + 5, y - 5)], 3)

    def _draw_mark_disc(self, center: tuple[int, int], color: tuple[int, int, int]) -> None:
        self.paint.circle(c.CARD_FACE, center, 15)
        self.paint.circle(color, center, 13)

    def _draw_double_mark(self, center: tuple[int, int]) -> None:
        """This player doubled the game value."""

        self._draw_mark_disc(center, c.DOUBLE_MARK_COLOR)
        self.paint.text("×2", self.fonts.mark, c.TEXT_DARK, center)

    def _draw_shot_mark(self, center: tuple[int, int]) -> None:
        """Crosshairs: this player shot, or shot back."""

        x, y = center
        self._draw_mark_disc(center, c.SHOT_MARK_COLOR)
        self.paint.circle(c.WHITE, center, 7, width=2)
        for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            self.paint.lines(
                c.WHITE, [(x + 4 * dx, y + 4 * dy), (x + 10 * dx, y + 10 * dy)], 2
            )

    def _draw_human_seat(self, mouse_pos: tuple[int, int]) -> None:
        name = self.state.seat_names[c.BOTTOM] or self.state.translate("You")
        name = fit_text(name, self.fonts.name, 184)
        x, y = c.SEAT_NAME_POS[c.BOTTOM]
        highlight = self._seat_highlight(c.BOTTOM)
        width = text_width(name, self.fonts.name)
        if highlight is not None:
            self.paint.rect(highlight, pygame.Rect(x, y - 16, width + 24, 32), radius=16)
        color = c.CHALK if highlight is None else c.TEXT_DARK
        self.paint.text(name, self.fonts.name, color, (x + 12, y), "midleft")
        self._draw_edit_name_button((x + width + 44, y), mouse_pos)
        mark_x = x + width + 82
        if c.BOTTOM in self.state.doubler_seats:
            self._draw_double_mark((mark_x, y))
            mark_x += 36
        if c.BOTTOM in self.state.shooter_seats:
            self._draw_shot_mark((mark_x, y))
            mark_x += 36
        self._panels.human_seat_right = mark_x - 21

        cards = self.state.human_hand
        rects = self._hand_card_rects(len(cards))
        pending = self.state.pending
        legal_mask = pending.legal_mask if pending and pending.kind == "card" else None

        for index, (card, rect) in enumerate(zip(cards, rects)):
            draw_rect = rect
            legal = legal_mask is None or legal_mask[index]
            if not legal:
                draw_rect = rect.move(0, c.HAND_ILLEGAL_DROP)
            elif legal_mask is not None and rect.collidepoint(mouse_pos):
                draw_rect = rect.move(0, -c.HAND_HOVER_LIFT)
                self.paint.rect(c.CHALK_YELLOW, draw_rect.inflate(8, 8), radius=11)
            self._draw_card_face(draw_rect, card, dim=not legal)

        if legal_mask is not None:
            # Clicks are tested against the resting position: the cursor stays
            # inside it while a card is drawn lifted.
            self._card_rects = rects

    def _draw_edit_name_button(
        self, center: tuple[int, int], mouse_pos: tuple[int, int]
    ) -> None:
        rect = pygame.Rect(0, 0, c.EDIT_NAME_BUTTON_SIZE, c.EDIT_NAME_BUTTON_SIZE)
        rect.center = center
        hovered = rect.collidepoint(mouse_pos)
        if hovered:
            self.paint.circle(c.CHALK, center, 15)
        else:
            self.paint.circle(c.CHALK_DIM, center, 15, width=1)
        self.paint.image(pencil(c.TEXT_DARK if hovered else c.CHALK, 17), center)
        self._edit_name_button = Button(rect=rect, label="")

    # ------------------------------------------------------------------
    # middle of the table
    # ------------------------------------------------------------------
    def _draw_played_card(
        self, entry: PlayedCardEntry, center: tuple[float, float] | None = None
    ) -> None:
        rect = self._center_card_rect(entry.seat)
        if center is not None:
            rect.center = (round(center[0]), round(center[1]))
        self._draw_card_face(rect, entry.card, angle=c.CENTER_CARD_TILT[entry.seat])

    def _draw_center(self) -> None:
        collect = self.state.trick_collect
        for entry in self.state.center_cards:
            center = None
            if collect is not None:
                # Accelerate as the cards sweep away to the winner.
                amount = _progress(collect.start_time, collect.duration) ** 2
                start = self._center_card_rect(entry.seat).center
                center = _between(start, self._deal_target(collect.winner_seat), amount)
            self._draw_played_card(entry, center)

    def _draw_previous_round(self) -> None:
        self.paint.veil(150)
        for entry in self.state.previous_round_cards:
            self._draw_played_card(entry)
        self.paint.text(
            self.state.translate(
                "Last trick. Tap anywhere to close."
                if c.IS_PHONE
                else "Last trick. Click anywhere to close."
            ),
            self.fonts.heading,
            c.CHALK,
            (c.TABLE_CENTER_X, c.SEAT_NAME_POS[c.BOTTOM][1] - 12),
        )

    def _draw_shuffle(self) -> None:
        start_time = self.state.shuffle_start_time
        if start_time is None:
            return
        elapsed = time.time() - start_time
        swing = (1 - _progress(start_time, self.state.shuffle_duration)) * 46
        for index in range(8):
            offset = math.sin(elapsed * 9 + index / 8 * math.tau) * swing
            position = (c.CENTER[0] + offset, c.CENTER[1] + index * 2 - 8)
            self._draw_card_back(position, angle=round(offset / 4))

    def _draw_dealing_card(self) -> None:
        dealing = self.state.dealing_card
        if dealing is None:
            return
        amount = _ease_out(_progress(dealing.start_time, dealing.duration))
        self._draw_card_back(_between(c.CENTER, self._deal_target(dealing.seat), amount))

    def _draw_card_slide(self) -> None:
        slide = self.state.sliding_card
        if slide is None:
            return
        amount = _ease_out(_progress(slide.start_time, slide.duration))
        rect = self._center_card_rect(slide.seat)
        center = _between(self._deal_target(slide.seat), rect.center, amount)
        rect.center = (round(center[0]), round(center[1]))
        self._draw_card_face(rect, slide.card, angle=c.CENTER_CARD_TILT[slide.seat])

    def _draw_swap_animation(self) -> None:
        swap = self.state.swap_animation
        if swap is None:
            return
        amount = _ease_out(_progress(swap.start_time, swap.duration))
        a, b = self._deal_target(swap.seat_a), self._deal_target(swap.seat_b)
        self._draw_card_back(_between(a, b, amount))
        self._draw_card_back(_between(b, a, amount))

    # ------------------------------------------------------------------
    # side slate
    # ------------------------------------------------------------------
    def _draw_side_slate(self, mouse_pos: tuple[int, int]) -> None:
        rect = c.SLATE_RECT
        self.paint.shadow(rect)
        self.paint.image(slate(*rect.size), rect.center)
        left, right = rect.left + 26, rect.right - 26

        self._draw_current_game(left, right)

        y = rect.top + 206
        self.paint.lines(c.CHALK_DIM, [(left, y), (right, y)], 1)
        self.paint.text(
            self.state.translate("Balance"),
            self.fonts.heading,
            c.CHALK,
            (left, y + 28),
            "midleft",
        )
        for seat, player in enumerate(self.state.seat_players):
            if player is None:
                continue
            row_y = y + 70 + seat * 36
            amount = f"{player.money}¢".replace("-", "−")
            color = c.CHALK_RED if player.money < 0 else c.CHALK
            amount_width = self.paint.text(
                amount, self.fonts.name, color, (right, row_y), "midright"
            )
            name = fit_text(player.player_name, self.fonts.body, right - left - amount_width - 12)
            self.paint.text(name, self.fonts.body, c.CHALK, (left, row_y), "midleft")

        if self.state.previous_round_cards:
            showing = self.state.show_previous_round
            self._previous_round_button = Button(
                rect=c.PREVIOUS_ROUND_BUTTON_RECT,
                label=self.state.translate(
                    "Hide last trick" if showing else "Show last trick"
                ),
            )
            self._previous_round_button.draw(self.paint, self.fonts, mouse_pos)
        self._draw_menu_button(mouse_pos)

    def _draw_current_game(self, left: int, right: int) -> None:
        state = self.state
        top = c.SLATE_RECT.top
        if state.current_game_mode is None:
            self.paint.text("Schafkopf", self.fonts.title, c.CHALK, (left, top + 48), "midleft")
            for index, color in enumerate(c.SUIT_COLORS):
                self.paint.image(suit_image(color, 34), (left + 18 + index * 50, top + 108))
            return

        name = state.translate(state.current_game_mode)
        fits = text_width(name, self.fonts.title) <= right - left
        font = self.fonts.title if fits else self.fonts.heading
        self.paint.text(name, font, c.CHALK_YELLOW, (left, top + 48), "midleft")
        chooser = state.current_game_mode_chooser_seat
        partner = state.current_game_mode_partner_seat
        if chooser is None:
            who = state.translate("Everyone for themselves")
        else:
            who = state.translate(
                Phrase("{player} plays", player=state.seat_names[chooser])
            )
        lines = [who]
        if chooser is not None and partner is not None:
            names = {
                "player": state.seat_names[chooser],
                "partner": state.seat_names[partner],
            }
            lines = [state.translate(Phrase("{player} plays with {partner}", **names))]
            if text_width(lines[0], self.fonts.body) > right - left:
                with_partner = Phrase("with {partner}", partner=names["partner"])
                lines = [who, state.translate(with_partner)]
        for index, line in enumerate(lines):
            self.paint.text(
                fit_text(line, self.fonts.body, right - left),
                self.fonts.body,
                c.CHALK,
                (left, top + 92 + index * 28),
                "midleft",
            )
        if state.current_game_mode_detail is not None:
            x = left
            if state.current_game_mode_detail_color is not None:
                self.paint.image(
                    suit_image(state.current_game_mode_detail_color, 38), (left + 19, top + 146)
                )
                x += 50
            self.paint.text(
                state.translate(state.current_game_mode_detail),
                self.fonts.name,
                c.CHALK,
                (x, top + 146),
                "midleft",
            )

    def _draw_menu_button(self, mouse_pos: tuple[int, int]) -> None:
        self._menu_button = Button(
            rect=c.MENU_BUTTON_RECT, label=self.state.translate("Menu"), value="open_menu"
        )
        self._menu_button.draw(self.paint, self.fonts, mouse_pos)

    # ------------------------------------------------------------------
    # layout helpers
    # ------------------------------------------------------------------
    def _hand_card_rects(self, amount: int) -> list[pygame.Rect]:
        if amount == 0:
            return []
        width, height = card_size(self.state.design.card_set, c.HAND_CARD_SIZE)
        spacing = min(width + c.HAND_GAP, (c.HAND_MAX_WIDTH - width) // max(1, amount - 1))
        left = c.TABLE_CENTER_X - (spacing * (amount - 1) + width) // 2
        return [pygame.Rect(left + i * spacing, c.HAND_TOP, width, height) for i in range(amount)]

    @staticmethod
    def _center_card_rect(seat: int) -> pygame.Rect:
        rect = pygame.Rect((0, 0), c.CENTER_CARD_SIZE)
        dx, dy = c.CENTER_CARD_OFFSETS[seat]
        rect.center = (c.CENTER[0] + dx, c.CENTER[1] + dy)
        return rect

    @staticmethod
    def _deal_target(seat: int) -> tuple[int, int]:
        if seat == c.BOTTOM:
            return (c.TABLE_CENTER_X, c.HAND_TOP + c.HAND_CARD_SIZE[1] // 2)
        return c.SEAT_HAND_CENTER[seat]
