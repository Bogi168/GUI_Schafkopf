"""The window for Retina displays. There is none in the tests, so only what
the renderer does with it can be tested."""

import os

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")

import pygame
import pytest

from system.gui import renderer as renderer_module
from system.gui.renderer import GUIRenderer
from system.gui.sharp_window import SharpWindow, open_sharp_window


class _FakeWindow:
    size = (1512, 949)
    pointer = (756, 474)

    def __init__(self):
        self.shown = []
        self.toggled = 0

    def present(self, canvas):
        self.shown.append(canvas)

    def toggle_fullscreen(self):
        self.toggled += 1


@pytest.fixture
def renderer(monkeypatch):
    window = _FakeWindow()

    def open_window(_title, _size, canvas_size):
        pygame.display.set_mode((1, 1), pygame.HIDDEN)
        return window, pygame.Surface(canvas_size).convert()

    monkeypatch.setattr(renderer_module, "open_sharp_window", open_window)
    return GUIRenderer()


def test_only_macos_gets_a_window_of_its_own():
    pygame.init()

    assert open_sharp_window("Schafkopf", (1280, 800), (2560, 1600)) is None
    assert GUIRenderer()._sharp_window is None


def test_an_unsuitable_canvas_is_refused():
    with pytest.raises(OSError):
        SharpWindow("Schafkopf", (100, 100), pygame.Surface((10, 10), depth=24))


def test_the_canvas_is_shown_and_clicks_are_found_on_it(renderer, monkeypatch):
    monkeypatch.setattr(renderer_module.c, "IS_PHONE", False)
    renderer._present()

    assert renderer._sharp_window.shown == [renderer.canvas]
    # The canvas is centered in a window of another shape.
    scale = min(1512 / renderer_module.c.WINDOW_WIDTH, 949 / renderer_module.c.WINDOW_HEIGHT)
    assert renderer._canvas_scale == scale
    middle = (renderer_module.c.WINDOW_WIDTH // 2, renderer_module.c.WINDOW_HEIGHT // 2)
    for x, y in (renderer._to_canvas((756, 474)), renderer._pointer_position()):
        assert abs(x - middle[0]) <= 1 and abs(y - middle[1]) <= 1


def test_f11_reaches_the_window(renderer):
    renderer._toggle_fullscreen()

    assert renderer._sharp_window.toggled == 1


def test_closing_the_window_ends_the_game(renderer, monkeypatch):
    class Ended(Exception):
        pass

    def end(_code):
        raise Ended

    monkeypatch.setattr(renderer_module.os, "_exit", end)
    monkeypatch.setattr(renderer_module.pygame, "quit", lambda: None)
    pygame.event.clear()
    pygame.event.post(pygame.event.Event(pygame.WINDOWCLOSE))

    with pytest.raises(Ended):
        renderer._main_loop()
