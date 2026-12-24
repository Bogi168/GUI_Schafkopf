"""Layout, palette and fonts of the pygame GUI.

Pure presentation data - no game logic lives here. The scene is a dark oak
inn table seen from above; everything written down sits on a chalk slate.
All coordinates are logical units on a WINDOW_WIDTH x WINDOW_HEIGHT canvas;
`painter.Painter` multiplies them by RENDER_SCALE when drawing.
"""

from __future__ import annotations

import os

import pygame

from card_classes.Cards import Color

# A phone has a wide, low screen that is tapped instead of clicked, so it gets
# a layout of its own. `python3 -m system.run --phone` shows it on a computer.
PHONE_VARIABLE = "SCHAFKOPF_PHONE"
IS_ANDROID = "ANDROID_ARGUMENT" in os.environ
IS_PHONE = IS_ANDROID or PHONE_VARIABLE in os.environ

WINDOW_WIDTH = 1280
WINDOW_HEIGHT = 600 if IS_PHONE else 800
FPS = 60

# The canvas is drawn at twice its logical size and scaled down to the
# window, which smooths all edges and keeps large windows sharp.
RENDER_SCALE = 2

# Seat indices: 0 = bottom (human), 1 = left, 2 = top, 3 = right
BOTTOM, LEFT, TOP, RIGHT = 0, 1, 2, 3

# The playing area is everything left of the slate.
TABLE_CENTER_X = 500
CENTER = (TABLE_CENTER_X, 352)

# Card sizes (width, height)
HAND_CARD_SIZE = (108, 166)
CENTER_CARD_SIZE = (88, 136)
BACK_CARD_SIZE = (46, 70)

HAND_TOP = 612
HAND_GAP = 8
HAND_MAX_WIDTH = 960
HAND_HOVER_LIFT = 16
# Cards that may not be played sink a little, so the legal ones stand out.
HAND_ILLEGAL_DROP = 14

# Offsets of played cards relative to CENTER and their slight tilt, by seat
CENTER_CARD_OFFSETS = {
    BOTTOM: (0, 73),
    LEFT: (-104, 0),
    TOP: (0, -73),
    RIGHT: (104, 0),
}
CENTER_CARD_TILT = {BOTTOM: 2, LEFT: -3, TOP: -2, RIGHT: 4}

# Bots: a beer coaster with their portrait, their hidden cards fanned out
# from beneath it towards the middle of the table.
COASTER_RADIUS = 50
SEAT_AVATAR_POS = {LEFT: (92, 300), TOP: (TABLE_CENTER_X, 70), RIGHT: (908, 300)}
SEAT_FAN_DIRECTION = {LEFT: 0, TOP: 90, RIGHT: 180}
SEAT_FAN_RADIUS = {LEFT: 78, TOP: 78, RIGHT: 78}
FAN_STEP = 12
SEAT_NAME_POS = {
    BOTTOM: (30, 572),
    LEFT: (92, 372),
    TOP: (TABLE_CENTER_X + 64, 44),
    RIGHT: (908, 372),
}
# Round marks on the rim of a coaster, relative to its center
LAMP_OFFSET = (36, -36)
DOUBLE_MARK_OFFSET = (-36, -36)
SHOT_MARK_OFFSET = (-36, 36)
# As far as the name of a bot at the side can reach without leaving the table
SEAT_NAME_MAX_WIDTH = 176
SEAT_HAND_CENTER = {LEFT: (170, 300), TOP: (TABLE_CENTER_X, 148), RIGHT: (830, 300)}

# The slate on the right: current game, balances and the two buttons
SLATE_RECT = pygame.Rect(1008, 20, 252, 760)
PREVIOUS_ROUND_BUTTON_RECT = pygame.Rect(1032, 654, 204, 46)
MENU_BUTTON_RECT = pygame.Rect(1032, 712, 204, 46)
# Top right corner of the pages before the match and of the menu
LANGUAGE_BUTTON_SIZE = (96, 42)
LANGUAGE_BUTTONS_TOPRIGHT = (1236, 24)
EDIT_NAME_BUTTON_SIZE = 32

# The pages before the match: four Ober and the title above a slate
SETUP_CARDS_CENTER = (WINDOW_WIDTH // 2, 156)
SETUP_CARDS_STEP = 104
SETUP_TITLE_POS = (WINDOW_WIDTH // 2, 324)
SETUP_TITLE_SIZE = 132
SETUP_CONTINUE_CENTER = (WINDOW_WIDTH // 2, 560)
SETUP_NAME_CENTER = (WINDOW_WIDTH // 2, 560)
SETUP_GAMES_CENTER = (WINDOW_WIDTH // 2, 592)
SETUP_PRICES_CENTER = (WINDOW_WIDTH // 2, 611)

# Slates during the match
QUESTION_CENTER = CENTER
NAME_EDITOR_CENTER = (WINDOW_WIDTH // 2, WINDOW_HEIGHT // 2)
RESULT_CENTER = (TABLE_CENTER_X, 400)
# Where the rows of the result start, and the height of a team, of a line of
# the price, of a player and of the buttons below
RESULT_TOP = 112
RESULT_TEAM_ROW = 34
RESULT_PRICE_ROW = 30
RESULT_PLAYER_ROW = 44
RESULT_BOTTOM = 98

if IS_PHONE:
    CENTER = (TABLE_CENTER_X, 262)
    HAND_TOP = 426
    HAND_ILLEGAL_DROP = 8
    CENTER_CARD_OFFSETS = {
        BOTTOM: (0, 48),
        LEFT: (-104, 0),
        TOP: (0, -48),
        RIGHT: (104, 0),
    }
    SEAT_AVATAR_POS = {LEFT: (92, 228), TOP: (TABLE_CENTER_X, 52), RIGHT: (908, 228)}
    # The bot at the top holds its cards closer, out of the trick's way.
    SEAT_FAN_RADIUS = {LEFT: 78, TOP: 60, RIGHT: 78}
    SEAT_NAME_POS = {
        BOTTOM: (30, 402),
        LEFT: (92, 300),
        TOP: (TABLE_CENTER_X + 66, 34),
        RIGHT: (908, 300),
    }
    SEAT_HAND_CENTER = {LEFT: (170, 228), TOP: (TABLE_CENTER_X, 112), RIGHT: (830, 228)}

    SLATE_RECT = pygame.Rect(1008, 20, 252, 560)
    PREVIOUS_ROUND_BUTTON_RECT = pygame.Rect(1032, 446, 204, 50)
    MENU_BUTTON_RECT = pygame.Rect(1032, 508, 204, 50)
    EDIT_NAME_BUTTON_SIZE = 46

    # Side by side instead of one above the other.
    SETUP_CARDS_CENTER = (228, 210)
    SETUP_CARDS_STEP = 78
    SETUP_TITLE_POS = (228, 384)
    SETUP_TITLE_SIZE = 108
    SETUP_CONTINUE_CENTER = (840, 290)
    # Names are written at the top: the keyboard covers the lower half.
    SETUP_NAME_CENTER = (760, 133)
    NAME_EDITOR_CENTER = (WINDOW_WIDTH // 2, 137)
    SETUP_GAMES_CENTER = (840, 284)
    SETUP_PRICES_CENTER = (840, 284)

    # A question must not reach down to the cards of the player.
    QUESTION_CENTER = (TABLE_CENTER_X, 194)
    RESULT_CENTER = (TABLE_CENTER_X, WINDOW_HEIGHT // 2)
    RESULT_TOP = 104
    RESULT_TEAM_ROW = 30
    RESULT_PRICE_ROW = 27
    RESULT_PLAYER_ROW = 42
    RESULT_BOTTOM = 90

# Stakes on the pre-game screen: (label, step, what the stake is for)
STAKE_FIELDS = (
    ("Base", 5, "Schneider, Schwarz and each runner"),
    ("Call", 5, "Sauspiel"),
    ("Alone", 5, "Hochzeit, Ramsch and all lone games"),
)
STAKE_MIN = 5
STAKE_MAX = 500
# The Ramsch limit moves in small steps up to a point, then in large ones.
RAMSCH_LIMIT_SMALL_STEP = 10
RAMSCH_LIMIT_LARGE_STEP = 50
RAMSCH_LIMIT_LARGE_STEPS_FROM = 200
RAMSCH_LIMIT_MIN = 10
RAMSCH_LIMIT_MAX = 5000
# Where the limit starts when it is switched on: this many Alone prices.
RAMSCH_LIMIT_START_FACTOR = 4

# Palette
OAK = (84, 52, 33)
OAK_DARK = (45, 27, 17)
SLATE = (43, 52, 54)
SLATE_FRAME = (178, 132, 82)
CHALK = (238, 240, 230)
CHALK_DIM = (164, 175, 172)
CHALK_YELLOW = (246, 211, 101)
CHALK_RED = (244, 158, 142)
CHALK_GREEN = (163, 214, 150)
BAVARIAN_BLUE = (32, 113, 176)
CARD_FACE = (252, 252, 248)
CARD_EDGE = (60, 48, 40)
TEXT_DARK = (35, 30, 28)
WHITE = (255, 255, 255)
BLACK = (0, 0, 0)

LAMP_COLORS = {
    "pending": BAVARIAN_BLUE,
    "yes": (58, 135, 62),
    "no": (184, 48, 40),
}

DOUBLE_MARK_COLOR = (226, 170, 44)
SHOT_MARK_COLOR = (58, 48, 60)

SUIT_COLORS: dict[Color, tuple[int, int, int]] = {
    Color.EICHEL: (122, 74, 30),
    Color.GRUEN: (34, 104, 52),
    Color.HERZ: (190, 32, 38),
    Color.SCHELLEN: (168, 112, 8),
}

_FONT_DIR = os.path.join(os.path.dirname(__file__), "assets", "fonts")


def _font(name: str, size: int) -> pygame.font.Font:
    return pygame.font.Font(os.path.join(_FONT_DIR, f"{name}.ttf"), size * RENDER_SCALE)


class Fonts:
    """The bundled fonts, at canvas resolution. Create after pygame.font.init()."""

    def __init__(self) -> None:
        gothic, bold, regular = "GrenzeGotisch-SemiBold", "Grenze-SemiBold", "Grenze-Regular"
        self.hero = _font(gothic, SETUP_TITLE_SIZE)
        self.card_letter = _font(gothic, 78)
        self.announcement = _font(gothic, 44)
        self.title = _font(gothic, 38)
        self.card_type = _font(gothic, 27)
        self.card_type_small = _font(gothic, 22)
        self.heading = _font(bold, 25)
        self.name = _font(bold, 22)
        self.button = _font(bold, 21)
        self.body = _font(regular, 21)
        self.small = _font(regular, 18)
        self.mark = _font(bold, 18)
