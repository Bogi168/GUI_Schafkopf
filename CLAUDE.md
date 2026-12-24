# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Commands

All commands must be run from the project root, as imports use package-relative paths.

**Run the game (pygame GUI):**
```bash
python3 -m system.run
```

**Run the game in the terminal (no GUI):**
```bash
python3 -m system.run --console
```

**Show the phone layout on the computer:**
```bash
python3 -m system.run --phone
```

**Run all tests:**
```bash
python3 -m pytest tests/
```

**Run a single test file:**
```bash
python3 -m pytest tests/test_card_decision_validator.py
```

**Run a single test by name:**
```bash
python3 -m pytest tests/test_card_decision_validator.py::test_name
```

**Measure whether a change makes the bots stronger:**
```bash
python3 -m benchmarks.bot_duel --baseline HEAD --deals 3000 [--part cards|bidding] [--mode Solo] [--unit]
```

## Testing

Any new behavior must be covered by tests, and the full suite (`python3 -m pytest tests/`) must pass before considering a change done — do not leave existing tests broken.

## Git workflow

After completing any meaningful unit of work — a bug fix, a new feature, a refactor — commit the changes and push to GitHub immediately. This ensures there is always a recoverable state on the remote.

- Commit only the files relevant to the change; do not use `git add .` blindly.
- Write commit messages in the imperative mood and keep the subject line under 72 characters. Add a short body when the *why* is not obvious from the diff.
- Push every commit to `origin/main` straight away — do not batch multiple commits before pushing.

## Knowledge graph

`graphify-out/` (ignored by git, so it may be missing) holds a knowledge graph of this project. Ask it first when a question is about connections: what depends on a class, what a larger change would affect, how two parts work together.

```bash
graphify query "<question>"
graphify path "<A>" "<B>"
graphify explain "<name>"
```

Search with `grep` instead when looking for a certain text or a single place in the code. The graph is only a map: read the current code before changing it, and don't trust edges marked `INFERRED` without checking.

Git hooks (`graphify hook install`, once per clone) update the code part in the background after every commit, so uncommitted changes are not in it. Changes to the documentation need `/graphify . --update`.

## Architecture

The game is orchestrated by `schafkopf_classes/Schafkopf.py`, which owns the main loop, deals cards, collects game-mode choices, and fires `game.play_game()`. One human `Player` and three `Bot` instances are created at startup; the `Bot` subclass overrides every decision method with `player_classes/game_choice.py` (which game to play, accepting a Hochzeit or Ramsch), `player_classes/bot_strategy.py` (rules of thumb for doubling, the called Sau and the Hochzeit swap), `player_classes/shooting.py` (shooting and answering a shot) and `player_classes/card_play_strategy.py` (card play). `player_classes/score_knowledge.py` tells a bot the score as far as it can know it, and `player_classes/partner_suspicion.py` lets it act on a hunch about the callsau owner before `team_knowledge.py` has proof.

Games are chosen by expected value: `player_classes/game_evaluation.py` plays every playable game to the end in 60 imagined deals (respecting table position, stakes and who doubled) and `game_choice.py` picks the best one if it beats passing. Passing has a value of its own (others play, or a Ramsch follows). Its constants (`_SAUSPIEL_OVERESTIMATE`, `_RAMSCH_CHANCES`, ...) are measured, so they need recalibrating when the card play in `hand_simulation.py` changes much. One exception to expected value: a hand with exactly one trump always offers a Hochzeit.

The rules of thumb only propose a card. `player_classes/lookahead.py` then imagines 40 ways the hidden cards may be spread, plays every sensible card to the end in each and overrules the proposal if another card is clearly better. Hands that go with the bidding are preferred (`player_classes/bidding_clues.py`). A few lead rules always hold (`_is_against_practice`): opponents of the chooser seek the callsau and leave trumps alone unless they dominate them, the chooser's side leads no beatable Herz Sau/Zehn early, the chooser of a Sauspiel starts with trumps, and the last to act doesn't let a full card go that could be trumped. After an unanswered shot `is_active_team` no longer tells who chose the game; use `CardPlayContext.plays_for_chooser` for how to play and `is_active_team` for the points needed. It runs on `player_classes/hand_simulation.py`, a number-based copy of the game rules: a change to the validators, card powers or scoring must be mirrored there (`tests/test_hand_simulation.py` compares the moves and trick winners). Tests that play whole hands lower `lookahead._IMAGINED_HANDS`, `shooting._IMAGINED_HANDS` and `game_evaluation._IMAGINED_DEALS` to stay fast. The way the imagined players choose their cards decides the quality of both the bidding and the card play. New bot modules belong into `_STRATEGY_MODULES` of the benchmark.

Shooting works like the lookahead: `shooting.py` imagines 100 ways the hidden cards may be spread and shoots if doubling and becoming the active team gains enough on average. How much is enough differs per game, because imagined opponents of a lone chooser do better than real ones; the `_MIN_GAIN_*` were measured by playing hands with and without each shot, so check them again when `hand_simulation.py` or `bidding_clues.py` change much. A Wenz or Geier takes a trump majority, a Tout a sure trick. When bots decide about doubling, `Player.doublers` holds those who doubled before them; `bot_strategy.is_worth_doubling` is also what `game_evaluation.py` uses to imagine the hands of others.

Bots may only use their own hand and public information (`CardPlayContext`), never other players' cards; `tests/test_bot_duel.py` enforces this. Good play differs between game modes, so measure a new card-play rule per mode and role with `benchmarks/bot_duel.py` (candidate against three bots of an earlier revision, on identical deals) and enable it only where it helps. Confirm on other seeds (`--first-seed`) than the ones used for tuning.

### Game mode system

Each game mode lives in `game_classes/game_modes/` and is a subclass of `Game` (ABC). Modes self-register via the `@GameRegistry.register_game` decorator. The rank field on each class determines priority when multiple players want to choose.

Instantiation uses a two-step factory: `Schafkopf.get_game` calls `game_mode.gather_kwargs(chooser, schafkopf)`, which collects all constructor arguments (including interactive player input for things like sau color or trump color), then constructs the game. Each mode's `gather_kwargs` calls `super().gather_kwargs` and then extends the dict.

`Geier` is a `Wenz` subclass that only swaps the trump type (Ober), power calculator and validator. `ColoredWenz` and `ColoredGeier` add a trump color through `ColoredGameMixin`, which `Solo` uses as well; bots recognise them by their 11 trumps and Wenz/Geier by their 4. Modes with `is_barred_by_default` (Geier, the colored ones and their Touts) start crossed out in `Schafkopf.__init__`; the console has no menu to bring them back. Bots know modes by rank (`_ALONE_GAMES` in `game_choice.py` mirrors the ranks), so changing ranks makes older revisions useless as benchmark baseline.

### Per-game customisation via composition

Rather than putting game-specific logic in `Game`, each concrete game composes the right collaborators in its `__init__`:

| Collaborator | Purpose | Example subclasses |
|---|---|---|
| `CardPowerCalculator` | Card ordering and round winner | `SauspielCardPowerCalculator`, `WenzCardPowerCalculator`, `GeierCardPowerCalculator`, `SoloCardPowerCalculator` |
| `CardDecisionValidator` | Legal-move enforcement | `SauspielCardDecisionValidator` (enforces callsau rules), `WenzCardDecisionValidator`, `GeierCardDecisionValidator` |
| `TeamBuilder` | Team formation | `SauspielTeamBuilder` (finds callsau owner), `AloneTeamBuilder` and subclasses |
| `RunnersCalculator` | Laufende count | `WenzRunnersCalculator` (minimum 2), `RamschRunnersCalculator` (minimum 0) |
| `GameValueCalculator` | Scoring formula | `SauspielGameValueCalculator`, `ToutGameValueCalculator` (doubles, no schneider/black) |
| `WinnersSelector` | Who won | `RamschWinnersSelector` (most points loses), `ToutWinnersSelector` (all-or-nothing) |

### Rendering abstraction

`system/Renderer.py` defines the `Renderer` ABC with semantic render methods (`render`, `render_hand`, `render_played_card`, `render_trick_winner`, `render_game_result`) and ask methods (`ask_player_name`, `ask_play_again`, `ask_yes_no`, `ask_game_mode`, `ask_color`, `ask_card`). All game and player classes receive a `Renderer` instance — no direct `print`/`input` calls outside the renderer implementations. All display strings are pure functions in `system/text.py`.

The GUI can be switched between German (default) and English at any time (`TableState.language`, remembered by `system/settings.py` in `~/.schafkopf/settings.json`; tests are redirected to a temporary file in `conftest.py`; the console stays English). Texts are created and stored in English and translated only when drawn: wrap whatever `system/gui/` draws in `state.translate(...)` and add the German text to `_GERMAN` in `system/translations.py`. A text with names or numbers in it has to be a `Phrase(template, **values)`, not an f-string. `tests/test_translations.py` draws every screen in both languages and finds texts without a translation.

Two implementations exist:

- `ConsoleRenderer` (in `system/Renderer.py`) — prints to stdout and reads from stdin. Used via `python3 -m system.run --console`.
- `GUIRenderer` (in `system/gui/`) — a pygame table view. Default for `python3 -m system.run`.

#### GUI architecture (`system/gui/`)

- `renderer.py` — `GUIRenderer`. Game logic (`Schafkopf.main()`) runs on a daemon background thread started by `GUIRenderer.run()`; the pygame event/draw loop runs on the main thread (required on macOS). All shared state lives in a `TableState` (`state.py`) guarded by `self.lock` (`threading.RLock`).
- Blocking `ask_*` calls use a request/response pattern: the game thread sets `state.pending` to a `PendingRequest` and blocks on a `threading.Event`; the main loop renders the corresponding modal and calls `_submit(value)` on click/keypress, which sets the result and the event.
- Seats are fixed for the whole game by `Renderer.set_players()`, called once from `Schafkopf.main()` with the canonical turn-order player list: seat 0 is always the human (bottom), and 1/2/3 (left/top/right) follow in turn order, so the next player to act always sits next to whoever just acted. `_ensure_seat` then just looks up the fixed seat for a player.
- All layout uses logical `WINDOW_WIDTH`×`WINDOW_HEIGHT` coordinates; `painter.Painter` multiplies them by `RENDER_SCALE` when drawing onto the larger `self.canvas` (supersampling), so draw through it rather than with `pygame.draw` directly; `_present` scales it to fit the resizable/fullscreen OS window each frame (aspect-preserved, letterboxed) and `_to_canvas` maps mouse input back to canvas coordinates, so all layout in `constants.py` stays absolute. F11 toggles fullscreen.
- `Schafkopf.main` collects stakes via `Renderer.ask_prices` (a concrete no-op default the console inherits; the GUI shows a settings modal), including the Ramsch limit (`None` = unlimited), which caps the final Ramsch value and is known to the bots through `Stakes`. An in-game menu (the button on the side slate or Esc, `state.menu_open`) overlays Resume/New match/Quit and holds the game at its next `_pause`, and the play-again screen offers a "New match"; renderers only return a `PlayAgainDecision`, and `Schafkopf.start_new_match` zeroes everyone's money. "New match" in the menu abandons the hand in the middle: the main thread sets `_match_abandoned`, and the game thread raises `MatchAbandonedError` at its next `_pause` or `_request`, which `Schafkopf.main` answers with a new match. So never use `time.sleep` in `GUIRenderer`, and don't swallow that error.
- `Schafkopf.ask_games` asks which games may be played, after the name and again for every new match, starting from the last choice (`Renderer.ask_barred_games`, also a no-op default for the console). The choice lives in `GameDecisionValidator.barred_games` and applies to the human and the bots alike; `may_volunteer` keeps anybody from offering to play without an allowed game to choose. With the Ramsch barred, a hand nobody wants to play is thrown in.
- The pencil next to the human's name opens an editor (`state.name_editor_open`) that captures clicks and keys while the game goes on. `_close_name_editor` changes `Player.player_name` on the main thread, so never compare players by name or keep a copy of it.
- Between two pages before the match, and while a saved hand is repeated, no request is pending. `state.is_changing_screen` then keeps the last picture, so that the table doesn't flash up. It ends with the next `_request` or the first real `_pause`.
- Quitting always goes through `_show_farewell`, from the menu as well as after a hand. The game thread then stops at its next `_pause` or `_request`, so that the saved match stays where the player left it.
- "Players and design" in the menu opens a screen of its own (`design_view.py`, `state.design_open`; the menu stays open behind it, so the game waits). What is chosen there is a `Design` (`system/design.py`, saved by `system/settings.py`): table, card back, card set, and names and pictures of the bots. "Standard design" only resets the look; names and pictures have a button per bot. A new table belongs into `_TABLES` in `images.py`, a new back into `_BACKS` in `cards.py`, both with a name in `design.py` and a translation.
- Printed card sets are one picture of the whole deck each (`card_sheets.py`), lying in `assets/card_sets/`. `tools/prepare_card_sets.py` cuts them out of `card_set_images/`, replaces the letters that an AI got wrong when enlarging them, and makes them exactly as large as a card in the hand, which is therefore not scaled. These pictures are the work of others, so git ignores them and they must not be committed to the public repository; a set without its picture isn't offered. That is also why the app built on GitHub only has the standard set; `android/sign_apk.py` adds the others on the computer that signs it. Never put an app with them on GitHub, whose artifacts anybody can download. Printed cards are narrower: ask `card_size`, don't assume `HAND_CARD_SIZE`.
- `pictures.py` opens the file dialog of the system without waiting for it (the main loop asks `PicturePicker.chosen`) and keeps a small square copy in `~/.schafkopf/pictures`. On Android `android/java/.../PicturePicker.java` receives the answer and only writes a file: a callback into Python would freeze the app, since pygame holds the GIL while another app is in front.
- On a Mac the window comes from `sharp_window.py`, which talks to pygame's SDL library through `ctypes`: pygame can't open a window with the full resolution of a Retina display. pygame's own window is hidden then (`_window` is not set), and closing arrives as `WINDOWCLOSE` instead of `QUIT`. Everywhere else, and in the tests, there is only pygame's window.
- Only the human's name belongs to the saved match; those of the bots come from the design (`_RecordedDecisions.rename`).
- Visual concept: an oak inn table where everything written sits on a chalk slate. `constants.py` holds layout, palette and the bundled Grenze fonts (`assets/fonts/`, OFL); `images.py` loads artwork and builds the cached wood/slate textures; `cards.py` draws the deck; `widgets.py` has `Button`/`TextInput`.
- `table_view.py` draws seats, hand, trick, animations and the side slate (current game, balances, buttons); `panels.py` draws all dialogs. Dialogs asked during a hand must leave the player's own cards visible.

#### Phone layout and Android app

- `constants.IS_PHONE` chooses the layout once, at import: on Android, or with the variable `SCHAFKOPF_PHONE` that `--phone` sets. The block `if IS_PHONE:` in `constants.py` replaces the positions of the desktop layout (1280 × 600 instead of 1280 × 800 units), so a new position belongs into both. `IS_ANDROID` is only for what a computer can't do.
- `tests/test_phone.py` starts itself, `test_gui_panels.py` and `test_translations.py` again in the phone layout. Every dialog needs room there, too: questions end above `HAND_TOP`, and names are written in the upper 42 % because the keyboard covers the rest.
- On a phone a tap counts when the finger lets go (`_CLICK_EVENT`), nothing is highlighted without a finger (`_pointer_position`), text comes from `TEXTINPUT` instead of `KEYDOWN`, and "Back" is `K_AC_BACK`. Texts say "tap" instead of "click".
- On Android the canvas is a part of the window (`_open_android_window`), so `Painter.background` and `Painter.veil` cover the margins as well; don't fill the canvas directly.
- `android/build_apk.sh` builds the app with python-for-android, normally on GitHub (`.github/workflows/android.yml`), which then plays a hand in an emulator with `android/emulator_test.py`. That script taps on fixed positions, so moving buttons in the phone layout means changing it. App and screenshots end up in the draft release `android-app`; `android/sign_apk.py` signs the app with `android/schafkopf-key.pem`, which is ignored by git and must never be committed or replaced.
- A phone only draws a picture if it differs from the last one (`GUIRenderer._is_outdated`). It compares `TableState.snapshot()`, so whatever a picture depends on has to be in `TableState`, or an animation has to be listed in `is_animated`. The pulsing highlight of whose turn it is counts as different 20 times a second (`pulse_step`). While a picture is drawn the game thread waits for the lock, so slow pictures slow down the whole game; the app logs their duration (`adb logcat -s python`).
- pygame has to be compiled with `-O3` (`android/recipes/pygame`): python-for-android doesn't optimise it by itself, and on ARM drawing then takes a hundred times longer. The emulator hides this, because its PC processor only gets three times slower.
- The number of commits is the version of the app: Android refuses to install an older one over a newer one.

### Continuing a match after a restart

`schafkopf_classes/match_journal.py` saves how the match stood before the hand and every decision since (each shuffled deck, each answer of a player) to `~/.schafkopf/match.json`, after every decision. `Schafkopf._continue_match` restores the former and plays the hand again with the noted decisions; `Renderer.set_fast_forward` skips the pauses meanwhile. This only works if the course of a hand depends on nothing but those decisions, so:

- A new method with which a player decides something has to be listed in `player_classes/recorded_players.py` (`tests/test_continue_match.py` checks this), and any other randomness in the flow of a hand has to go through `journal.decide`.
- A noted hand that doesn't fit any more, e.g. after a change of the rules, is dealt again. Raise `_FORMAT` when the file itself changes.
- Only `system/run.py` passes a `match_file`; tests and benchmarks write nothing.

### Circular-import pattern

All cross-package type references use `from __future__ import annotations` plus a `TYPE_CHECKING` guard. Runtime imports only appear in `__init__` bodies or at module level when truly needed.

### Money and scoring flow

After all rounds: `Game.handle_winners()` → `WinnersSelector` picks winners → `GameValueCalculator.calculate_game_value()` computes a cent value (base + runners + schneider/black + doubles) → `MoneyDistributer.distribute_money()` adjusts `player.money`. Runners are counted before play starts (`calculate_runners_amount`) using cards still in players' hands.
