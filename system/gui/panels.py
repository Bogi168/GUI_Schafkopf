"""Everything that asks or tells the player something: the slates laid on the table.

Questions about the hand leave the hand itself visible, so the player can
look at their cards while deciding.
"""

from __future__ import annotations

import re
from typing import TYPE_CHECKING

import pygame

from card_classes.Cards import Card, Color, Type
from system.gui import constants as c
from system.gui.cards import draw_card_face
from system.gui.images import slate, suit_image
from system.gui.painter import Painter, fit_text, line_height, text_width
from system.gui.widgets import Button, TextInput, wrap_text
from system.Renderer import PlayAgainDecision
from system.translations import Language, Phrase

if TYPE_CHECKING:
    from system.gui.state import PendingRequest, TableState

_SUIT_ORDER = (Color.EICHEL, Color.GRUEN, Color.HERZ, Color.SCHELLEN)
_SCREEN_CENTER_X = c.WINDOW_WIDTH // 2


def question_text(pending: PendingRequest, title: str) -> str:
    """The question without the console's "Name:" prefix and "(Y/N):" suffix.
    `title` is the translated title of the request."""

    text = title.strip().removeprefix(f"{pending.player_name}:").strip()
    text = re.sub(r"\s*\([YJ]/N\)[:\s]*$", "", text)
    if pending.kind == "yes_no" and not text.endswith("?"):
        text += "?"
    return text


class Panels:
    """Draws dialogs and records their buttons."""

    def __init__(
        self, paint: Painter, fonts: c.Fonts, state: TableState, text_input: TextInput
    ) -> None:
        self.paint = paint
        self.fonts = fonts
        self.state = state
        self.text_input = text_input
        self.buttons: list[Button] = []
        self.menu_buttons: list[Button] = []
        self.language_buttons: list[Button] = []
        self.name_editor_buttons: list[Button] = []
        # Where the human's name, its button and marks end, set by TableView.
        self.human_seat_right = 0

    def reset(self) -> None:
        self.buttons = []
        self.menu_buttons = []
        self.language_buttons = []
        self.name_editor_buttons = []

    def _slate(self, width: int, height: int, center: tuple[int, int]) -> pygame.Rect:
        # Even sizes keep the cached slate and its rect aligned.
        rect = pygame.Rect(0, 0, width + width % 2, height + height % 2)
        rect.center = center
        self.paint.shadow(rect)
        self.paint.image(slate(*rect.size), rect.center)
        return rect

    def _button(self, button: Button, mouse_pos: tuple[int, int]) -> None:
        button.draw(self.paint, self.fonts, mouse_pos)
        self.buttons.append(button)

    def _t(self, text: str) -> str:
        return self.state.translate(text)

    def _language_buttons(
        self, topright: tuple[int, int], mouse_pos: tuple[int, int]
    ) -> None:
        """One button per language, replacing those drawn before."""

        width, height = c.LANGUAGE_BUTTON_SIZE
        self.language_buttons = []
        for index, language in enumerate(reversed(Language)):
            button = Button(
                rect=pygame.Rect(
                    topright[0] - width - index * (width + 12), topright[1], width, height
                ),
                label=language.value,
                value=language,
                primary=language is self.state.language,
            )
            button.draw(self.paint, self.fonts, mouse_pos)
            self.language_buttons.append(button)

    def _wrap(self, text: str, font: pygame.font.Font, width: int) -> list[str]:
        return wrap_text(text, font, width * c.RENDER_SCALE)

    # ------------------------------------------------------------------
    # before the match
    # ------------------------------------------------------------------
    def draw_setup(self, pending: PendingRequest, mouse_pos: tuple[int, int]) -> None:
        # The best hand there is: all four Ober, highest on top.
        size = (132, 204)
        for index, color in enumerate(reversed(_SUIT_ORDER)):
            rect = pygame.Rect((0, 0), size)
            offset = index - 1.5
            x, y = c.SETUP_CARDS_CENTER
            rect.center = (round(x + offset * c.SETUP_CARDS_STEP), round(y + offset**2 * 9))
            card = Card(card_color=color, card_type=Type.OBER)
            angle = round(-offset * 9)
            draw_card_face(
                self.paint,
                rect,
                card,
                self.fonts,
                self.state.language,
                angle=angle,
                card_set=self.state.design.card_set,
            )
        self.paint.text("Schafkopf", self.fonts.hero, c.CHALK, c.SETUP_TITLE_POS)

        if pending.kind == "continue_match":
            self._draw_continue_match(pending, mouse_pos)
        elif pending.kind == "player_name":
            self._draw_player_name(mouse_pos)
        elif pending.kind == "games":
            self._draw_games(mouse_pos)
        else:
            self._draw_prices(mouse_pos)
        self._language_buttons(c.LANGUAGE_BUTTONS_TOPRIGHT, mouse_pos)

    def _draw_continue_match(
        self, pending: PendingRequest, mouse_pos: tuple[int, int]
    ) -> None:
        rect = self._slate(520, 250, c.SETUP_CONTINUE_CENTER)
        self.paint.text(
            fit_text(self._t(pending.title), self.fonts.heading, rect.width - 60),
            self.fonts.heading,
            c.CHALK,
            (rect.centerx, rect.top + 50),
        )
        for index, (label, value) in enumerate(pending.options):
            self._button(
                Button(
                    rect=pygame.Rect(rect.centerx - 140, rect.top + 92 + index * 64, 280, 50),
                    label=self._t(label),
                    value=value,
                    primary=value is True,
                ),
                mouse_pos,
            )

    def _draw_player_name(self, mouse_pos: tuple[int, int]) -> None:
        rect = self._slate(480, 230, c.SETUP_NAME_CENTER)
        self.paint.text(
            self._t("What is your name?"),
            self.fonts.heading,
            c.CHALK,
            (rect.centerx, rect.top + 46),
        )
        self.text_input.rect = pygame.Rect(rect.centerx - 160, rect.top + 74, 320, 52)
        self.text_input.draw(self.paint, self.fonts)
        self._button(
            Button(
                rect=pygame.Rect(rect.centerx - 90, rect.bottom - 76, 180, 48),
                label=self._t("Sit down"),
                enabled=bool(self.text_input.text.strip()),
                primary=True,
            ),
            mouse_pos,
        )

    def _draw_games(self, mouse_pos: tuple[int, int]) -> None:
        button_w, button_h, gap, columns = 172, 42, 10, 4
        rect = self._slate(780, 384, c.SETUP_GAMES_CENTER)
        self.paint.text(
            self._t("What may be played?"),
            self.fonts.heading,
            c.CHALK,
            (rect.centerx, rect.top + 42),
        )
        hint = "Click a game to cross it out or bring it back. This goes for you and the bots."
        if c.IS_PHONE:
            hint = "Tap a game to cross it out or bring it back. This goes for you and the bots."
        self.paint.text(
            self._t(hint),
            self.fonts.small,
            c.CHALK_DIM,
            (rect.centerx, rect.top + 74),
        )
        games = self.state.settings_games
        for index, game in enumerate(games):
            row, column = divmod(index, columns)
            in_row = min(columns, len(games) - row * columns)
            row_width = in_row * (button_w + gap) - gap
            button = Button(
                rect=pygame.Rect(
                    rect.centerx - row_width // 2 + column * (button_w + gap),
                    rect.top + 98 + row * (button_h + gap),
                    button_w,
                    button_h,
                ),
                label=self._t(game.name),
                value=game,
                crossed_out=game in self.state.settings_barred_games,
            )
            self._button(button, mouse_pos)
        self._button(
            Button(
                rect=pygame.Rect(rect.centerx - 100, rect.bottom - 70, 200, 48),
                label=self._t("Continue"),
                value="continue",
                # Without any game every hand would be thrown in.
                enabled=len(self.state.settings_barred_games) < len(games),
                primary=True,
            ),
            mouse_pos,
        )

    def _draw_prices(self, mouse_pos: tuple[int, int]) -> None:
        prices = self.state.settings_prices or {}
        rect = self._slate(620, 350, c.SETUP_PRICES_CENTER)
        left, right = rect.left + 40, rect.right - 40
        self.paint.text(
            self._t("What are you playing for?"),
            self.fonts.heading,
            c.CHALK,
            (left, rect.top + 38),
            "midleft",
        )
        for row, (label, step, purpose) in enumerate(c.STAKE_FIELDS):
            y = rect.top + 84 + row * 52
            self.paint.text(self._t(label), self.fonts.name, c.CHALK, (left, y), "midleft")
            self.paint.text(
                self._t(purpose), self.fonts.small, c.CHALK_DIM, (left + 66, y + 1), "midleft"
            )
            minus = pygame.Rect(right - 164, y - 21, 42, 42)
            plus = pygame.Rect(right - 42, y - 21, 42, 42)
            self._button(Button(rect=minus, label="−", value=("price", label, -step)), mouse_pos)
            self._button(Button(rect=plus, label="+", value=("price", label, step)), mouse_pos)
            self.paint.text(
                f"{prices.get(label, 0)}¢", self.fonts.heading, c.CHALK, (right - 82, y)
            )
        self._draw_ramsch_limit(left, right, rect.top + 84 + len(c.STAKE_FIELDS) * 52, mouse_pos)
        start = pygame.Rect(rect.centerx - 100, rect.bottom - 70, 200, 48)
        self._button(
            Button(
                rect=start, label=self._t("Start game"), value="start_game", primary=True
            ),
            mouse_pos,
        )

    def _draw_ramsch_limit(
        self, left: int, right: int, y: int, mouse_pos: tuple[int, int]
    ) -> None:
        """Unlimited or limited; the amount only shows up for a limit."""

        limit = self.state.settings_ramsch_limit
        self.paint.text(
            self._t("Ramsch limit"), self.fonts.name, c.CHALK, (left, y), "midleft"
        )
        choices = (("Unlimited", "off", limit is None), ("Limited", "on", limit is not None))
        for index, (label, change, chosen) in enumerate(choices):
            rect = pygame.Rect(left + 130 + index * 112, y - 21, 104, 42)
            value = ("ramsch_limit", change)
            button = Button(rect=rect, label=self._t(label), value=value, primary=chosen)
            self._button(button, mouse_pos)
        if limit is None:
            return
        for label, change, x in (("−", "down", right - 164), ("+", "up", right - 42)):
            rect = pygame.Rect(x, y - 21, 42, 42)
            self._button(Button(rect=rect, label=label, value=("ramsch_limit", change)), mouse_pos)
        self.paint.text(f"{limit}¢", self.fonts.heading, c.CHALK, (right - 82, y))

    # ------------------------------------------------------------------
    # during the match
    # ------------------------------------------------------------------
    def draw_table_dialogs(self, mouse_pos: tuple[int, int]) -> None:
        state = self.state
        pending = state.pending
        if state.choice_announcement:
            self._draw_announcement(
                state.choice_announcement,
                state.choice_announcement_detail,
                state.choice_announcement_detail_color,
            )
        elif state.message and pending is None:
            self._draw_announcement(state.message)

        if state.game_result is not None:
            self._draw_result(mouse_pos)
        elif pending is None or state.show_previous_round:
            return
        elif pending.kind == "card":
            self._draw_card_prompt(pending)
        elif pending.kind == "play_again":
            self._draw_question(
                self._t(state.message or "Another round?"), pending, mouse_pos
            )
        else:
            question = question_text(pending, self._t(pending.title))
            self._draw_question(question, pending, mouse_pos)

    def _draw_card_prompt(self, pending: PendingRequest) -> None:
        amount = len(pending.legal_mask or [])
        text: str = Phrase(pending.title)
        if amount > 1 and c.IS_PHONE:
            text = Phrase("{question}: tap it", question=text)
        elif amount > 1:
            text = Phrase(
                "{question}: click it or press 1 to {amount}", question=text, amount=amount
            )
        text = self._t(text)
        # In the middle, unless a long name reaches that far.
        half = text_width(text, self.fonts.name) // 2
        x = max(c.TABLE_CENTER_X, self.human_seat_right + 16 + half)
        self.paint.text(text, self.fonts.name, c.CHALK, (x, c.SEAT_NAME_POS[c.BOTTOM][1]))

    def _draw_question(
        self, question: str, pending: PendingRequest, mouse_pos: tuple[int, int]
    ) -> None:
        button_w, button_h, gap = 176, 50, 14
        amount = len(pending.options)
        # Many games to choose from would reach down to the player's cards.
        most_columns = 4 if amount > 9 else 3
        columns = 2 if amount in (2, 4) else min(most_columns, max(1, amount))
        rows = (amount + columns - 1) // columns
        grid_width = columns * (button_w + gap) - gap

        width = max(480, grid_width + 80)
        lines = self._wrap(question, self.fonts.heading, width - 80)
        row_height = line_height(self.fonts.heading)
        height = 34 + len(lines) * row_height + 20 + rows * (button_h + gap) - gap + 36
        rect = self._slate(width, height, c.QUESTION_CENTER)

        y = rect.top + 34
        for line in lines:
            self.paint.text(line, self.fonts.heading, c.CHALK, (rect.centerx, y), "midtop")
            y += row_height
        y += 20
        for index, (label, value) in enumerate(pending.options):
            row, column = divmod(index, columns)
            in_row = min(columns, amount - row * columns)
            row_width = in_row * (button_w + gap) - gap
            self._button(
                Button(
                    rect=pygame.Rect(
                        rect.centerx - row_width // 2 + column * (button_w + gap),
                        y + row * (button_h + gap),
                        button_w,
                        button_h,
                    ),
                    label=self._t(label),
                    value=value,
                    image=suit_image(value, 32) if pending.kind == "color" else None,
                    primary=value is PlayAgainDecision.PLAY_AGAIN,
                ),
                mouse_pos,
            )

    def _draw_announcement(
        self, text: str, detail: str | None = None, detail_color: Color | None = None
    ) -> None:
        font = self.fonts.announcement
        lines = self._wrap(self._t(text), font, 620)
        detail = None if detail is None else self._t(detail)
        row_height = line_height(font)
        text_widths = [text_width(line, font) for line in lines]
        detail_width = 0
        if detail is not None:
            detail_width = text_width(detail, self.fonts.heading) + (52 if detail_color else 0)
        width = max([*text_widths, detail_width])
        height = 56 + len(lines) * row_height + (56 if detail is not None else 0)
        rect = self._slate(width + 96, height, c.CENTER)

        y = rect.top + 24
        for line in lines:
            self.paint.text(line, font, c.CHALK, (rect.centerx, y), "midtop")
            y += row_height
        if detail is not None:
            x = rect.centerx - detail_width / 2
            y += 28
            if detail_color is not None:
                self.paint.image(suit_image(detail_color, 40), (x + 20, y))
                x += 52
            self.paint.text(detail, self.fonts.heading, c.CHALK, (x, y), "midleft")

    # ------------------------------------------------------------------
    # result
    # ------------------------------------------------------------------
    def _draw_result(self, mouse_pos: tuple[int, int]) -> None:
        result = self.state.game_result
        assert result is not None
        breakdown = [line for line in result.game_value_breakdown.split("\n") if line.strip()]
        count_height = (
            len(result.most_point_teams) * c.RESULT_TEAM_ROW
            + len(breakdown) * c.RESULT_PRICE_ROW
            + 72
        )
        rows_height = max(count_height, len(result.players) * c.RESULT_PLAYER_ROW)
        height = c.RESULT_TOP + rows_height + c.RESULT_BOTTOM
        # Narrow enough to lie between the coasters of the left and right bot.
        rect = self._slate(700, height, c.RESULT_CENTER)
        left, middle, right = rect.left + 40, rect.left + 372, rect.right - 40

        names = [player.player_name for player in result.winners]
        if not names:
            headline: str = Phrase("No winner this round")
        elif len(names) == 1:
            headline = Phrase("{player} wins", player=names[0])
        else:
            headline = Phrase(
                "{players} and {last} win", players=", ".join(names[:-1]), last=names[-1]
            )
        self.paint.text(
            fit_text(self._t(headline), self.fonts.announcement, right - left),
            self.fonts.announcement,
            c.CHALK_YELLOW,
            (left, rect.top + c.RESULT_TOP // 2 - 2),
            "midleft",
        )

        # Left: the count, then how the price came about.
        y = rect.top + c.RESULT_TOP
        for team in result.most_point_teams:
            members = ", ".join(player.player_name for player in team.players)
            self.paint.text(
                self._t(Phrase("{points} points", points=team.points)),
                self.fonts.heading,
                c.CHALK,
                (left, y),
                "midleft",
            )
            self.paint.text(
                fit_text(members, self.fonts.body, middle - left - 152),
                self.fonts.body,
                c.CHALK,
                (left + 106, y + 1),
                "midleft",
            )
            y += c.RESULT_TEAM_ROW
        y += 12
        column_right = middle - 46
        for line in breakdown:
            label, _, value = line.partition(":")
            label = self._t(label.strip())
            self.paint.text(label, self.fonts.body, c.CHALK, (left, y), "midleft")
            value = " ".join(value.split()).replace("*", "×").replace(" cents", "¢")
            self.paint.text(value, self.fonts.body, c.CHALK, (column_right, y), "midright")
            y += c.RESULT_PRICE_ROW
        y += 2
        self.paint.lines(c.CHALK, [(left, y), (column_right, y)], 1.5)
        self.paint.text(
            self._t("Game value"), self.fonts.heading, c.CHALK, (left, y + 28), "midleft"
        )
        self.paint.text(
            f"{result.game_value}¢", self.fonts.title, c.CHALK, (column_right, y + 28), "midright"
        )

        # Right: who won or lost, and where everyone stands now.
        money_moved = bool(names) and len(names) != len(result.players)
        winner_ids = {id(player) for player in result.winners}
        y = rect.top + c.RESULT_TOP
        for player in result.players:
            won = id(player) in winner_ids
            self.paint.text(
                fit_text(player.player_name, self.fonts.name, 130),
                self.fonts.name,
                c.CHALK,
                (middle, y),
                "midleft",
            )
            if money_moved:
                self.paint.text(
                    self._t("won" if won else "lost"),
                    self.fonts.body,
                    c.CHALK_GREEN if won else c.CHALK_RED,
                    (middle + 142, y),
                    "midleft",
                )
            amount = f"{player.money}¢".replace("-", "−")
            self.paint.text(amount, self.fonts.heading, c.CHALK, (right, y), "midright")
            y += c.RESULT_PLAYER_ROW

        pending = self.state.pending
        if pending is None or pending.kind != "play_again":
            return
        button_w, gap = 176, 16
        x = rect.centerx - (len(pending.options) * (button_w + gap) - gap) // 2
        for label, value in pending.options:
            self._button(
                Button(
                    rect=pygame.Rect(x, rect.bottom - c.RESULT_BOTTOM + 16, button_w, 50),
                    label=self._t(label),
                    value=value,
                    primary=value is PlayAgainDecision.PLAY_AGAIN,
                ),
                mouse_pos,
            )
            x += button_w + gap

    # ------------------------------------------------------------------
    # menu, name, farewell, errors
    # ------------------------------------------------------------------
    def draw_menu(self, mouse_pos: tuple[int, int]) -> None:
        self.paint.veil(170)
        entries = [("Resume", "resume"), ("Players and design", "design"), ("Quit", "quit")]
        if self.state.match_running:
            entries.insert(2, ("New match", "new_match"))
        height = 142 + len(entries) * 64
        rect = self._slate(440, height, (_SCREEN_CENTER_X, c.WINDOW_HEIGHT // 2))
        self.paint.text(
            self._t("Menu"), self.fonts.title, c.CHALK, (rect.left + 40, rect.top + 56), "midleft"
        )
        self._language_buttons((rect.right - 40, rect.top + 35), mouse_pos)
        for index, (label, value) in enumerate(entries):
            button = Button(
                rect=pygame.Rect(rect.left + 40, rect.top + 104 + index * 64, 360, 50),
                label=self._t(label),
                value=value,
                primary=value == "resume",
            )
            button.draw(self.paint, self.fonts, mouse_pos)
            self.menu_buttons.append(button)

    def draw_name_editor(self, mouse_pos: tuple[int, int]) -> None:
        self.paint.veil(170)
        rect = self._slate(480, 246, c.NAME_EDITOR_CENTER)
        self.paint.text(
            self._t(
                "Change your name"
                if self.state.name_editor_seat == c.BOTTOM
                else "Change the name"
            ),
            self.fonts.heading,
            c.CHALK,
            (rect.centerx, rect.top + 46),
        )
        self.text_input.rect = pygame.Rect(rect.centerx - 160, rect.top + 74, 320, 52)
        self.text_input.draw(self.paint, self.fonts)
        for left, label, value in (
            (rect.left + 60, "Cancel", "cancel"),
            (rect.right - 230, "Save", "save"),
        ):
            is_save = value == "save"
            button = Button(
                rect=pygame.Rect(left, rect.bottom - 82, 170, 48),
                label=self._t(label),
                value=value,
                enabled=not is_save or bool(self.text_input.text.strip()),
                primary=is_save,
            )
            button.draw(self.paint, self.fonts, mouse_pos)
            self.name_editor_buttons.append(button)

    def draw_farewell(self, message: str) -> None:
        rect = self._slate(720, 300, (_SCREEN_CENTER_X, c.WINDOW_HEIGHT // 2))
        for index, color in enumerate(_SUIT_ORDER):
            center = (rect.centerx + (index - 1.5) * 74, rect.top + 76)
            self.paint.image(suit_image(color, 54), center)
        text = self._t(message)
        self.paint.text(text, self.fonts.announcement, c.CHALK, (rect.centerx, rect.top + 156))
        self.paint.text(
            self._t("See you next time!"),
            self.fonts.heading,
            c.CHALK_DIM,
            (rect.centerx, rect.top + 218),
        )

    def draw_error(self, message: str) -> None:
        message = self._t(message)
        width = text_width(message, self.fonts.name) + 60
        rect = self._slate(width, 70, (c.TABLE_CENTER_X, c.WINDOW_HEIGHT - 50))
        self.paint.text(message, self.fonts.name, c.CHALK_RED, rect.center)
