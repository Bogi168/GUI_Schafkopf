"""A pygame-based Renderer implementation.

Game logic (the background thread running Schafkopf.main) talks to this
class exclusively through the Renderer interface (render_*/ask_* methods).
Those methods only ever mutate `self.state` under `self.lock`. The pygame
event/draw loop runs on the main thread in `run()` and reads `self.state`
to draw the table, never touching game objects directly except for the
read-only `Player.money` attribute used for the live money display.
"""

from __future__ import annotations

import os
import random
import threading
import time
import traceback
from dataclasses import replace
from typing import TYPE_CHECKING, Any, Callable

import pygame

from card_classes.Cards import Color
from system.Renderer import ColorChoiceKind, PlayAgainDecision, Renderer, YesNoKind
from system.gui import constants as c
from system.gui.card_sheets import available_card_sets
from system.gui.pictures import PictureError, PicturePicker, forget_picture, keep_picture
from system.gui.sharp_window import SharpWindow, open_sharp_window
from system.gui.state import (
    CardSlideAnimation,
    DealAnimation,
    PendingRequest,
    PlayedCardEntry,
    SwapAnimation,
    TableState,
    TrickCollectAnimation,
)
from system.gui.table_view import SETUP_SCREENS, TableView, pulse_step
from system.custom_exceptions import MatchAbandonedError
from system.design import DEFAULT_CARD_SET, Design
from system.settings import load_design, load_language, save_design, save_language
from system.text import (
    prompt_ask_for_hochzeit,
    prompt_ask_for_ramsch,
    prompt_ask_player_shoots,
    prompt_ask_player_shoots_back,
    prompt_ask_to_choose_game,
    prompt_ask_to_double_game_value,
    tell_player_chose_game_mode,
    tell_player_doubles_game_value,
    tell_player_hochzeit_partner_decision,
    tell_player_shoots,
    tell_player_wants_to_play,
    words_of_thanks,
)
from system.translations import Phrase

if TYPE_CHECKING:
    from card_classes.Cards import Card
    from game_classes.Game import Game
    from player_classes.Player import Player
    from system.Renderer import GameResult


_YES_NO_PROMPTS: dict[YesNoKind, Callable[[str], str]] = {
    YesNoKind.DOUBLE_GAME_VALUE: prompt_ask_to_double_game_value,
    YesNoKind.CHOOSE_GAME: prompt_ask_to_choose_game,
    YesNoKind.HOCHZEIT: prompt_ask_for_hochzeit,
    YesNoKind.RAMSCH: prompt_ask_for_ramsch,
    YesNoKind.SHOOT: prompt_ask_player_shoots,
    YesNoKind.SHOOT_BACK: prompt_ask_player_shoots_back,
}

_CHOICE_ANNOUNCEMENT_DELAY = 1.6
_FAREWELL_DELAY = 5.0
# A double click on "Quit" must not skip the farewell.
_FAREWELL_MINIMUM = 0.5
_MENU_CHECK_INTERVAL = 0.05
_SHUFFLE_DURATION = 1.0
_DEAL_CARD_DURATION = 0.12
_SWAP_CARD_DURATION = 0.9
_PLAY_SLIDE_DURATION = 0.22
_TRICK_WINNER_HIGHLIGHT = 1.0
_TRICK_COLLECT_DURATION = 0.35


# Android may drop a picture without telling, e.g. when the app comes back.
_LONGEST_PICTURE = 1.0
_SCREEN_IS_LOST = (
    pygame.APP_DIDENTERFOREGROUND,
    pygame.WINDOWEXPOSED,
    pygame.WINDOWSIZECHANGED,
    pygame.RENDER_TARGETS_RESET,
    pygame.RENDER_DEVICE_RESET,
)
# So many pictures are averaged in the log of the Android app.
_LOGGED_PICTURES = 200

# A finger may slide to the right card before it lets go.
_CLICK_EVENT = pygame.MOUSEBUTTONUP if c.IS_PHONE else pygame.MOUSEBUTTONDOWN
_NOWHERE = (-1, -1)
# A canvas this much smaller than the screen is shown as it is, with margins,
# since pixels that aren't scaled are the sharpest.
_BIGGEST_MARGIN = 1.1


class _PictureTimes:
    """Writes to the log how long the pictures of the Android app take."""

    def __init__(self) -> None:
        self._times: list[float] = []

    def __enter__(self) -> None:
        self._start = time.perf_counter()

    def __exit__(self, *_exception: object) -> None:
        self._times.append(time.perf_counter() - self._start)
        if len(self._times) < _LOGGED_PICTURES:
            return
        if c.IS_ANDROID:
            average = sum(self._times) / len(self._times) * 1000
            print(f"Pictures take {average:.1f} ms, at most {max(self._times) * 1000:.0f} ms")
        self._times.clear()


def _android_window_size(screen: tuple[int, int]) -> tuple[int, int]:
    """The size of a window that has the shape of the screen and holds the
    canvas; Android scales it to the size of the screen."""

    canvas_w, canvas_h = c.WINDOW_WIDTH * c.RENDER_SCALE, c.WINDOW_HEIGHT * c.RENDER_SCALE
    # Android may still be turning the picture when the app starts.
    screen_w, screen_h = max(screen), min(screen)
    scale = min(screen_w / canvas_w, screen_h / canvas_h)
    if 1 <= scale <= _BIGGEST_MARGIN:
        return (screen_w, screen_h)
    return (max(canvas_w, round(screen_w / scale)), max(canvas_h, round(screen_h / scale)))


def _open_android_window() -> tuple[pygame.Surface, pygame.Surface]:
    """The window, and the canvas as the part in the middle of it. The table
    fills the margins, too."""

    size = _android_window_size(pygame.display.get_desktop_sizes()[0])
    # Nobody touches the screen while thinking or watching the bots.
    pygame.display.set_allow_screensaver(False)
    window = pygame.display.set_mode(size, pygame.FULLSCREEN | pygame.SCALED)
    rect = pygame.Rect(0, 0, c.WINDOW_WIDTH * c.RENDER_SCALE, c.WINDOW_HEIGHT * c.RENDER_SCALE)
    rect.center = window.get_rect().center
    return window, window.subsurface(rect)


def _next_ramsch_limit(limit: int, up: bool) -> int:
    """The next round amount above or below `limit`."""

    large = limit >= c.RAMSCH_LIMIT_LARGE_STEPS_FROM + (not up)
    step = c.RAMSCH_LIMIT_LARGE_STEP if large else c.RAMSCH_LIMIT_SMALL_STEP
    return (limit // step + 1) * step if up else (limit - 1) // step * step


def _playable_design() -> Design:
    """The design chosen last, as far as its pictures are still there."""

    design = load_design()
    if design.card_set not in available_card_sets():
        design = replace(design, card_set=DEFAULT_CARD_SET)
    return design


class GUIRenderer(Renderer):
    """Renders the table with pygame and collects input from the human player."""

    def __init__(self) -> None:
        pygame.init()
        self._sharp_window: SharpWindow | None = None
        if c.IS_ANDROID:
            self._window, self.canvas = _open_android_window()
        elif sharp := open_sharp_window(
            "Schafkopf",
            (c.WINDOW_WIDTH, c.WINDOW_HEIGHT),
            (c.WINDOW_WIDTH * c.RENDER_SCALE, c.WINDOW_HEIGHT * c.RENDER_SCALE),
        ):
            self._sharp_window, self.canvas = sharp
        else:
            # The real OS window can be freely resized or made fullscreen; the
            # table is always drawn onto a fixed-size canvas and then
            # scaled to fit, so the whole absolute layout stays valid at any size.
            self._window = pygame.display.set_mode(
                (c.WINDOW_WIDTH, c.WINDOW_HEIGHT), pygame.RESIZABLE
            )
            self.canvas = pygame.Surface(
                (c.WINDOW_WIDTH * c.RENDER_SCALE, c.WINDOW_HEIGHT * c.RENDER_SCALE)
            ).convert()
        pygame.display.set_caption("Schafkopf")
        self.clock = pygame.time.Clock()
        self.fonts = c.Fonts()

        # Maps window coordinates to canvas coordinates (set each frame by
        # _present); identity until the first present.
        self._canvas_scale = 1.0
        self._canvas_offset = (0, 0)
        self._fullscreen = False
        self._windowed_size = (c.WINDOW_WIDTH, c.WINDOW_HEIGHT)

        self.lock = threading.RLock()
        self.state = TableState(language=load_language(), design=_playable_design())
        self.table_view = TableView(
            screen=self.canvas, fonts=self.fonts, state=self.state, lock=self.lock
        )

        self._seat_index: dict[int, int] = {}
        # Only used by the main thread, like everything about the design.
        self._picture_picker = PicturePicker()
        self._picture_seat = c.LEFT

        self._input_event = threading.Event()
        self._input_result: Any = None
        # Set by the menu; the game thread notices it at its next pause or
        # question.
        self._match_abandoned = threading.Event()
        # Only used by the game thread.
        self._fast_forward = False

        # Cleared while another app is in front, so that no trick is missed.
        self._in_foreground = threading.Event()
        self._in_foreground.set()
        self._keyboard_open = False
        # What the last picture on the screen of a phone showed, and when.
        self._shown: tuple[Any, ...] | None = None
        self._shown_at = 0.0
        self._pictures = _PictureTimes()

        # When the window closes; set as soon as the farewell is shown.
        self._closing_time: float | None = None

    # ------------------------------------------------------------------
    # entry point
    # ------------------------------------------------------------------
    def run(self, target: Callable[[], None]) -> None:
        """Starts the game logic in a background thread and runs the GUI loop."""

        # Nothing but the bare table until the first page is there.
        self.table_view.draw_bare_table()
        self.state.is_changing_screen = True
        thread = threading.Thread(target=self._run_game, args=(target,), daemon=True)
        thread.start()
        self._main_loop()

    def _run_game(self, target: Callable[[], None]) -> None:
        try:
            target()
        except BaseException:
            traceback.print_exc()
            with self.lock:
                self.state.game_error = "The game crashed - see the console for details."
                self.state.match_running = False
                self.state.is_changing_screen = False
            self._input_event.set()

    def _main_loop(self) -> None:
        running = True
        while running:
            for event in pygame.event.get():
                if event.type in _SCREEN_IS_LOST:
                    self._shown = None
                # Closing the sharp window isn't quitting for SDL: pygame's
                # hidden one is still there.
                if event.type in (pygame.QUIT, pygame.WINDOWCLOSE):
                    running = False
                elif event.type == _CLICK_EVENT and event.button == 1:
                    self._handle_click(self._to_canvas(event.pos))
                elif event.type == pygame.APP_WILLENTERBACKGROUND:
                    self._in_foreground.clear()
                elif event.type == pygame.APP_DIDENTERFOREGROUND:
                    self._in_foreground.set()
                elif event.type == pygame.VIDEORESIZE and not (
                    self._fullscreen or c.IS_ANDROID or self._sharp_window
                ):
                    self._window = pygame.display.set_mode(
                        (event.w, event.h), pygame.RESIZABLE
                    )
                elif event.type == pygame.KEYDOWN and event.key == pygame.K_F11:
                    if not c.IS_ANDROID:
                        self._toggle_fullscreen()
                elif event.type in (pygame.KEYDOWN, pygame.TEXTINPUT):
                    self._handle_key(event)
            self._use_chosen_picture()
            pointer = self._pointer_position()
            if not c.IS_PHONE:
                self.table_view.draw(pointer)
                self._present()
            else:
                if self._is_outdated(pointer):
                    with self._pictures:
                        self.table_view.draw(pointer)
                        self._present()
                self._show_or_hide_keyboard()
            self.clock.tick(c.FPS)
            with self.lock:
                if self._closing_time is not None and time.time() >= self._closing_time:
                    running = False
        self._picture_picker.close()
        pygame.quit()
        os._exit(0)

    def _pointer_position(self) -> tuple[int, int]:
        """Where the mouse is. A finger is only somewhere while it touches the
        screen; afterwards nothing may stay highlighted."""

        if c.IS_PHONE and not pygame.mouse.get_pressed()[0]:
            return _NOWHERE
        if self._sharp_window is not None:
            return self._to_canvas(self._sharp_window.pointer)
        return self._to_canvas(pygame.mouse.get_pos())

    def _is_outdated(self, pointer: tuple[int, int]) -> bool:
        """Whether a new picture would differ from the one on the screen. A
        phone answers faster and saves its battery if it only draws then."""

        look = self.table_view.text_input_look if self._keyboard_open else None
        with self.lock:
            # The game stands still behind the menu.
            is_paused = self.state.menu_open
            pulses = self.state.active_seat is not None and not is_paused
            pulse = pulse_step() if pulses else None
            showing = (pointer, look, pulse, *self.state.snapshot())
            is_animated = self.state.is_animated and not is_paused
        now = time.time()
        is_old = now - self._shown_at >= _LONGEST_PICTURE
        if showing == self._shown and not is_animated and not is_old:
            return False
        self._shown = showing
        self._shown_at = now
        return True

    def _show_or_hide_keyboard(self) -> None:
        """The keyboard of the phone is there as long as a name is written."""

        with self.lock:
            pending = self.state.pending
            asks_name = pending is not None and pending.kind == "player_name"
            # The editor also opens above the design screen, a part of the menu.
            is_needed = self.state.name_editor_open or (
                asks_name and not self.state.menu_open
            )
        if is_needed and not self._keyboard_open:
            self._open_keyboard()
        elif self._keyboard_open and not is_needed:
            pygame.key.stop_text_input()
        self._keyboard_open = is_needed

    def _open_keyboard(self) -> None:
        # Android moves the picture up unless the text is above the keyboard.
        rect = self.table_view.text_input_rect
        left, top = self._canvas_offset
        scale = self._canvas_scale
        pygame.key.set_text_input_rect(
            pygame.Rect(
                left + rect.x * scale, top + rect.y * scale, rect.w * scale, rect.h * scale
            )
        )
        pygame.key.start_text_input()

    def _present(self) -> None:
        """Scales the logical canvas to fit the window (aspect-preserved,
        letterboxed) and shows it. Records the scale/offset so mouse input
        can be mapped back to canvas coordinates."""

        if c.IS_ANDROID:
            # The canvas is a part of the window.
            self._canvas_scale = c.RENDER_SCALE
            self._canvas_offset = self.canvas.get_abs_offset()
            pygame.display.flip()
            return

        sharp = self._sharp_window
        win_w, win_h = self._window.get_size() if sharp is None else sharp.size
        scale = min(win_w / c.WINDOW_WIDTH, win_h / c.WINDOW_HEIGHT)
        draw_w = max(1, int(c.WINDOW_WIDTH * scale))
        draw_h = max(1, int(c.WINDOW_HEIGHT * scale))
        offset = ((win_w - draw_w) // 2, (win_h - draw_h) // 2)
        self._canvas_scale = scale
        self._canvas_offset = offset

        if sharp is not None:
            sharp.present(self.canvas)
            return
        self._window.fill(c.BLACK)
        self._window.blit(pygame.transform.smoothscale(self.canvas, (draw_w, draw_h)), offset)
        pygame.display.flip()

    def _to_canvas(self, pos: tuple[int, int]) -> tuple[int, int]:
        """Maps a window-space position to canvas-space."""

        if self._canvas_scale <= 0:
            return pos
        x = (pos[0] - self._canvas_offset[0]) / self._canvas_scale
        y = (pos[1] - self._canvas_offset[1]) / self._canvas_scale
        return (int(x), int(y))

    def _toggle_fullscreen(self) -> None:
        if self._sharp_window is not None:
            self._sharp_window.toggle_fullscreen()
            return
        self._fullscreen = not self._fullscreen
        if self._fullscreen:
            self._windowed_size = self._window.get_size()
            self._window = pygame.display.set_mode((0, 0), pygame.FULLSCREEN)
        else:
            self._window = pygame.display.set_mode(self._windowed_size, pygame.RESIZABLE)

    # ------------------------------------------------------------------
    # saying goodbye
    # ------------------------------------------------------------------
    def _show_farewell(self, message: str) -> None:
        """Ends everything but the window, which closes a little later."""

        with self.lock:
            self.state.farewell = message.strip()
            self.state.is_changing_screen = False
            self.state.menu_open = False
            self.state.design_open = False
            self.state.name_editor_open = False
            # Too late for a new match.
            self.state.match_running = False
            self._match_abandoned.clear()
            self._closing_time = time.time() + _FAREWELL_DELAY

    def _skip_farewell(self) -> None:
        with self.lock:
            assert self._closing_time is not None
            shown_since = self._closing_time - _FAREWELL_DELAY
            if time.time() - shown_since >= _FAREWELL_MINIMUM:
                self._closing_time = time.time()

    def _stop_after_farewell(self) -> None:
        """Holds the game thread until the program ends. Without this the bots
        would play on unseen, and the saved match with them."""

        with self.lock:
            is_over = self.state.farewell is not None
        if is_over:
            threading.Event().wait()

    # ------------------------------------------------------------------
    # abandoning a match
    # ------------------------------------------------------------------
    def _abandon_match(self) -> None:
        """Called on the main thread; wakes the game thread if it is waiting."""

        with self.lock:
            if not self.state.match_running:
                return
            self._match_abandoned.set()
            self._input_event.set()

    def _leave_abandoned_match(self) -> None:
        """Ends the running match by an exception if the player asked for it."""

        with self.lock:
            if not self._match_abandoned.is_set():
                return
            self._match_abandoned.clear()
            self.state.clear_table()
        raise MatchAbandonedError

    def _pause(self, seconds: float) -> None:
        """Gives the player time to watch, but no longer than they want to."""

        if not self._fast_forward:
            # There is something to watch now.
            with self.lock:
                self.state.is_changing_screen = False
        self._match_abandoned.wait(0 if self._fast_forward else seconds)
        self._in_foreground.wait()
        if not self._fast_forward:
            self._wait_for_menu()
        self._stop_after_farewell()
        self._leave_abandoned_match()

    def _wait_for_menu(self) -> None:
        """Nobody plays on while the menu is open. A new match ends it, too."""

        while True:
            with self.lock:
                if not self.state.menu_open:
                    return
            if self._match_abandoned.wait(_MENU_CHECK_INTERVAL):
                return

    def set_fast_forward(self, is_on: bool) -> None:
        if self._fast_forward and not is_on:
            with self.lock:
                self.state.is_changing_screen = False
        self._fast_forward = is_on

    # ------------------------------------------------------------------
    # seat assignment
    # ------------------------------------------------------------------
    def set_players(self, players: list[Player]) -> None:
        """Fixes the seating for the whole game (0=bottom/human, 1=left,
        2=top, 3=right), preserving the players' turn order so that the
        next player to act always sits next to the player who just acted.
        """

        human_idx = next(i for i, p in enumerate(players) if not p.is_bot)
        ordered = players[human_idx:] + players[:human_idx]
        with self.lock:
            for i, p in enumerate(ordered):
                self._seat_index[id(p)] = i
                self.state.seat_names[i] = p.player_name
                self.state.seat_players[i] = p
                if i != c.BOTTOM:
                    self.state.original_bot_names[i - 1] = p.player_name
            self._rename_bots()

    def _ensure_seat(self, player: Player) -> int:
        """Returns the fixed seat index for a player (set up by set_players)."""

        return self._seat_index[id(player)]

    # ------------------------------------------------------------------
    # Renderer interface - render_* (called from the game thread)
    # ------------------------------------------------------------------
    def render(self, message: str) -> None:
        message = message.strip()
        with self.lock:
            self.state.message = message
            if message:
                # Schafkopf.main() reports "no game was selected" this way -
                # the game-choosing process is over, hide its lamps.
                self.state.game_choice_lamps = {}
        if message:
            self._pause(0.6)

    def render_farewell(self, message: str) -> None:
        self._show_farewell(message)

    def render_shuffle_cards(self) -> None:
        with self.lock:
            self.state.match_running = True
            self.state.hand_sizes = [0, 0, 0, 0]
            self.state.human_hand = []
            self.state.center_cards.clear()
            self.state.doubler_seats.clear()
            self.state.shooter_seats.clear()
            self.state.shuffle_start_time = time.time()
            self.state.shuffle_duration = _SHUFFLE_DURATION
        self._pause(_SHUFFLE_DURATION)
        with self.lock:
            self.state.shuffle_start_time = None

    def render_deal_cards(self, players: list[Player], cards_per_player: int) -> None:
        for player in players:
            seat = self._ensure_seat(player)
            for _ in range(cards_per_player):
                with self.lock:
                    self.state.dealing_card = DealAnimation(
                        seat=seat, start_time=time.time(), duration=_DEAL_CARD_DURATION
                    )
                self._pause(_DEAL_CARD_DURATION)
                with self.lock:
                    self.state.hand_sizes[seat] += 1
                    self.state.dealing_card = None
                    if seat == c.BOTTOM:
                        self._reveal_next_human_card(player)

    def _reveal_next_human_card(self, player: Player) -> None:
        """Reveals the next not-yet-shown card of the human's hand face up,
        keeping the already-revealed cards in their final sorted order.
        """

        for card in player.player_cards:
            if card not in self.state.human_hand:
                self.state.human_hand.append(card)
                break
        self.state.human_hand.sort(key=player.player_cards.index)

    def render_hand(self, player: Player, cards: list[Card]) -> None:
        seat = self._ensure_seat(player)
        with self.lock:
            self.state.hand_sizes[seat] = len(cards)
            if seat == c.BOTTOM:
                self.state.human_hand = list(cards)

    def render_played_card(self, player: Player, card: Card) -> None:
        seat = self._ensure_seat(player)
        if player.is_bot:
            # Mark the bot as the one to act while it "thinks", so the table
            # shows whose turn it is before the card drops.
            with self.lock:
                self.state.active_seat = seat
            self._pause(random.uniform(0.5, 1.0))
        with self.lock:
            # The card leaves the hand now and slides toward the center; it
            # joins center_cards only once the slide finishes.
            self.state.hand_sizes[seat] = max(0, self.state.hand_sizes[seat] - 1)
            if seat == c.BOTTOM and card in self.state.human_hand:
                self.state.human_hand.remove(card)
            self.state.active_seat = None
            self.state.sliding_card = CardSlideAnimation(
                seat=seat, card=card, start_time=time.time(), duration=_PLAY_SLIDE_DURATION
            )
        self._pause(_PLAY_SLIDE_DURATION)
        with self.lock:
            self.state.center_cards.append(PlayedCardEntry(seat=seat, card=card))
            self.state.sliding_card = None

    def render_trick_winner(self, winner: Player) -> None:
        seat = self._ensure_seat(winner)
        with self.lock:
            self.state.trick_winner_seat = seat
        self._pause(_TRICK_WINNER_HIGHLIGHT)
        # Sweep the trick's cards into the winner's pile before clearing.
        with self.lock:
            self.state.trick_collect = TrickCollectAnimation(
                winner_seat=seat,
                start_time=time.time(),
                duration=_TRICK_COLLECT_DURATION,
            )
        self._pause(_TRICK_COLLECT_DURATION)
        with self.lock:
            self.state.previous_round_cards = list(self.state.center_cards)
            self.state.center_cards.clear()
            self.state.trick_winner_seat = None
            self.state.trick_collect = None

    def render_game_mode(
        self,
        game_mode_name: str | None,
        chooser: Player | None,
        detail: str | None = None,
        detail_color: Color | None = None,
        partner: Player | None = None,
    ) -> None:
        seat = self._ensure_seat(chooser) if chooser is not None else None
        partner_seat = self._ensure_seat(partner) if partner is not None else None
        with self.lock:
            self.state.current_game_mode = game_mode_name
            self.state.current_game_mode_chooser_seat = seat
            self.state.current_game_mode_partner_seat = partner_seat
            self.state.current_game_mode_detail = detail
            self.state.current_game_mode_detail_color = detail_color
            if game_mode_name is None and chooser is None:
                # Schafkopf.main() signals the start of a new hand this way -
                # the previous hand's last round is no longer relevant.
                self.state.previous_round_cards = []
                self.state.show_previous_round = False
                # A new game-choosing process starts: show a "pending" lamp
                # next to each bot's avatar.
                self.state.game_choice_lamps = {
                    seat: "pending" for seat in (c.LEFT, c.TOP, c.RIGHT)
                }
            else:
                # A game was chosen - the choosing process is over, hide
                # the lamps immediately.
                self.state.game_choice_lamps = {}

    def render_game_result(self, result: GameResult) -> None:
        with self.lock:
            self.state.game_result = result
            self.state.center_cards.clear()
            self.state.trick_winner_seat = None
            self.state.active_seat = None
            self.state.trick_collect = None
            self.state.message = ""
            # The hand is over - the "show last round" button must not offer
            # this hand's last trick while the player is asked to play again.
            self.state.previous_round_cards = []
            self.state.show_previous_round = False
            # Likewise, the top-left game mode badge must not keep showing
            # this hand's game while the player is asked to play again.
            self.state.current_game_mode = None
            self.state.current_game_mode_chooser_seat = None
            self.state.current_game_mode_partner_seat = None
            self.state.current_game_mode_detail = None
            self.state.current_game_mode_detail_color = None

    def render_want_to_play_decision(self, player: Player, wants_to_play: bool) -> None:
        seat = self._ensure_seat(player)
        with self.lock:
            if seat in self.state.game_choice_lamps:
                self.state.game_choice_lamps[seat] = "yes" if wants_to_play else "no"
        self._announce_choice(
            tell_player_wants_to_play(
                player_name=player.player_name, wants_to_play=wants_to_play
            )
        )

    def render_double_game_value_decision(self, player: Player, doubles: bool) -> None:
        if doubles:
            seat = self._ensure_seat(player)
            with self.lock:
                self.state.doubler_seats.add(seat)
            self._announce_choice(
                tell_player_doubles_game_value(player_name=player.player_name)
            )

    def render_shoot_decision(
        self, player: Player, shoots: bool, is_shoot_back: bool = False
    ) -> None:
        if shoots:
            seat = self._ensure_seat(player)
            with self.lock:
                self.state.shooter_seats.add(seat)
            self._announce_choice(
                tell_player_shoots(
                    player_name=player.player_name, is_shoot_back=is_shoot_back
                )
            )

    def render_hochzeit_partner_search(self, candidates: list[Player]) -> None:
        # Partner selection is a fresh decision round: show a blue
        # "pending" lamp next to every bot still to be asked.
        candidate_seats = {self._ensure_seat(player) for player in candidates}
        with self.lock:
            self.state.game_choice_lamps = {
                seat: "pending"
                for seat in (c.LEFT, c.TOP, c.RIGHT)
                if seat in candidate_seats
            }

    def render_hochzeit_partner_decision(self, player: Player, accepts: bool) -> None:
        seat = self._ensure_seat(player)
        with self.lock:
            if seat in self.state.game_choice_lamps:
                self.state.game_choice_lamps[seat] = "yes" if accepts else "no"
        self._announce_choice(
            tell_player_hochzeit_partner_decision(
                player_name=player.player_name, accepts=accepts
            )
        )

    def render_hochzeit_card_swap(self, chooser: Player, partner: Player) -> None:
        seat_a = self._ensure_seat(chooser)
        seat_b = self._ensure_seat(partner)
        with self.lock:
            self.state.swap_animation = SwapAnimation(
                seat_a=seat_a,
                seat_b=seat_b,
                start_time=time.time(),
                duration=_SWAP_CARD_DURATION,
            )
        self._pause(_SWAP_CARD_DURATION)
        with self.lock:
            self.state.swap_animation = None

    def render_game_mode_decision(self, player: Player, game_mode: type[Game] | None) -> None:
        self._announce_choice(
            tell_player_chose_game_mode(
                player_name=player.player_name, game_mode=game_mode
            )
        )

    def render_game_mode_announcement(
        self,
        game_mode_name: str,
        chooser: Player | None,
        detail: str | None = None,
        detail_color: Color | None = None,
    ) -> None:
        if chooser is not None:
            message = Phrase(
                "{player} chooses {game}",
                player=chooser.player_name,
                game=Phrase(game_mode_name),
            )
        else:
            message = Phrase("{game} is being played", game=Phrase(game_mode_name))
        self._announce_choice(message, detail=detail, detail_color=detail_color)

    def _announce_choice(
        self, message: str, detail: str | None = None, detail_color: Color | None = None
    ) -> None:
        with self.lock:
            self.state.choice_announcement = message
            self.state.choice_announcement_detail = detail
            self.state.choice_announcement_detail_color = detail_color
        self._pause(_CHOICE_ANNOUNCEMENT_DELAY)
        with self.lock:
            self.state.choice_announcement = None
            self.state.choice_announcement_detail = None
            self.state.choice_announcement_detail_color = None

    # ------------------------------------------------------------------
    # Renderer interface - ask_* (called from the game thread, blocking)
    # ------------------------------------------------------------------
    def ask_continue_match(self, player_name: str) -> bool:
        return self._request(
            kind="continue_match",
            title=Phrase("Welcome back, {player}!", player=player_name),
            options=[("Continue match", True), ("Start over", False)],
        )

    def ask_player_name(self) -> str:
        return self._request(kind="player_name", title="Enter your name")

    def ask_prices(
        self,
        base_price: int,
        call_price: int,
        alone_price: int,
        ramsch_limit: int | None,
    ) -> tuple[int, int, int, int | None]:
        with self.lock:
            self.state.settings_ramsch_limit = ramsch_limit
            self.state.settings_prices = {
                "Base": base_price,
                "Call": call_price,
                "Alone": alone_price,
            }
        prices: dict[str, int] = self._request(
            kind="prices", title="Set the stakes (cents)"
        )
        with self.lock:
            self.state.settings_prices = None
            ramsch_limit = self.state.settings_ramsch_limit
        return (prices["Base"], prices["Call"], prices["Alone"], ramsch_limit)

    def ask_barred_games(
        self, games: list[type[Game]], barred: frozenset[type[Game]]
    ) -> frozenset[type[Game]]:
        with self.lock:
            self.state.match_running = False
            self.state.settings_games = list(games)
            self.state.settings_barred_games = set(barred)
        return self._request(kind="games")

    def ask_play_again(self) -> PlayAgainDecision:
        decision: PlayAgainDecision = self._request(
            kind="play_again",
            options=[
                ("Play again", PlayAgainDecision.PLAY_AGAIN),
                ("New match", PlayAgainDecision.NEW_MATCH),
                ("Quit", PlayAgainDecision.QUIT),
            ],
        )
        with self.lock:
            self.state.game_result = None
            self.state.message = ""
        return decision

    def ask_yes_no(self, player: Player, kind: YesNoKind, allow_yes: bool = True) -> bool:
        prompt = _YES_NO_PROMPTS[kind](player.player_name)
        options: list[tuple[str, Any]] = []
        if allow_yes:
            options.append(("Yes", True))
        options.append(("No", False))
        return self._request(
            kind="yes_no", player_name=player.player_name, title=prompt, options=options
        )

    def ask_game_mode(
        self,
        player: Player,
        options: dict[str, type[Game]],
        quitting_possible: bool,
    ) -> type[Game] | None:
        btn_options: list[tuple[str, Any]] = [
            (game_mode.name, game_mode) for game_mode in options.values()
        ]
        if quitting_possible:
            btn_options.append(("Skip", None))
        title = Phrase(
            "{player}: Which game do you want to choose?", player=player.player_name
        )
        return self._request(
            kind="game_mode",
            player_name=player.player_name,
            title=title,
            options=btn_options,
        )

    def ask_color(
        self, player: Player, options: dict[str, Color], kind: ColorChoiceKind
    ) -> Color:
        btn_options: list[tuple[str, Any]] = [
            (color.display_name, color) for color in options.values()
        ]
        if kind == ColorChoiceKind.SAU:
            template = "{player}: Which Sau color do you want to play?"
        else:
            template = "{player}: Which trump color do you want to play?"
        title = Phrase(template, player=player.player_name)
        return self._request(
            kind="color",
            player_name=player.player_name,
            title=title,
            options=btn_options,
        )

    def ask_card(
        self,
        player: Player,
        player_cards: list[Card],
        legal_mask: list[bool],
        is_swap: bool = False,
    ) -> int:
        title = "Choose a card to swap" if is_swap else "Choose a card to play"
        if not is_swap:
            # Playing a card is the human's turn - light up their seat too.
            with self.lock:
                self.state.active_seat = c.BOTTOM
        return self._request(
            kind="card",
            player_name=player.player_name,
            title=title,
            legal_mask=list(legal_mask),
            is_swap=is_swap,
        )

    # ------------------------------------------------------------------
    # blocking request/response plumbing
    # ------------------------------------------------------------------
    def _request(self, kind: str, **kwargs: Any) -> Any:
        request = PendingRequest(kind=kind, **kwargs)
        self._input_event.clear()
        if kind == "player_name":
            self.table_view.reset_text_input()
        with self.lock:
            self.state.pending = request
            self.state.is_changing_screen = False
        self._stop_after_farewell()
        # Only after the event was cleared, or a wish to leave could get lost.
        self._leave_abandoned_match()
        self._input_event.wait()
        self._leave_abandoned_match()
        return self._input_result

    def _submit(self, value: Any) -> None:
        with self.lock:
            pending = self.state.pending
            if pending is not None and pending.kind in SETUP_SCREENS:
                self.state.is_changing_screen = True
            self.state.pending = None
        self._input_result = value
        self._input_event.set()

    # ------------------------------------------------------------------
    # input handling (main thread)
    # ------------------------------------------------------------------
    def _handle_click(self, pos: tuple[int, int]) -> None:
        with self.lock:
            is_over = self.state.farewell is not None
        if is_over:
            self._skip_farewell()
            return

        hit_test = self.table_view.hit_test()

        for button in hit_test.language_buttons:
            if button.is_clicked(pos):
                with self.lock:
                    self.state.language = button.value
                save_language(button.value)
                return

        with self.lock:
            name_editor_open = self.state.name_editor_open
            design_open = self.state.design_open
            menu_open = self.state.menu_open
        if self._keyboard_open and self.table_view.text_input_rect.collidepoint(pos):
            # It may have been put away with the back button.
            self._open_keyboard()
            return
        if name_editor_open:
            for button in hit_test.name_editor_buttons:
                if button.is_clicked(pos):
                    self._close_name_editor(save=button.value == "save")
            return
        if design_open:
            for button in hit_test.design_buttons:
                if button.is_clicked(pos):
                    self._handle_design_click(*button.value)
                    return
            return
        # The in-game menu, when open, captures all clicks.
        if menu_open:
            for button in hit_test.menu_buttons:
                if button.is_clicked(pos):
                    if button.value == "quit":
                        self._show_farewell(words_of_thanks)
                        return
                    elif button.value == "design":
                        with self.lock:
                            self.state.design_open = True
                        return
                    elif button.value == "new_match":
                        self._abandon_match()
                    with self.lock:
                        self.state.menu_open = False
                    return
            return
        edit_name_button = hit_test.edit_name_button
        if edit_name_button is not None and edit_name_button.is_clicked(pos):
            self._open_name_editor()
            return
        if hit_test.menu_button is not None and hit_test.menu_button.is_clicked(pos):
            with self.lock:
                self.state.menu_open = True
            return

        previous_round_button = hit_test.previous_round_button
        if previous_round_button is not None and previous_round_button.is_clicked(pos):
            with self.lock:
                self.state.show_previous_round = not self.state.show_previous_round
            return

        with self.lock:
            show_previous_round = self.state.show_previous_round
            pending = self.state.pending

        if show_previous_round:
            with self.lock:
                self.state.show_previous_round = False
            return

        if pending is None:
            return

        if pending.kind == "card":
            for index, rect in enumerate(hit_test.card_rects):
                if rect.collidepoint(pos) and pending.legal_mask[index]:
                    self._submit(index)
                    return
            return

        if pending.kind == "player_name":
            for button in hit_test.buttons:
                if button.is_clicked(pos):
                    name = self.table_view.text_input_value
                    if name:
                        self._submit(name)
                    return
            return

        if pending.kind == "games":
            self._handle_games_click(pos, hit_test.buttons)
            return

        if pending.kind == "prices":
            self._handle_prices_click(pos, hit_test.buttons)
            return

        for button in hit_test.buttons:
            if button.is_clicked(pos):
                self._submit(button.value)
                return

    def _open_name_editor(self, seat: int = c.BOTTOM) -> None:
        with self.lock:
            is_human = seat == c.BOTTOM
            name = self.state.seat_names[seat] if is_human else self.state.bot_name(seat)
            self.table_view.reset_text_input(name)
            self.state.name_editor_seat = seat
            self.state.name_editor_open = True

    def _close_name_editor(self, save: bool) -> None:
        """The game goes on meanwhile: a name is only shown, never compared."""

        with self.lock:
            seat = self.state.name_editor_seat
            name = self.table_view.text_input_value
            human = self.state.seat_players[c.BOTTOM]
            if seat != c.BOTTOM:
                name = self.table_view.text_input_as_written
                if name == self.state.original_bot_names[seat - 1]:
                    name = ""
                elif not name:
                    save = False
                if save:
                    self._change_design(self.state.design.with_bot_name(seat - 1, name))
            elif save and name and human is not None:
                human.rename(name)
                self.state.seat_names[c.BOTTOM] = name
            self.state.name_editor_open = False

    # ------------------------------------------------------------------
    # bots and design (main thread)
    # ------------------------------------------------------------------
    def _handle_design_click(self, what: str, value: Any) -> None:
        with self.lock:
            design = self.state.design
            self.state.design_message = ""
        if what == "close":
            self._close_design()
        elif what == "bot_name":
            self._open_name_editor(value)
        elif what == "bot_picture":
            self._picture_seat = value
            self._picture_picker.open(self.state.translate("Choose a picture"))
        elif what == "original_bot":
            # A picture that is still being chosen would come back.
            self._picture_picker.close()
            forget_picture(design.bot_pictures[value - 1])
            design = design.with_bot_name(value - 1, "").with_bot_picture(value - 1, "")
            self._change_design(design)
        elif what == "standard_look":
            self._change_design(design.with_standard_look())
        else:
            self._change_design(replace(design, **{what: value}))

    def _close_design(self) -> None:
        self._picture_picker.close()
        with self.lock:
            self.state.design_open = False
            self.state.design_message = ""

    def _change_design(self, design: Design) -> None:
        with self.lock:
            self.state.design = design
            self._rename_bots()
        save_design(design)

    def _rename_bots(self) -> None:
        """Gives the bots at the table the names of the design."""

        for seat in (c.LEFT, c.TOP, c.RIGHT):
            bot = self.state.seat_players[seat]
            name = self.state.bot_name(seat)
            if bot is not None and bot.player_name != name:
                bot.rename(name)
            if bot is not None:
                self.state.seat_names[seat] = name

    def _use_chosen_picture(self) -> None:
        path = self._picture_picker.chosen()
        if path is None:
            return
        bot = self._picture_seat - 1
        try:
            picture = keep_picture(path)
        except PictureError:
            with self.lock:
                self.state.design_message = "This picture can't be read."
            return
        forget_picture(self.state.design.bot_pictures[bot])
        self._change_design(self.state.design.with_bot_picture(bot, picture))

    def _handle_games_click(self, pos: tuple[int, int], buttons: list) -> None:
        for button in buttons:
            if not button.is_clicked(pos):
                continue
            with self.lock:
                barred = self.state.settings_barred_games
                if button.value != "continue":
                    barred ^= {button.value}
                    return
            self._submit(frozenset(barred))
            return

    def _handle_prices_click(self, pos: tuple[int, int], buttons: list) -> None:
        for button in buttons:
            if not button.is_clicked(pos):
                continue
            if button.value == "start_game":
                with self.lock:
                    prices = dict(self.state.settings_prices or {})
                self._submit(prices)
            elif button.value[0] == "ramsch_limit":
                self._change_ramsch_limit(button.value[1])
            else:
                _, key, delta = button.value
                with self.lock:
                    if self.state.settings_prices is not None:
                        current = self.state.settings_prices[key]
                        self.state.settings_prices[key] = max(
                            c.STAKE_MIN, min(c.STAKE_MAX, current + delta)
                        )
            return

    def _change_ramsch_limit(self, change: str) -> None:
        with self.lock:
            limit = self.state.settings_ramsch_limit
            if change == "off":
                limit = None
            elif change == "on" or limit is None:
                if limit is None:
                    alone_price = (self.state.settings_prices or {}).get("Alone", 0)
                    limit = alone_price * c.RAMSCH_LIMIT_START_FACTOR
            else:
                limit = _next_ramsch_limit(limit, up=change == "up")
            if limit is not None:
                limit = max(c.RAMSCH_LIMIT_MIN, min(c.RAMSCH_LIMIT_MAX, limit))
            self.state.settings_ramsch_limit = limit

    def _handle_key(self, event: pygame.event.Event) -> None:
        # Text from the keyboard of a phone belongs to no key.
        key = event.key if event.type == pygame.KEYDOWN else None
        is_escape = key in (pygame.K_ESCAPE, pygame.K_AC_BACK)
        with self.lock:
            is_over = self.state.farewell is not None
            name_editor_open = self.state.name_editor_open
            design_open = self.state.design_open
        if is_over:
            self._skip_farewell()
            return
        if name_editor_open:
            if is_escape:
                self._close_name_editor(save=False)
            elif self.table_view.handle_text_input_event(event):
                self._close_name_editor(save=True)
            return

        if design_open:
            if is_escape:
                self._close_design()
            return

        if is_escape:
            with self.lock:
                self.state.menu_open = not self.state.menu_open
            return

        with self.lock:
            menu_open = self.state.menu_open
            pending = self.state.pending

        if menu_open or pending is None:
            return

        if pending.kind == "card":
            if key is not None and pygame.K_1 <= key <= pygame.K_9:
                index = key - pygame.K_1
                if (
                    pending.legal_mask is not None
                    and index < len(pending.legal_mask)
                    and pending.legal_mask[index]
                ):
                    self._submit(index)
            return

        if pending.kind == "player_name":
            if self.table_view.handle_text_input_event(event):
                name = self.table_view.text_input_value
                if name:
                    self._submit(name)

