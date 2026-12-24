"""What the game remembers between two starts."""

from __future__ import annotations

import json
from dataclasses import asdict
from pathlib import Path
from typing import Any

from system.design import BOTS, CARD_BACKS, CARD_SETS, TABLES, Design
from system.translations import DEFAULT_LANGUAGE, Language

SETTINGS_FILE = Path.home() / ".schafkopf" / "settings.json"


def _load() -> dict[str, Any]:
    """A missing or damaged file is no reason not to play."""

    try:
        settings = json.loads(SETTINGS_FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return settings if isinstance(settings, dict) else {}


def _save(name: str, value: Any) -> None:
    """Remembers a setting if the file can be written; if not, the choice only
    lasts until the game is closed."""

    settings = {**_load(), name: value}
    try:
        SETTINGS_FILE.parent.mkdir(parents=True, exist_ok=True)
        SETTINGS_FILE.write_text(
            json.dumps(settings, ensure_ascii=False), encoding="utf-8"
        )
    except OSError:
        pass


def load_language() -> Language:
    """The language chosen last."""

    try:
        return Language[_load()["language"]]
    except (KeyError, TypeError):
        return DEFAULT_LANGUAGE


def save_language(language: Language) -> None:
    _save("language", language.name)


def load_design() -> Design:
    """The design chosen last. Whatever isn't known (any more) is left at its
    default."""

    saved = _load().get("design")
    if not isinstance(saved, dict):
        return Design()
    known: dict[str, Any] = {}
    for name, choices in (("table", TABLES), ("card_back", CARD_BACKS), ("card_set", CARD_SETS)):
        if isinstance(saved.get(name), str) and saved[name] in choices:
            known[name] = saved[name]
    for name in ("bot_names", "bot_pictures"):
        values = saved.get(name)
        if (
            isinstance(values, list)
            and len(values) == BOTS
            and all(isinstance(value, str) for value in values)
        ):
            known[name] = tuple(values)
    return Design(**known)


def save_design(design: Design) -> None:
    _save("design", asdict(design))


def pictures_directory() -> Path:
    """Where the pictures chosen by the player are kept."""

    return SETTINGS_FILE.parent / "pictures"
