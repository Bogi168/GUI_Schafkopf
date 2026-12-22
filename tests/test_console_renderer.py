import random

import pytest

from player_classes import game_evaluation, lookahead
from player_classes.Player import Bot, Player
from schafkopf_classes.Schafkopf import Schafkopf
from system.Renderer import ConsoleRenderer, PlayAgainDecision


@pytest.mark.parametrize(
    "answer, expected",
    [("y", PlayAgainDecision.PLAY_AGAIN), ("n", PlayAgainDecision.QUIT)],
)
def test_ask_play_again_maps_answer_to_decision(monkeypatch, answer, expected):
    monkeypatch.setattr("builtins.input", lambda *_args: answer)

    assert ConsoleRenderer().ask_play_again() is expected


def test_render_hand_shows_the_cards_of_the_human(capsys, eichel_sau, herz_ober):
    renderer = ConsoleRenderer()
    human = Player("Human", renderer, game_decision_validator=None)

    renderer.render_hand(player=human, cards=[eichel_sau, herz_ober])

    output = capsys.readouterr().out
    assert "Human" in output
    assert eichel_sau.card_name in output
    assert herz_ober.card_name in output


def test_render_hand_keeps_the_cards_of_a_bot_secret(capsys, eichel_sau):
    renderer = ConsoleRenderer()
    bot = Bot("Bot 1", renderer, game_decision_validator=None)

    renderer.render_hand(player=bot, cards=[eichel_sau])

    assert capsys.readouterr().out == ""


@pytest.mark.parametrize("seed", range(3))
def test_console_never_prints_a_bot_hand_during_a_whole_hand(
    monkeypatch, capsys, seed
):
    monkeypatch.setattr(lookahead, "_IMAGINED_HANDS", 2)
    monkeypatch.setattr(game_evaluation, "_IMAGINED_DEALS", 2)
    random.seed(seed)

    def answer(prompt: str) -> str:
        if "name" in prompt.lower():
            return "Human"
        # Try one answer after the other until the prompt accepts one: "n" for
        # yes/no questions, the numbers for picking a card.
        return next(answers)

    def cycle():
        while True:
            yield from ("n", "1", "2", "3", "4", "5", "6", "7", "8")

    answers = cycle()
    monkeypatch.setattr("builtins.input", answer)

    Schafkopf(
        renderer=ConsoleRenderer(), base_price=10, call_price=20, alone_price=50
    ).main()

    output = capsys.readouterr().out
    assert " collected " in output  # the hand was really played
    assert "Human: 1: " in output
    for number in (1, 2, 3):
        assert f"Bot {number}: 1: " not in output


def test_the_console_asks_whether_to_continue(monkeypatch):
    answers = iter(["what", "y", "n"])
    prompts = []

    def answer(prompt):
        prompts.append(prompt)
        return next(answers)

    monkeypatch.setattr("builtins.input", answer)

    assert ConsoleRenderer().ask_continue_match("Anna") is True
    assert ConsoleRenderer().ask_continue_match("Anna") is False
    assert "Welcome back, Anna!" in prompts[0]
