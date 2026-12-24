"""Builds pyjnius without `six`, which it doesn't use any more. It would be the
only package without a recipe, and python-for-android fails to install such
packages for a second processor (its pip is broken by then)."""

from pathlib import Path

import pythonforandroid.recipes.pyjnius as original


class PyjniusRecipe(original.PyjniusRecipe):
    depends = [name for name in original.PyjniusRecipe.depends if name != "six"]

    def get_recipe_dir(self):
        # Where the patches are.
        return str(Path(original.__file__).parent)


recipe = PyjniusRecipe()
