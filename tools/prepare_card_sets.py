"""Cuts the cards out of the pictures in `card_set_images/` and sharpens them.

The pictures are small: enlarged to the size of a card in the hand they are
blurry. Only needed when they change: `python3 tools/prepare_card_sets.py` from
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
COLORS = ("eichel", "gruen", "herz", "schellen")
TYPES = ("sau", "ten", "koenig", "ober", "unter", "nine", "eight", "seven")


@dataclass(frozen=True)
class Source:
    """Where the cards lie on a picture, in pixels, and in which order."""

    filename: str
    first: tuple[float, float]
    step: tuple[float, float]
    size: tuple[int, int]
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
        filename="schafkopf_standard_600x600@2x.jpg",
        first=(13, 186),
        step=(116.85, 208.8),
        size=(115, 204),
        columns=10,
        colors=("eichel", "schellen", "herz", "gruen"),
        types=("six", "seven", "eight", "nine", "ten", "unter", "ober", "koenig", "sau"),
    ),
    "tavern": Source(
        filename="schako_cards_1280x800_v2-1110x694.jpg",
        first=(154, 18),
        step=(101.85, 166.65),
        size=(90, 159),
        columns=8,
        colors=COLORS,
        types=TYPES,
    ),
}


def _blur(values: np.ndarray, sigma: float) -> np.ndarray:
    reach = int(3 * sigma + 1)
    weights = np.exp(-(np.arange(-reach, reach + 1) ** 2) / (2 * sigma * sigma))
    weights /= weights.sum()
    for axis in (0, 1):
        margins = [(reach, reach) if i == axis else (0, 0) for i in range(values.ndim)]
        padded = np.pad(values, margins, mode="edge")
        length = values.shape[axis]
        values = sum(
            weight * np.take(padded, np.arange(i, i + length), axis=axis)
            for i, weight in enumerate(weights)
        )
    return values


def _with_hard_edges(picture: np.ndarray, rounds: int = 8) -> np.ndarray:
    """A coherence-enhancing shock filter (Weickert 2003): on both sides of an
    edge the colours grow towards it, along the direction of the lines."""

    for _ in range(rounds):
        grey = _blur(picture.mean(axis=2), 1.6)
        dy, dx = np.gradient(grey)
        xx, yy, xy = (_blur(product, 3) for product in (dx * dx, dy * dy, dx * dy))
        angle = 0.5 * np.arctan2(2 * xy, xx - yy)
        cos, sin = np.cos(angle), np.sin(angle)
        dyy = np.gradient(dy, axis=0)
        dxy, dxx = np.gradient(dx)
        bend = cos * cos * dxx + 2 * cos * sin * dxy + sin * sin * dyy
        growth = -np.tanh(bend / 0.6)[..., None]
        right = np.roll(picture, -1, 1) - picture
        left = picture - np.roll(picture, 1, 1)
        below = np.roll(picture, -1, 0) - picture
        above = picture - np.roll(picture, 1, 0)
        brighter = np.sqrt(
            np.minimum(left, 0) ** 2 + np.maximum(right, 0) ** 2
            + np.minimum(above, 0) ** 2 + np.maximum(below, 0) ** 2
        )
        darker = np.sqrt(
            np.maximum(left, 0) ** 2 + np.minimum(right, 0) ** 2
            + np.maximum(above, 0) ** 2 + np.minimum(below, 0) ** 2
        )
        change = np.where(growth > 0, growth * brighter, growth * darker)
        picture = np.clip(picture + 0.35 * change, 0, 255)
    return picture


def sharpened(card: Image.Image) -> Image.Image:
    lanczos = Image.Resampling.LANCZOS
    width, height = CARD_SIZE
    # Hard edges alone look painted, a usual sharpening alone looks grainy.
    grainy = card.resize(CARD_SIZE, lanczos).filter(ImageFilter.UnsharpMask(1.6, 110, 2))
    large = np.asarray(card.resize((width * 2, height * 2), lanczos), dtype=float)
    painted = 0.8 * _with_hard_edges(large) + 0.2 * large
    painted = Image.fromarray(painted.astype("uint8")).resize(CARD_SIZE, lanczos)
    painted = painted.filter(ImageFilter.UnsharpMask(1.2, 80, 2))
    mixed = np.asarray(Image.blend(grainy, painted, 0.6), dtype=float)
    # The traces of the JPEG compression on the white paper.
    paper = np.clip((mixed.min(axis=2, keepdims=True) - 225) / 20, 0, 1)
    return Image.fromarray((mixed + (255 - mixed) * paper).astype("uint8"))


def main() -> None:
    _RESULTS.mkdir(parents=True, exist_ok=True)
    width, height = CARD_SIZE
    for name, source in SOURCES.items():
        picture = Image.open(_SOURCES / source.filename).convert("RGB")
        sheet = Image.new("RGB", (width * len(TYPES), height * len(COLORS)))
        for row, color in enumerate(COLORS):
            for column, card_type in enumerate(TYPES):
                card = sharpened(source.card(picture, color, card_type))
                sheet.paste(card, (column * width, row * height))
        sheet.save(_RESULTS / f"{name}.png", optimize=True)
        print(f"{name}.png is ready")


if __name__ == "__main__":
    main()
