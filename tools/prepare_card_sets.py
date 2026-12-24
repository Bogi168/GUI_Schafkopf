"""Cuts the cards out of the pictures in `card_set_images/`.

The pictures were enlarged by an AI, which got some of the letters in the
corners wrong; those are replaced. Only needed when the pictures change: `python3 tools/prepare_card_sets.py` from
the project root, with `pip install pillow numpy`. The results are written to
`system/gui/assets/card_sets/`, one card next to the other as `card_sheets.py`
expects them. Neither may be published, see there.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import numpy as np
from PIL import Image, ImageFilter

_ROOT = Path(__file__).parent.parent
_SOURCES = _ROOT / "card_set_images"
_RESULTS = _ROOT / "system" / "gui" / "assets" / "card_sets"

# A card in the hand in pixels of the canvas; keep it equal to card_sheets.py.
CARD_SIZE = (188, 332)
# How far a letter reaches to both sides of the line it stands on, and where it
# begins and ends below the upper line of the frame.
_LETTER_REACH = 11
_LETTER_TOP, _LETTER_BOTTOM = 10, 31
# Up to this difference between red, green and blue a pixel is not a colour.
_GREY = 60
COLORS = ("eichel", "gruen", "herz", "schellen")
TYPES = ("sau", "ten", "koenig", "ober", "unter", "nine", "eight", "seven")


@dataclass(frozen=True)
class Source:
    """Where the cards lie on a picture, in pixels, and in which order."""

    filename: str
    first: tuple[float, float]
    step: tuple[float, float]
    size: tuple[int, int]
    # The left and the upper line of the frame, on the card.
    frame: tuple[int, int]
    columns: int
    colors: tuple[str, ...]
    types: tuple[str, ...]

    def card(self, picture: Image.Image, color: str, card_type: str) -> Image.Image:
        index = self.colors.index(color) * len(self.types) + self.types.index(card_type)
        row, column = divmod(index, self.columns)
        left = round(self.first[0] + column * self.step[0])
        top = round(self.first[1] + row * self.step[1])
        return picture.crop((left, top, left + self.size[0], top + self.size[1]))


SOURCES = {
    "old_bavarian": Source(
        filename="Gemini_Generated_Image_ea2122ae.jpeg",
        first=(21.7, 317),
        step=(199.45, 356.35),
        size=(196, 348),
        frame=(12, 10),
        columns=10,
        colors=("eichel", "schellen", "herz", "gruen"),
        types=("six", "seven", "eight", "nine", "ten", "unter", "ober", "koenig", "sau"),
    ),
    "tavern": Source(
        filename="Gemini_Generated_Image_a3d3b3a2.jpeg",
        first=(354.5, 42),
        step=(234.64, 384),
        size=(207, 366),
        frame=(14, 14),
        columns=8,
        colors=COLORS,
        types=TYPES,
    ),
}


def letter_of(card: Image.Image, frame: tuple[int, int]) -> Image.Image:
    """What is written in the upper left corner, as a mask: the ink is white."""

    x, y = frame
    box = (x - _LETTER_REACH, y + _LETTER_TOP, x + _LETTER_REACH + 1, y + _LETTER_BOTTOM)
    corner = np.asarray(card.crop(box), dtype=float)
    ink = np.clip((235 - corner.max(axis=2)) / 200, 0, 1) * 255
    return Image.fromarray(ink.astype("uint8"))


def with_letter(card: Image.Image, frame: tuple[int, int], letter: Image.Image) -> Image.Image:
    """The card with this letter in all four corners."""

    card = card.copy()
    ink = np.asarray(letter, dtype=float)[..., None] / 255
    top = frame[1] + _LETTER_TOP
    for _ in range(2):
        for line in (frame[0], card.width - 1 - frame[0]):
            left = line - letter.width // 2
            box = (left, top, left + letter.width, top + letter.height)
            corner = np.asarray(card.crop(box), dtype=float)
            # The old letter is grey, the drawing next to it is colourful.
            corner[np.ptp(corner, axis=2) < _GREY] = 255
            card.paste(Image.fromarray((corner * (1 - ink)).astype("uint8")), (left, top))
        card = card.transpose(Image.Transpose.ROTATE_180)
    return card


def finished(card: Image.Image) -> Image.Image:
    card = card.resize(CARD_SIZE, Image.Resampling.LANCZOS)
    card = card.filter(ImageFilter.UnsharpMask(0.8, 60, 2))
    pixels = np.asarray(card, dtype=float)
    # The traces of the JPEG compression on the white paper.
    paper = np.clip((pixels.min(axis=2, keepdims=True) - 225) / 20, 0, 1)
    return Image.fromarray((pixels + (255 - pixels) * paper).astype("uint8"))


def main() -> None:
    _RESULTS.mkdir(parents=True, exist_ok=True)
    cards = {}
    for name, source in SOURCES.items():
        picture = Image.open(_SOURCES / source.filename).convert("RGB")
        for color in COLORS:
            for card_type in TYPES:
                cards[name, color, card_type] = source.card(picture, color, card_type)

    # All letters of the tavern deck are illegible or wrong, and the Sau of
    # Gruen in the other deck has a K. The Herz cards have all letters intact.
    good, bad = SOURCES["old_bavarian"].frame, SOURCES["tavern"].frame
    for card_type in TYPES:
        letter = letter_of(cards["old_bavarian", "herz", card_type], good)
        if card_type == "sau":
            key = ("old_bavarian", "gruen", "sau")
            cards[key] = with_letter(cards[key], good, letter)
        smaller = letter.resize((21, 19), Image.Resampling.LANCZOS)
        for color in COLORS:
            key = ("tavern", color, card_type)
            cards[key] = with_letter(cards[key], bad, smaller)

    width, height = CARD_SIZE
    for name in SOURCES:
        sheet = Image.new("RGB", (width * len(TYPES), height * len(COLORS)))
        for row, color in enumerate(COLORS):
            for column, card_type in enumerate(TYPES):
                card = finished(cards[name, color, card_type])
                sheet.paste(card, (column * width, row * height))
        sheet.save(_RESULTS / f"{name}.png", optimize=True)
        print(f"{name}.png is ready")


if __name__ == "__main__":
    main()
