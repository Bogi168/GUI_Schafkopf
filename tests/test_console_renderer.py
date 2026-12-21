import pytest

from system.Renderer import ConsoleRenderer, PlayAgainDecision


@pytest.mark.parametrize(
    "answer, expected",
    [("y", PlayAgainDecision.PLAY_AGAIN), ("n", PlayAgainDecision.QUIT)],
)
def test_ask_play_again_maps_answer_to_decision(monkeypatch, answer, expected):
    monkeypatch.setattr("builtins.input", lambda *_args: answer)

    assert ConsoleRenderer().ask_play_again() is expected
