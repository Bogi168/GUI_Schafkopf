"""Installs the app in a running Android emulator and plays a little.

Usage: python3 android/emulator_test.py schafkopf.apk screenshots/
Fails if the app crashes; the screenshots are for looking at.
"""

from __future__ import annotations

import subprocess
import sys
import time
from pathlib import Path

PACKAGE = "de.bogi.schafkopf"
ACTIVITY = f"{PACKAGE}/org.kivy.android.PythonActivity"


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

    def assert_running(self) -> None:
        if not shell(f"pidof {PACKAGE}").strip():
            raise SystemExit("The app is not running any more")


def play(phone: Phone) -> None:
    """Says no to everything and taps on card after card. That is enough for a
    whole hand; the button for the next one lies where the cards were."""

    for turn in range(40):
        phone.tap(550, 226, 0.3)
        for x in range(82, 930, 58):
            phone.tap(x, 510, 0)
        time.sleep(2)
        if turn % 4 == 0:
            phone.picture(f"turn_{turn}")
        phone.assert_running()


def main() -> None:
    apk, screenshots = sys.argv[1], Path(sys.argv[2])
    screenshots.mkdir(parents=True, exist_ok=True)
    phone = Phone(screenshots)
    adb("install", "-r", apk)
    # Android explains the full screen once, right above the name.
    shell("settings put secure immersive_mode_confirmations confirmed")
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
        phone.tap(640, 391, 2)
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
