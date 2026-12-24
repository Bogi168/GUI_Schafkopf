"""What the player can change about the look of the table. Pure data."""

from __future__ import annotations

from dataclasses import dataclass, replace

# Keys of the choices with their English names; the first is the default.
TABLES = {
    "oak": "Oak",
    "walnut": "Walnut",
    "green_felt": "Green felt",
    "blue_felt": "Blue felt",
    "checked": "Checked cloth",
}
CARD_BACKS = {
    "blue_lozenges": "Blue lozenges",
    "red_lozenges": "Red lozenges",
    "lattice": "Lattice",
    "acorn": "Acorn",
    "night": "Black and gold",
}
CARD_SETS = {
    "standard": "Standard",
    "old_bavarian": "Old Bavarian",
    "tavern": "Tavern",
}

DEFAULT_TABLE = next(iter(TABLES))
DEFAULT_CARD_BACK = next(iter(CARD_BACKS))
DEFAULT_CARD_SET = next(iter(CARD_SETS))

BOTS = 3


@dataclass(frozen=True)
class Design:
    """The bots are counted in turn order from the human on. An empty name or
    picture means the original one; a picture is the path of a file."""

    table: str = DEFAULT_TABLE
    card_back: str = DEFAULT_CARD_BACK
    card_set: str = DEFAULT_CARD_SET
    bot_names: tuple[str, ...] = ("",) * BOTS
    bot_pictures: tuple[str, ...] = ("",) * BOTS

    @property
    def is_standard(self) -> bool:
        """Whether table and cards look as they always did."""

        return self == self.with_standard_look()

    def with_standard_look(self) -> Design:
        """Names and pictures aren't part of the look: they would be lost."""

        return replace(
            self,
            table=DEFAULT_TABLE,
            card_back=DEFAULT_CARD_BACK,
            card_set=DEFAULT_CARD_SET,
        )

    def with_bot_name(self, bot: int, name: str) -> Design:
        return replace(self, bot_names=_replaced(self.bot_names, bot, name))

    def with_bot_picture(self, bot: int, picture: str) -> Design:
        return replace(self, bot_pictures=_replaced(self.bot_pictures, bot, picture))


def _replaced(values: tuple[str, ...], index: int, value: str) -> tuple[str, ...]:
    return (*values[:index], value, *values[index + 1 :])
