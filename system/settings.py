"""What the game remembers between two starts."""

from __future__ import annotations

import json
from pathlib import Path

from system.translations import DEFAULT_LANGUAGE, Language

SETTINGS_FILE = Path.home() / ".schafkopf" / "settings.json"


def load_language() -> Language:
    """The language chosen last. A missing or damaged file is no reason not to
    play, so it leads to the default."""

    try:
        settings = json.loads(SETTINGS_FILE.read_text(encoding="utf-8"))
        return Language[settings["language"]]
    except (OSError, ValueError, KeyError, TypeError):
        return DEFAULT_LANGUAGE


def save_language(language: Language) -> None:
    """Remembers the language if the file can be written; if not, the choice
    only lasts until the game is closed."""

    try:
        SETTINGS_FILE.parent.mkdir(parents=True, exist_ok=True)
        SETTINGS_FILE.write_text(
            json.dumps({"language": language.name}), encoding="utf-8"
        )
    except OSError:
        pass
