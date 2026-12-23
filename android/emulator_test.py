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


def adb(*args: str, check: bool = True) -> bytes:
    return subprocess.run(["adb", *args], check=check, capture_output=True).stdout


def shell(command: str) -> str:
    return adb("shell", command, check=False).decode(errors="replace")


class Phone:
    def __init__(self, screenshots: Path) -> None:
        self.screenshots = screenshots
        self.count = 0

    def picture(self, name: str) -> None:
        self.count += 1
        path = self.screenshots / f"{self.count:02}_{name}.png"
        path.write_bytes(adb("exec-out", "screencap", "-p"))

    def assert_running(self) -> None:
        if not shell(f"pidof {PACKAGE}").strip():
            raise SystemExit("The app is not running any more")


def main() -> None:
    apk, screenshots = sys.argv[1], Path(sys.argv[2])
    screenshots.mkdir(parents=True, exist_ok=True)
    phone = Phone(screenshots)
    adb("install", "-r", apk)
    adb("logcat", "-c")
    try:
        shell(f"am start -W -n {PACKAGE}/org.kivy.android.PythonActivity")
        time.sleep(1)
        phone.picture("start")
        time.sleep(25)
        phone.picture("first_page")
        phone.assert_running()
    finally:
        log = adb("logcat", "-d", check=False)
        (screenshots / "logcat.txt").write_bytes(log)


if __name__ == "__main__":
    main()
