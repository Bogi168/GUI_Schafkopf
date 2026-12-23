"""Builds a current pygame; python-for-android itself only knows 2.1.0, which
doesn't work with the Python version of the game."""

from pythonforandroid.recipes.pygame import Pygame2Recipe


class PygameRecipe(Pygame2Recipe):
    version = "2.6.1"
    # Unlike the archive on GitHub this one contains the generated C files.
    url = "https://files.pythonhosted.org/packages/source/p/pygame/pygame-{version}.tar.gz"
    sha512sum = (
        "67ae07be50822dac5b2ce4b04a04920dc22ac4d43c348e2a95646c7646ca82b8"
        "22a1fd7b89a295406581969303235831e00aeec4ea29e975a80f8013170eee5d"
    )


recipe = PygameRecipe()
