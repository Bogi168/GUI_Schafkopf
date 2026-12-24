"""The languages the game can be shown in.

English is the language of the code: every text is created in English and only
translated the moment it is drawn, so switching the language also changes what
is already on the table. Texts with names or numbers in them are a `Phrase`,
which remembers what was filled in.
"""

from __future__ import annotations

from enum import Enum
from typing import Any


class Language(Enum):
    """The value is what the language calls itself."""

    ENGLISH = "English"
    GERMAN = "Deutsch"


DEFAULT_LANGUAGE = Language.GERMAN


class Phrase(str):
    """An English text made from a template, e.g. ``"{player} passes."``.

    Values that need a translation themselves have to be a Phrase, too.
    """

    template: str
    values: dict[str, Any]

    def __new__(cls, template: str, **values: Any) -> Phrase:
        phrase = super().__new__(cls, template.format(**values))
        phrase.template = template
        phrase.values = values
        return phrase


def translate(text: str, language: Language) -> str:
    """`text` in the given language; texts without a translation, like names,
    stay as they are."""

    if language is Language.ENGLISH:
        return text
    if not isinstance(text, Phrase):
        return _GERMAN.get(text, text)
    values = {
        name: translate(value, language) if isinstance(value, Phrase) else value
        for name, value in text.values.items()
    }
    return _GERMAN.get(text.template, text.template).format(**values)


_GERMAN: dict[str, str] = {
    # Games; the others have the same name in both languages.
    "Colored Geier": "Farbgeier",
    "Colored Wenz": "Farbwenz",
    "Colored Geier Tout": "Farbgeier Tout",
    "Colored Wenz Tout": "Farbwenz Tout",
    "{color} Sau": "{color}-Sau",
    "{color} trump": "Trumpf: {color}",
    # The only card that isn't called the same
    "King": "König",
    # Before the match
    "Welcome back, {player}!": "Willkommen zurück, {player}!",
    "Continue match": "Weiterspielen",
    "Start over": "Neu anfangen",
    "What is your name?": "Wie heißt du?",
    "Sit down": "Hinsetzen",
    "What may be played?": "Was darf gespielt werden?",
    "Click a game to cross it out or bring it back. This goes for you and the bots.": (
        "Klicke ein Spiel an, um es zu streichen oder zurückzuholen."
        " Das gilt für dich und die Bots."
    ),
    "Continue": "Weiter",
    "What are you playing for?": "Um wie viel spielt ihr?",
    "Base": "Basis",
    "Call": "Ruf",
    "Alone": "Allein",
    "Schneider, Schwarz and each runner": "Schneider, Schwarz und jeder Laufende",
    "Hochzeit, Ramsch and all lone games": "Hochzeit, Ramsch und alle Alleinspiele",
    "Ramsch limit": "Ramsch-Limit",
    "Unlimited": "Keins",
    "Limited": "Begrenzt",
    "Start game": "Spiel starten",
    # Questions during a hand
    "{player}: Do you want to double the game value? (Y/N): ": (
        "{player}: Möchtest du legen? (J/N): "
    ),
    "{player}: Do you want to choose a game (Y/N): ": (
        "{player}: Möchtest du ein Spiel ansagen? (J/N): "
    ),
    "{player}: Do you want to be the partner of the Hochzeit? (Y/N): ": (
        "{player}: Möchtest du bei der Hochzeit mitspielen? (J/N): "
    ),
    "{player}: Do you want to play a Ramsch? (Y/N): ": (
        "{player}: Möchtest du einen Ramsch spielen? (J/N): "
    ),
    "{player}: Do you want to shoot? (Y/N): ": "{player}: Möchtest du schießen? (J/N): ",
    "{player}: Do you want to shoot back? (Y/N): ": (
        "{player}: Möchtest du zurückschießen? (J/N): "
    ),
    "{player}: Which game do you want to choose?": (
        "{player}: Welches Spiel möchtest du ansagen?"
    ),
    "{player}: Which Sau color do you want to play?": (
        "{player}: Welche Sau möchtest du rufen?"
    ),
    "{player}: Which trump color do you want to play?": (
        "{player}: Welche Farbe soll Trumpf sein?"
    ),
    "Choose a card to play": "Wähle eine Karte zum Ausspielen",
    "Choose a card to swap": "Wähle eine Karte zum Tauschen",
    "Tap a game to cross it out or bring it back. This goes for you and the bots.": (
        "Tipp auf ein Spiel, um es zu streichen oder zurückzuholen. Das gilt für dich und die Bots."
    ),
    "{question}: tap it": "{question}: einfach antippen",
    "Last trick. Tap anywhere to close.": "Letzter Stich. Zum Schließen irgendwohin tippen.",
    "{question}: click it or press 1 to {amount}": (
        "{question}: anklicken oder 1 bis {amount} drücken"
    ),
    "Yes": "Ja",
    "No": "Nein",
    "Skip": "Passen",
    # Announcements
    "{player} wants to play.": "{player} möchte spielen.",
    "{player} does not want to play.": "{player} möchte nicht spielen.",
    "{player} doubles the game value!": "{player} legt!",
    "{player} partners the Hochzeit!": "{player} spielt bei der Hochzeit mit!",
    "{player} does not want to partner the Hochzeit.": (
        "{player} möchte bei der Hochzeit nicht mitspielen."
    ),
    "{player} shoots!": "{player} schießt!",
    "{player} shoots back!": "{player} schießt zurück!",
    "{player} passes.": "{player} passt.",
    "{player} chooses {game}.": "{player} sagt {game} an.",
    "{player} chooses {game}": "{player} sagt {game} an",
    "{game} is being played": "{game} wird gespielt",
    "No game was selected.": "Niemand spielt.",
    # The table
    "You": "Du",
    "Balance": "Kontostand",
    "Everyone for themselves": "Jeder für sich",
    "{player} plays": "{player} spielt",
    "{player} plays with {partner}": "{player} spielt mit {partner}",
    "with {partner}": "mit {partner}",
    "Show last trick": "Letzter Stich",
    "Hide last trick": "Stich ausblenden",
    "Last trick. Click anywhere to close.": (
        "Letzter Stich. Zum Schließen irgendwohin klicken."
    ),
    # The result
    "No winner this round": "Diese Runde gewinnt niemand",
    "{player} wins": "{player} gewinnt",
    "{players} and {last} win": "{players} und {last} gewinnen",
    "{points} points": "{points} Punkte",
    "Alone price": "Alleinspiel",
    "Call price": "Sauspiel",
    "Runners": "Laufende",
    "Black": "Schwarz",
    "Doubles": "Verdopplungen",
    "Virgins": "Jungfrauen",
    "Game value": "Spielwert",
    "won": "gewinnt",
    "lost": "verliert",
    "Another round?": "Noch eine Runde?",
    "Play again": "Weiterspielen",
    "New match": "Neue Partie",
    # Menu, farewell, errors
    "Menu": "Menü",
    "Resume": "Fortsetzen",
    "Change your name": "Namen ändern",
    # Fellow players and design
    "Players and design": "Mitspieler und Design",
    "Fellow players": "Mitspieler",
    "on the left": "links von dir",
    "opposite you": "gegenüber",
    "on the right": "rechts von dir",
    "Picture": "Bild",
    "Restore": "Zurücksetzen",
    "Change the name": "Namen des Mitspielers ändern",
    "Choose a picture": "Bild auswählen",
    "This picture can't be read.": "Dieses Bild lässt sich nicht lesen.",
    "Table and cards": "Tisch und Karten",
    "Table": "Tisch",
    "Oak": "Eiche",
    "Walnut": "Nussbaum",
    "Green felt": "Grüner Filz",
    "Blue felt": "Blauer Filz",
    "Checked cloth": "Karierte Tischdecke",
    "Card back": "Kartenrückseite",
    "Blue lozenges": "Blaue Rauten",
    "Red lozenges": "Rote Rauten",
    "Lattice": "Gitter",
    "Acorn": "Eichel",
    "Black and gold": "Schwarz und Gold",
    "Cards": "Karten",
    "Old Bavarian": "Altbayerisch",
    "Tavern": "Wirtshaus",
    "Standard design": "Standard-Design",
    "Done": "Fertig",
    "Save": "Speichern",
    "Cancel": "Abbrechen",
    "Quit": "Beenden",
    "Thank you for playing!": "Danke fürs Mitspielen!",
    "See you next time!": "Bis zum nächsten Mal!",
    "The game crashed - see the console for details.": (
        "Das Spiel ist abgestürzt. Mehr dazu steht in der Konsole."
    ),
}
