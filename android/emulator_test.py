"""Installs the app in a running Android emulator and plays a little.

Usage: python3 android/emulator_test.py schafkopf.apk screenshots/
Fails if the app crashes; the screenshots are for looking at.
"""

from __future__ import annotations

import re
import struct
import subprocess
import sys
import time
import zlib
from pathlib import Path

PACKAGE = "de.bogi.schafkopf"
ACTIVITY = f"{PACKAGE}/org.kivy.android.PythonActivity"
_TEST_COLOR = (255, 0, 255)
# The workflow adds a card set of this colour to the app, see `sign_apk.py`.
CARD_SET_COLOR = (0, 200, 255)


def adb(*args: str, check: bool = True) -> bytes:
    return subprocess.run(["adb", *args], check=check, capture_output=True).stdout


def shell(command: str) -> str:
    return adb("shell", command, check=False).decode(errors="replace")


class Phone:
    """Positions are given in the units of system/gui/constants.py."""

    def __init__(self, screenshots: Path) -> None:
        self.screenshots = screenshots
        self.count = 0
        size = shell("wm size").split()[-1]
        self.width, self.height = sorted((int(x) for x in size.split("x")), reverse=True)

    def tap(self, x: float, y: float, wait: float = 1.0) -> None:
        # The canvas of 1280 x 600 units lies in the middle, two pixels a unit.
        left, top = self.width / 2 - 1280, self.height / 2 - 600
        shell(f"input tap {round(left + x * 2)} {round(top + y * 2)}")
        time.sleep(wait)

    def start(self, wait: float) -> None:
        shell(f"am start -W -n {ACTIVITY}")
        time.sleep(wait)

    def picture(self, name: str) -> None:
        self.count += 1
        path = self.screenshots / f"{self.count:02}_{name}.png"
        path.write_bytes(adb("exec-out", "screencap", "-p"))

    def color_at(self, x: float, y: float) -> tuple[int, ...]:
        screen = adb("exec-out", "screencap")
        width, height = struct.unpack_from("<II", screen)
        header = len(screen) - width * height * 4
        column, row = round(width / 2 - 1280 + x * 2), round(height / 2 - 600 + y * 2)
        return tuple(screen[header + (row * width + column) * 4 :][:3])

    def assert_color(self, x: float, y: float, expected: tuple[int, ...], what: str) -> None:
        color = self.color_at(x, y)
        if any(abs(a - b) > 30 for a, b in zip(color, expected)):
            raise SystemExit(f"{what}: there is {color} instead of {expected}")

    def assert_running(self) -> None:
        if not shell(f"pidof {PACKAGE}").strip():
            raise SystemExit("The app is not running any more")


def play(phone: Phone) -> None:
    """Says no to everything and taps on card after card, which is enough for a
    whole hand up to its result."""

    for turn in range(40):
        phone.tap(550, 226, 0.3)
        for x in range(82, 930, 58):
            phone.tap(x, 510, 0)
        time.sleep(2)
        if turn % 4 == 0:
            phone.picture(f"turn_{turn}")
        phone.assert_running()


def write_picture(path: Path, width: int, height: int, color: tuple[int, ...]) -> None:
    """A picture of a single colour, without the need for a library."""

    def chunk(kind: bytes, content: bytes) -> bytes:
        checksum = struct.pack(">I", zlib.crc32(kind + content))
        return struct.pack(">I", len(content)) + kind + content + checksum

    header = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    pixels = zlib.compress((b"\0" + bytes(color) * width) * height)
    path.write_bytes(
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", header)
        + chunk(b"IDAT", pixels)
        + chunk(b"IEND", b"")
    )


def _tap_on_picture(phone: Phone) -> None:
    """Finds the only picture of the phone in whatever app Android shows."""

    for attempt in range(10):
        time.sleep(3)
        shell("uiautomator dump /sdcard/window.xml")
        window = shell("cat /sdcard/window.xml")
        (phone.screenshots / f"picker_{attempt}.xml").write_text(window)
        for node in re.findall(r"<node [^>]*>", window):
            bounds = re.search(r'bounds="\[(\d+),(\d+)\]\[(\d+),(\d+)\]"', node)
            if bounds and re.search(r"Photo taken|test_picture", node):
                left, top, right, bottom = map(int, bounds.groups())
                shell(f"input tap {(left + right) // 2} {(top + bottom) // 2}")
                return
    raise SystemExit("Android doesn't offer the test picture")


def change_design(phone: Phone) -> None:
    """Gives a bot a picture and the table a cloth, starting from the menu, and
    returns to the menu."""

    phone.tap(640, 294, 3)
    phone.picture("design")
    phone.tap(402, 181, 3)
    phone.picture("picker")
    _tap_on_picture(phone)
    time.sleep(8)
    phone.picture("picture_chosen")
    phone.assert_running()
    phone.assert_color(128, 156, _TEST_COLOR, "The picture of the bot")
    phone.tap(932, 159, 3)
    phone.picture("green_felt")
    phone.assert_color(936, 416, CARD_SET_COLOR, "The added card set")
    phone.tap(936, 416, 3)
    phone.picture("card_set")
    phone.assert_running()
    phone.tap(754, 416, 3)
    phone.tap(1110, 528)


def main() -> None:
    apk, screenshots = sys.argv[1], Path(sys.argv[2])
    screenshots.mkdir(parents=True, exist_ok=True)
    phone = Phone(screenshots)
    adb("install", "-r", apk)
    # Android explains the full screen once, right above the name.
    shell("settings put secure immersive_mode_confirmations confirmed")
    picture = screenshots / "test_picture.png"
    write_picture(picture, 200, 200, _TEST_COLOR)
    adb("push", str(picture), "/sdcard/Pictures/test_picture.png")
    adb("logcat", "-c")
    try:
        phone.start(1)
        phone.picture("start")
        time.sleep(20)
        phone.picture("name")
        # On the keyboard of the emulator; its keys are given in pixels.
        for x, y in ((947, 672), (675, 672), (540, 791), (675, 672), (947, 672), (2440, 791)):
            shell(f"input tap {x} {y}")
            time.sleep(0.3)
        time.sleep(1)
        phone.picture("name_written")
        phone.tap(760, 196)
        phone.picture("games")
        phone.tap(840, 430)
        phone.picture("stakes")
        phone.tap(840, 413, 7)
        phone.picture("dealt")
        phone.assert_running()

        shell("input keyevent KEYCODE_BACK")
        time.sleep(1)
        phone.picture("menu_by_back")
        change_design(phone)
        shell("input keyevent KEYCODE_BACK")
        shell("input keyevent KEYCODE_HOME")
        time.sleep(5)
        phone.picture("other_app")
        phone.start(3)
        phone.picture("back_in_game")
        phone.assert_running()

        play(phone)
        time.sleep(8)
        phone.picture("after_playing")

        shell(f"am force-stop {PACKAGE}")
        phone.start(12)
        phone.picture("continue_match")
        phone.tap(840, 282, 4)
        phone.picture("continued")
        phone.assert_running()

        phone.tap(1134, 533)
        phone.picture("menu")
        phone.tap(640, 422, 2)
        phone.picture("farewell")
        time.sleep(6)
        phone.picture("closed")
        if shell(f"pidof {PACKAGE}").strip():
            raise SystemExit("The app is still running after quitting")
        phone.start(12)
        phone.picture("started_again")
        phone.assert_running()
    finally:
        log = adb("logcat", "-d", check=False)
        (screenshots / "logcat.txt").write_bytes(log)
        words = (" python  :", "AndroidRuntime", " DEBUG ", " SDL ")
        for line in log.decode(errors="replace").splitlines():
            if any(word in line for word in words) and "extracting" not in line:
                print(line)


if __name__ == "__main__":
    main()
