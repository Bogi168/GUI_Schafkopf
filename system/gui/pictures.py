"""Lets the player choose a picture from their files and keeps a copy of it."""

from __future__ import annotations

import struct
import subprocess
import sys
import tempfile
import uuid
from pathlib import Path

import pygame

from system.gui import constants as c
from system.settings import pictures_directory

# A copy only has to be large enough for a coaster.
_SIZE = 384
# Faces are rarely in the middle of an upright picture but further up.
_CROP_FROM_TOP = 0.25

# macOS doesn't let another program come to the front by itself. So the dialog
# floats above all windows (level 8), even above a full screen (behavior).
_ASK_ON_MAC = """ObjC.import("AppKit");
function run(argv) {
    const app = $.NSApplication.sharedApplication;
    app.setActivationPolicy($.NSApplicationActivationPolicyAccessory);
    const panel = $.NSOpenPanel.openPanel;
    panel.message = argv[0];
    panel.allowedFileTypes = $(["public.image"]);
    panel.level = 8;
    panel.collectionBehavior = (1 << 0) | (1 << 8);
    app.activateIgnoringOtherApps(true);
    return panel.runModal == 1 ? panel.URL.path.js : "";
}"""

# In a process of its own, as tkinter and pygame don't get along in one.
_ASK_ELSEWHERE = """import sys, tkinter
from tkinter import filedialog
window = tkinter.Tk()
window.withdraw()
window.attributes("-topmost", True)
types = [("", "*.png *.jpg *.jpeg *.webp *.bmp *.gif")]
print(filedialog.askopenfilename(title=sys.argv[1], filetypes=types) or "")
"""


class PictureError(Exception):
    """The file is no picture that can be read."""


# ----------------------------------------------------------------------
# choosing
# ----------------------------------------------------------------------
class PicturePicker:
    """Opens the file dialog of the system. It never waits: ask `chosen` now
    and then."""

    def __init__(self) -> None:
        self._dialog: subprocess.Popen[str] | None = None
        # On Android: where the app puts the chosen picture.
        self._delivery: Path | None = None

    def open(self, prompt: str) -> None:
        self.close()
        if c.IS_ANDROID:
            self._open_on_android()
            return
        if sys.platform == "darwin":
            command = ["osascript", "-l", "JavaScript", "-e", _ASK_ON_MAC, prompt]
        else:
            command = [sys.executable, "-c", _ASK_ELSEWHERE, prompt]
        self._dialog = subprocess.Popen(
            command, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True
        )

    def _open_on_android(self) -> None:
        from jnius import autoclass  # type: ignore[import-not-found]

        self._delivery = pictures_directory() / "delivered.png"
        self._delivery.parent.mkdir(parents=True, exist_ok=True)
        self._delivery.unlink(missing_ok=True)
        # Java receives the answer, see android/java: Python can't, since it
        # stands still until the app is back in front.
        activity = autoclass("org.kivy.android.PythonActivity").mActivity
        autoclass("de.bogi.schafkopf.PicturePicker").open(activity, str(self._delivery))

    def chosen(self) -> Path | None:
        """The chosen file, once. None as long as there is none."""

        if self._delivery is not None and self._delivery.exists():
            path, self._delivery = self._delivery, None
            return path
        if self._dialog is not None and self._dialog.poll() is not None:
            answer = self._dialog.communicate()[0].rstrip("\n")
            self._dialog = None
            return Path(answer) if answer else None
        return None

    def close(self) -> None:
        self._delivery = None
        if self._dialog is not None:
            self._dialog.terminate()
            self._dialog.communicate()
            self._dialog = None


# ----------------------------------------------------------------------
# keeping
# ----------------------------------------------------------------------
def keep_picture(path: Path) -> str:
    """Saves the picture as a small square and returns the path of the copy."""

    picture = _square(_read(path))
    copy = pictures_directory() / f"{uuid.uuid4().hex}.png"
    try:
        copy.parent.mkdir(parents=True, exist_ok=True)
        pygame.image.save(picture, str(copy))
    except (OSError, pygame.error) as error:
        raise PictureError(path) from error
    return str(copy)


def forget_picture(copy: str) -> None:
    """Deletes a copy made by `keep_picture`, and nothing else."""

    if copy and Path(copy).parent == pictures_directory():
        Path(copy).unlink(missing_ok=True)


def _read(path: Path) -> pygame.Surface:
    try:
        return _load(path)
    except PictureError:
        if sys.platform != "darwin":
            raise
    # The photos of an iPhone (HEIC), which only macOS itself can read.
    with tempfile.TemporaryDirectory() as directory:
        converted = Path(directory) / "picture.jpg"
        subprocess.run(
            ["sips", "-s", "format", "jpeg", str(path), "--out", str(converted)],
            capture_output=True,
        )
        return _load(converted)


def _load(path: Path) -> pygame.Surface:
    try:
        picture = pygame.image.load(str(path))
        turns, mirrored = _ORIENTATIONS.get(_orientation(path.read_bytes()), (0, False))
    except (OSError, pygame.error) as error:
        raise PictureError(path) from error
    if mirrored:
        picture = pygame.transform.flip(picture, True, False)
    return pygame.transform.rotate(picture, 90 * turns) if turns else picture


def _square(picture: pygame.Surface) -> pygame.Surface:
    width, height = picture.get_size()
    side = min(width, height)
    left, top = (width - side) // 2, round((height - side) * _CROP_FROM_TOP)
    square = pygame.Surface((side, side), pygame.SRCALPHA)
    # Whatever is transparent shows the white of the coaster.
    square.fill(c.CARD_FACE)
    square.blit(picture, (-left, -top))
    size = min(side, _SIZE)
    return pygame.transform.smoothscale(square, (size, size))


# How a camera was held, as noted in its pictures: quarter turns to the left
# and whether the picture has to be mirrored before.
_ORIENTATIONS = {
    2: (0, True),
    3: (2, False),
    4: (2, True),
    5: (1, True),
    6: (3, False),
    7: (3, True),
    8: (1, False),
}
_ORIENTATION_TAG = 0x0112


def _orientation(content: bytes) -> int:
    """The orientation in the Exif data of a JPEG file; 1 if there is none."""

    if content[:2] != b"\xff\xd8":
        return 1
    try:
        position = 2
        while content[position] == 0xFF and content[position + 1] != 0xDA:
            length = struct.unpack_from(">H", content, position + 2)[0]
            exif = content[position + 4 : position + 2 + length]
            if content[position + 1] == 0xE1 and exif[:6] == b"Exif\0\0":
                return _orientation_in(exif[6:])
            position += 2 + length
    except (IndexError, struct.error):
        pass
    return 1


def _orientation_in(tiff: bytes) -> int:
    order = "<" if tiff[:2] == b"II" else ">"
    directory = struct.unpack_from(order + "I", tiff, 4)[0]
    for index in range(struct.unpack_from(order + "H", tiff, directory)[0]):
        entry = directory + 2 + index * 12
        if struct.unpack_from(order + "H", tiff, entry)[0] == _ORIENTATION_TAG:
            return struct.unpack_from(order + "H", tiff, entry + 8)[0]
    return 1
