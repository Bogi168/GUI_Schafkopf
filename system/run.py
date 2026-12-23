import argparse
import os

from system.Renderer import ConsoleRenderer
from schafkopf_classes.match_journal import MATCH_FILE
from schafkopf_classes.Schafkopf import Schafkopf

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Play Schafkopf")
    parser.add_argument(
        "--console",
        action="store_true",
        help="Run in the terminal instead of the pygame GUI.",
    )
    parser.add_argument(
        "--phone",
        action="store_true",
        help="Show the layout of the Android app.",
    )
    args = parser.parse_args()

    if args.console:
        renderer = ConsoleRenderer()
        game = Schafkopf(
            renderer=renderer,
            base_price=10,
            call_price=20,
            alone_price=30,
            match_file=MATCH_FILE,
        )
        game.main()
    else:
        if args.phone:
            # The layout is chosen once, when the GUI is imported.
            os.environ["SCHAFKOPF_PHONE"] = "1"
        from system.gui import GUIRenderer

        renderer = GUIRenderer()
        game = Schafkopf(
            renderer=renderer,
            base_price=10,
            call_price=20,
            alone_price=30,
            match_file=MATCH_FILE,
        )
        renderer.run(game.main)
