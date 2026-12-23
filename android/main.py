"""Starts the game inside the Android app; the counterpart of system/run.py."""

import os

# The directory of the app that survives updates. Has to be set before the
# game is imported, since the saved match and the settings lie below it.
os.environ["HOME"] = os.environ["ANDROID_PRIVATE"]
# "Back" opens the menu of the game instead of closing the app.
os.environ["SDL_ANDROID_TRAP_BACK_BUTTON"] = "1"
os.environ["SDL_RENDER_SCALE_QUALITY"] = "linear"

from schafkopf_classes.match_journal import MATCH_FILE  # noqa: E402
from schafkopf_classes.Schafkopf import Schafkopf  # noqa: E402
from system.gui import GUIRenderer  # noqa: E402

renderer = GUIRenderer()
game = Schafkopf(
    renderer=renderer,
    base_price=10,
    call_price=20,
    alone_price=30,
    match_file=MATCH_FILE,
)
renderer.run(game.main)
