"""Closing the game at any moment and continuing the match later."""

import json
import os
import random
import threading
import time
from unittest.mock import MagicMock

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")

import pytest

from card_classes.Cards import Card, Color, Type
from game_classes.game_modes.GameRegistry import GameRegistry
from game_classes.game_modes.Ramsch import Ramsch
from player_classes import game_evaluation, lookahead
from player_classes.Player import Bot, Player
from player_classes.recorded_players import _RecordedDecisions
from schafkopf_classes.match_journal import MatchJournal, SavedMatch
from schafkopf_classes.Schafkopf import Schafkopf
from system.gui import renderer as gui
from system.gui.renderer import GUIRenderer
from system.Renderer import PlayAgainDecision
from system.translations import Language


class _Closed(BaseException):
    """The window was closed: nothing in the game may catch this."""


@pytest.fixture(autouse=True)
def quick_bots(monkeypatch):
    monkeypatch.setattr(lookahead, "_IMAGINED_HANDS", 3)
    monkeypatch.setattr(game_evaluation, "_IMAGINED_DEALS", 3)


@pytest.fixture
def match_file(tmp_path):
    return tmp_path / "schafkopf" / "match.json"


def _renderer(seed=0, hands=1):
    """A human who does anything legal and stops after `hands` hands."""

    rng = random.Random(seed)
    renderer = MagicMock()
    renderer.ask_player_name.return_value = "Anna"
    renderer.ask_continue_match.return_value = True
    # Everything is allowed, so that rare games come up as well.
    renderer.ask_barred_games.side_effect = lambda games, barred: frozenset()
    renderer.ask_prices.return_value = (10, 20, 50, 300)
    renderer.ask_yes_no.side_effect = lambda player, kind, allow_yes=True: (
        allow_yes and rng.random() < 0.6
    )
    renderer.ask_game_mode.side_effect = lambda player, options, quitting_possible: (
        rng.choice(list(options.values()))
    )
    renderer.ask_color.side_effect = lambda player, options, kind: rng.choice(
        list(options.values())
    )
    renderer.ask_card.side_effect = lambda player, player_cards, legal_mask, is_swap=False: (
        rng.choice([index for index, legal in enumerate(legal_mask) if legal])
    )
    renderer.ask_play_again.side_effect = [PlayAgainDecision.PLAY_AGAIN] * (hands - 1) + [
        PlayAgainDecision.QUIT
    ]
    return renderer


def _schafkopf(renderer, match_file):
    return Schafkopf(
        renderer=renderer, base_price=10, call_price=20, alone_price=30, match_file=match_file
    )


def _situation(schafkopf):
    """Everything there is to know about the match."""

    return (
        [
            (
                player.player_name,
                player.money,
                sorted(map(repr, player.player_cards)),
                sorted(map(repr, player.collected_cards)),
                player.table_position,
                player.doublers,
                player.stakes,
            )
            for player in schafkopf.seating
        ],
        [player.player_name for player in schafkopf.players],
        [player.player_name for player in schafkopf.game_choosers],
        schafkopf.amount_game_value_doubles,
        schafkopf.game_decision_validator.barred_games,
    )


def _shown(renderer):
    """What was shown of the hand, apart from the questions."""

    calls = []
    for name, args, kwargs in renderer.method_calls:
        if name.startswith("render_") and name not in ("render_hand", "render_farewell"):
            if name != "render_game_result":
                calls.append((name, repr(args), repr(kwargs)))
    return calls


def _watch_live_decisions(monkeypatch, notice):
    """Calls `notice(kind, seat)` before every decision that is really made."""

    decide = MatchJournal.decide

    def watched(self, kind, seat, ask, *args, **kwargs):
        def noticed():
            notice(kind, seat)
            return ask()

        return decide(self, kind, seat, noticed, *args, **kwargs)

    monkeypatch.setattr(MatchJournal, "decide", watched)


# Between them these seeds bring up every kind of question. With a negative one
# nobody wants to play, which is rare otherwise and leads to a Ramsch.
_SEEDS = range(-6, 24)


def _play_and_collect(monkeypatch, match_file, seed):
    """Plays a hand; returns the file, the situation and what was shown
    before each of its decisions."""

    random.seed(seed)
    renderer = _renderer(seed)
    schafkopf = _schafkopf(renderer, match_file)
    moments = []
    with monkeypatch.context() as patch:
        if seed < 0:
            for player_class in (Player, Bot):
                patch.setattr(player_class, "ask_want_choose_game", lambda *_, **__: False)
        _watch_live_decisions(
            patch,
            lambda kind, seat: moments.append(
                (match_file.read_text(), kind, seat, _situation(schafkopf), _shown(renderer))
            ),
        )
        schafkopf.main()
    return moments, schafkopf


@pytest.mark.parametrize("seed", _SEEDS)
def test_the_match_goes_on_exactly_where_it_was_closed(monkeypatch, match_file, seed):
    moments, _ = _play_and_collect(monkeypatch, match_file, seed)
    assert len(moments) > 6

    for saved, kind, seat, situation, shown in moments:
        match_file.write_text(saved)
        renderer = _renderer()
        schafkopf = _schafkopf(renderer, match_file)
        reached = []

        def close(kind, seat):
            reached.append((kind, seat, _situation(schafkopf), _shown(renderer)))
            raise _Closed

        with monkeypatch.context() as patch:
            _watch_live_decisions(patch, close)
            with pytest.raises(_Closed):
                schafkopf.main()

        assert reached == [(kind, seat, situation, shown)]
        assert match_file.read_text() == saved
        renderer.ask_player_name.assert_not_called()
        renderer.ask_barred_games.assert_not_called()
        renderer.ask_prices.assert_not_called()


def test_every_kind_of_decision_is_tried_above(monkeypatch, match_file):
    kinds = set()
    for seed in _SEEDS:
        moments, _ = _play_and_collect(monkeypatch, match_file, seed)
        kinds |= {kind for _, kind, *_ in moments}
        match_file.unlink()

    decisions = {name for name in vars(_RecordedDecisions) if name.startswith(("ask", "get"))}
    assert kinds == decisions | {"choose_game_mode", "shuffle"}


def test_every_decision_of_a_player_is_recorded():
    def decisions(player_class):
        return {n for n in vars(player_class) if n.startswith(("ask_", "get_", "choose_"))}

    assert decisions(Player) | decisions(Bot) == decisions(_RecordedDecisions)


def test_a_finished_hand_is_not_repeated_after_quitting(monkeypatch, match_file):
    _, first = _play_and_collect(monkeypatch, match_file, seed=1)
    money = [player.money for player in first.seating]
    assert any(money)

    saved = first.journal.load()
    assert saved.money == money
    assert saved.decisions == []
    assert first.seating[saved.starter_seat] is first.starter

    renderer = _renderer(seed=2)
    second = _schafkopf(renderer, match_file)
    second.main()
    assert (second.base_price, second.call_price, second.alone_price) == (10, 20, 50)
    assert second.ramsch_limit == 300
    assert second.game_decision_validator.barred_games == frozenset()
    assert renderer.ask_play_again.call_count == 1


def test_closing_at_the_result_pays_only_once(monkeypatch, match_file):
    random.seed(3)
    renderer = _renderer(seed=3)
    renderer.ask_play_again.side_effect = _Closed
    first = _schafkopf(renderer, match_file)
    with pytest.raises(_Closed):
        first.main()

    renderer = _renderer()
    second = _schafkopf(renderer, match_file)
    second.main()

    # Nothing was left to decide, so the result is on the table again.
    assert _situation(second) == _situation(first)
    renderer.ask_card.assert_not_called()


def test_starting_over_keeps_the_old_match_until_the_new_one_begins(
    monkeypatch, match_file
):
    _play_and_collect(monkeypatch, match_file, seed=1)
    saved = match_file.read_text()
    renderer = _renderer()
    renderer.ask_continue_match.return_value = False

    def new_name():
        assert match_file.read_text() == saved
        return "Berta"

    renderer.ask_player_name.side_effect = new_name
    schafkopf = _schafkopf(renderer, match_file)
    schafkopf.main()

    assert schafkopf.journal.load().player_name == "Berta"


@pytest.mark.parametrize("ramsch_limit", [None, 250])
def test_starting_over_offers_the_settings_of_the_last_match(match_file, ramsch_limit):
    barred = frozenset({Ramsch})
    saved = SavedMatch("Anna", [0] * 4, 0, 15, 40, 80, ramsch_limit, barred)
    MatchJournal(renderer=MagicMock(), path=match_file).begin_hand(saved)
    renderer = _renderer()
    renderer.ask_continue_match.return_value = False

    schafkopf = _schafkopf(renderer, match_file)
    schafkopf.main()

    renderer.ask_prices.assert_called_once_with(
        base_price=15, call_price=40, alone_price=80, ramsch_limit=ramsch_limit
    )
    renderer.ask_barred_games.assert_called_once()
    assert renderer.ask_barred_games.call_args.kwargs["barred"] == barred
    # They are only an offer.
    assert schafkopf.base_price == renderer.ask_prices.return_value[0]
    assert schafkopf.game_decision_validator.barred_games == frozenset()


def test_the_first_match_offers_the_usual_settings(match_file):
    renderer = _renderer()

    _schafkopf(renderer, match_file).main()

    renderer.ask_prices.assert_called_once_with(
        base_price=10, call_price=20, alone_price=30, ramsch_limit=None
    )
    assert renderer.ask_barred_games.call_args.kwargs["barred"] == {
        game for game in GameRegistry.all_games() if game.is_barred_by_default
    }


def test_a_new_match_is_saved_before_its_first_hand(monkeypatch, match_file):
    _, schafkopf = _play_and_collect(monkeypatch, match_file, seed=1)
    monkeypatch.setattr(schafkopf, "ask_games", MagicMock(side_effect=_Closed))

    with pytest.raises(_Closed):
        schafkopf.start_new_match()

    assert schafkopf.journal.load().money == [0] * 4


def test_a_new_name_is_saved_at_once(monkeypatch, match_file):
    _, schafkopf = _play_and_collect(monkeypatch, match_file, seed=1)

    schafkopf.seating[0].rename("Berta")

    assert schafkopf.journal.load().player_name == "Berta"


# ---------------------------------------------------------------------------
# files that can't be used
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "damage",
    [
        lambda content: None,
        lambda content: [],
        lambda content: {},
        lambda content: {**content, "format": 0},
        lambda content: {**content, "money": [1, 2]},
        lambda content: {**content, "starter_seat": 4},
        lambda content: {**content, "barred_games": ["Bettel"]},
        lambda content: {**content, "decisions": [["shuffle"]]},
        lambda content: {**content, "decisions": [["ask", 0, {"card": ["PIK", "SAU"]}]]},
    ],
)
def test_an_unreadable_match_is_not_offered(monkeypatch, match_file, damage):
    _play_and_collect(monkeypatch, match_file, seed=1)
    content = json.loads(match_file.read_text())
    match_file.write_text(json.dumps(damage(content)))
    renderer = _renderer()

    _schafkopf(renderer, match_file).main()

    renderer.ask_continue_match.assert_not_called()
    renderer.ask_player_name.assert_called_once()


def test_without_a_file_nothing_is_offered_or_written(tmp_path):
    renderer = _renderer()

    _schafkopf(renderer, None).main()

    renderer.ask_continue_match.assert_not_called()
    assert not list(tmp_path.rglob("*.json"))


def test_an_unwritable_file_does_not_stop_the_match(tmp_path):
    (tmp_path / "file").write_text("")
    renderer = _renderer()

    _schafkopf(renderer, tmp_path / "file" / "match.json").main()

    renderer.render_farewell.assert_called_once()


@pytest.mark.parametrize("position", [0, 1, 5, -1])
def test_a_hand_that_fits_no_more_is_dealt_again(monkeypatch, match_file, position):
    moments, _ = _play_and_collect(monkeypatch, match_file, seed=1)
    content = json.loads(moments[-1][0])
    content["money"] = [30, -10, -10, -10]
    # The card is on no hand at this point, or it isn't a card's turn at all.
    content["decisions"][position][2] = {"card": ["HERZ", "SAU"]}
    content["decisions"][position][0] = "get_card_play_decision"
    content["decisions"][position][1] = 3
    match_file.write_text(json.dumps(content))
    renderer = _renderer(seed=4)
    schafkopf = _schafkopf(renderer, match_file)
    dealt = []
    begin_hand = schafkopf._begin_hand

    def noted():
        begin_hand()
        dealt.append([player.money for player in schafkopf.seating])

    monkeypatch.setattr(schafkopf, "_begin_hand", noted)
    schafkopf.main()

    assert dealt[0] == [30, -10, -10, -10]
    renderer.render_farewell.assert_called_once()


def test_an_error_while_really_playing_is_not_hidden(monkeypatch, match_file):
    renderer = _renderer()
    schafkopf = _schafkopf(renderer, match_file)
    monkeypatch.setattr(
        schafkopf, "players_choose_game", MagicMock(side_effect=ZeroDivisionError)
    )

    with pytest.raises(ZeroDivisionError):
        schafkopf.main()


def test_everything_that_can_be_decided_survives_the_file(match_file):
    values = [True, False, None, Color.GRUEN, *GameRegistry.all_games()]
    values.append([Card(color, card_type) for color in Color for card_type in Type])
    journal = MatchJournal(renderer=MagicMock(), path=match_file)
    match = SavedMatch("Jörg", [1, 2, 3, -6], 2, 10, 20, 30, None, frozenset({Ramsch}))
    journal.begin_hand(match)
    for value in values:
        journal.decide("kind", 1, lambda value=value: value)

    assert MatchJournal(renderer=MagicMock(), path=match_file).load() == match


# ---------------------------------------------------------------------------
# the real GUI
# ---------------------------------------------------------------------------


def _wait_for(condition):
    deadline = time.time() + 20
    while not condition():
        assert time.time() < deadline, "The game thread is stuck."
        time.sleep(0.001)


def _start(match_file):
    renderer = GUIRenderer()
    schafkopf = _schafkopf(renderer, match_file)
    threading.Thread(target=schafkopf.main, daemon=True).start()
    return renderer


def _click(renderer, value):
    renderer.table_view.draw((0, 0))
    buttons = {b.value: b for b in renderer.table_view.hit_test().buttons}
    renderer._handle_click(buttons[value].rect.center)


def _on_the_table(state):
    return (
        state.human_hand,
        state.hand_sizes,
        state.center_cards,
        state.previous_round_cards,
        state.seat_names,
        state.doubler_seats,
        state.shooter_seats,
        state.current_game_mode,
        state.current_game_mode_chooser_seat,
        state.current_game_mode_detail,
        [player.money for player in state.seat_players],
    )


def test_the_table_looks_the_same_after_a_restart(match_file, monkeypatch):
    random.seed(5)
    durations = [n for n in dir(gui) if n.endswith(("_DURATION", "_DELAY", "_HIGHLIGHT"))]
    with monkeypatch.context() as quick:
        for name in durations:
            quick.setattr(gui, name, 0.0)
        quick.setattr(gui.random, "uniform", lambda *_args: 0.0)
        first = _start(match_file)
        state = first.state
        cards_played = 0
        while cards_played < 3 or state.pending is None or state.pending.kind != "card":
            _wait_for(lambda: state.pending is not None)
            pending = state.pending
            if pending.kind == "card":
                first._submit(pending.legal_mask.index(True))
                cards_played += 1
            elif pending.kind == "player_name":
                first._submit("Anna")
            elif pending.kind == "games":
                first._submit(frozenset())
            elif pending.kind == "prices":
                first._submit(dict(state.settings_prices))
            else:
                first._submit(pending.options[-1][1])
            _wait_for(lambda: state.pending is not pending)
            _wait_for(lambda: state.pending is not None)

    # Now with all the waiting there is in a real match.
    second = _start(match_file)
    second.state.language = Language.ENGLISH
    _wait_for(lambda: second.state.pending is not None)
    assert second.state.pending.title == "Welcome back, Anna!"
    started = time.time()
    _click(second, True)
    _wait_for(lambda: second.state.pending is not None and second.state.pending.kind == "card")

    assert time.time() - started < 5
    assert _on_the_table(second.state) == _on_the_table(state)
    assert second.state.pending == state.pending
    # From here on there is time to watch again.
    _wait_for(lambda: not second._fast_forward)


@pytest.mark.parametrize("moment", ["dealing", "card"])
def test_nobody_plays_on_behind_the_farewell(match_file, monkeypatch, moment):
    for name in ("_SHUFFLE_DURATION", "_DEAL_CARD_DURATION", "_PLAY_SLIDE_DURATION"):
        monkeypatch.setattr(gui, name, 0.002)
    for name in ("_CHOICE_ANNOUNCEMENT_DELAY", "_TRICK_WINNER_HIGHLIGHT"):
        monkeypatch.setattr(gui, name, 0.002)
    monkeypatch.setattr(gui.random, "uniform", lambda *_args: 0.002)
    match = SavedMatch("Anna", [0] * 4, 1, 10, 20, 30, None, frozenset())
    MatchJournal(renderer=MagicMock(), path=match_file).begin_hand(match)
    renderer = _start(match_file)
    state = renderer.state
    _wait_for(lambda: state.pending is not None)
    _click(renderer, True)
    if moment == "dealing":
        _wait_for(lambda: state.dealing_card is not None)
    else:
        while state.pending is None or state.pending.kind != "card":
            _wait_for(lambda: state.pending is not None)
            pending = state.pending
            if pending.kind != "card":
                renderer._submit(pending.options[-1][1])
                _wait_for(lambda: state.pending is not None and state.pending is not pending)
        renderer._submit(state.pending.legal_mask.index(True))

    state.menu_open = True
    renderer.table_view.draw((0, 0))
    menu = {b.value: b for b in renderer.table_view.hit_test().menu_buttons}
    renderer._handle_click(menu["quit"].rect.center)
    assert state.farewell is not None
    # Whoever is thinking right now may finish the thought.
    time.sleep(0.3)
    saved = match_file.read_text()
    time.sleep(0.3)

    assert match_file.read_text() == saved
    assert state.pending is None
    assert MatchJournal(renderer=MagicMock(), path=match_file).load().decisions
