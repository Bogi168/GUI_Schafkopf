# GUI Schafkopf

A Bavarian Schafkopf card game for one human player and three computer
opponents, written in Python. It comes with a pygame table view and a
plain-terminal mode, and the bots play with rule-aware heuristics: they
choose the game with the best expected value, infer teams and voids from the
cards played, schmier, pull trumps, run away with the callsau, and defend
Touts. Before playing a card they imagine how the hidden cards might be spread and think the
hand through - without ever looking at anybody's cards.

## Game modes

| Mode | Description |
|---|---|
| Sauspiel | The classic partner game: the chooser calls a Sau, its owner is the secret teammate. Sau-Zwang and Davonlaufen are enforced. |
| Hochzeit | A player with exactly one trump offers it; chooser and partner swap a card. |
| Wenz | Only the four Unter are trump, the chooser plays alone. |
| Geier | Like a Wenz, but with the four Ober as trumps. Off by default. |
| Colored Wenz / Colored Geier | Farbwenz and Farbgeier: a Wenz or Geier with a trump color chosen like in a Solo. Off by default. |
| Solo | Ober, Unter and a chosen color are trump, the chooser plays alone. |
| Tout (Solo, Wenz, Geier and the colored ones) | The chooser must win every single trick; doubled value. |
| Ramsch | Nobody wanted to play: most points loses, Durchmarsch wins. Its price can be capped before the match. |

Before every match you can cross out games that shouldn't be played, neither by
the bots nor by you (GUI only). Every kind of Geier and Colored Wenz starts
crossed out the first time; click a game to bring it in.

The GUI speaks German (default) and English. Switch between them with the buttons
in the top right corner of the start pages or in the menu. The choice is kept in
`~/.schafkopf/settings.json`.

The pencil next to your name at the table lets you change it at any time.

You can close the game at any time, even in the middle of a hand. The next start
offers to continue exactly where you left off, or to start over. The match is kept
in `~/.schafkopf/match.json`. Whoever starts over is offered the games
and stakes of the last match.

Doubling (Legen), shooting (Schießen/Zurückschießen), Schneider, Schwarz and
Laufende are all part of the scoring, and every player's money balance is
tracked across games.

## Requirements

- Python 3.12+
- [pygame](https://www.pygame.org/) (only for the GUI mode): `pip install pygame`

## Running

From the project root:

```bash
# pygame GUI (default)
python3 -m system.run

# terminal mode, no pygame needed
python3 -m system.run --console
```

## Android app

The app can be downloaded from the
[latest release](https://github.com/Bogi168/GUI_Schafkopf/releases/latest).

GitHub builds the app after every push to `main` and tries it in an emulator
(`.github/workflows/android.yml`). The app has a layout of its own for the wide,
low screen of a phone; `python3 -m system.run --phone` shows it on a computer.

The build is unsigned, and Android only installs signed apps. An update has to be
signed with the same key as the installed app, or Android refuses it:

```bash
gh release download android-app --pattern schafkopf-unsigned.apk --clobber
python3 android/sign_apk.py schafkopf-unsigned.apk Schafkopf.apk
```

This also adds the printed card sets, if their pictures are on the computer. They
are the work of others, so sign an app for a release with `--without-card-sets`.

The key `android/schafkopf-key.pem` is not in the repository. Whoever loses it has
to uninstall the app before installing a new one, and loses the saved match.

## Tests

```bash
python3 -m pytest tests/
```

## Project layout

```
android/            Everything that is only needed for the Android app
benchmarks/         Measures how strong the bots play
card_classes/       Cards, deck, card power calculators
game_classes/       Game (ABC), game modes, rounds, teams, runners
input_validators/   Legal-move and game-choice validation
money_handling/     Winners selection, game value, money distribution
player_classes/     Player/Bot, bot heuristics, team-knowledge inference
schafkopf_classes/  Schafkopf orchestrator (main loop)
system/             Renderer ABC, console renderer, pygame GUI, display texts
tests/              pytest suite
```

The architecture is described in more detail in [CLAUDE.md](CLAUDE.md).

## Credits

- **Suit symbols** by Infanf, from Wikimedia Commons (public domain):
  [acorns](https://commons.wikimedia.org/wiki/File:Bay_eichel.svg),
  [leaves](https://commons.wikimedia.org/wiki/File:Bay_gras.svg),
  [hearts](https://commons.wikimedia.org/wiki/File:Bay_herz.svg) and
  [bells](https://commons.wikimedia.org/wiki/File:Bay_schellen.svg)
- **Portraits of the bots** generated with Nano Banana, Google's image AI; they
  show no real people
- **Fonts** Grenze and Grenze Gotisch, under the SIL Open Font License; its text is
  next to the fonts in `system/gui/assets/fonts/`
