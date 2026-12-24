"""Builds a current pygame; python-for-android itself only knows 2.1.0, which
doesn't work with the Python version of the game."""

from pathlib import Path

from pythonforandroid.recipes.pygame import Pygame2Recipe

# The list of modules for Android was forgotten when pygame moved a part of
# its drawing code to files of its own.
_SURFACE = "surface src_c/surface.c"
_FORGOTTEN = "src_c/simd_blitters_sse2.c src_c/simd_blitters_avx2.c"


class PygameRecipe(Pygame2Recipe):
    version = "2.6.1"
    # Unlike the archive on GitHub this one contains the generated C files.
    url = "https://files.pythonhosted.org/packages/source/p/pygame/pygame-{version}.tar.gz"
    sha512sum = (
        "67ae07be50822dac5b2ce4b04a04920dc22ac4d43c348e2a95646c7646ca82b8"
        "22a1fd7b89a295406581969303235831e00aeec4ea29e975a80f8013170eee5d"
    )

    def prebuild_arch(self, arch):
        modules = Path(self.get_build_dir(arch.arch)) / "buildconfig" / "Setup.Android.SDL2.in"
        text = modules.read_text()
        if _FORGOTTEN not in text:
            modules.write_text(text.replace(_SURFACE, f"{_SURFACE} {_FORGOTTEN}"))
        super().prebuild_arch(arch)

    def get_recipe_env(self, arch):
        env = super().get_recipe_env(arch)
        # Without this nothing is optimised, and a phone draws a hundred times slower.
        env["CFLAGS"] += " -O3 -DNDEBUG"
        return env


recipe = PygameRecipe()
