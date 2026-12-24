"""A window that uses every pixel of a Retina display.

pygame opens its windows without the flag for it (its `allow_highdpi` has no
effect, as pygame 2.6.1 compiles it to 0), so macOS enlarges a picture of half
the size and everything looks blurry. Here the window comes from the same SDL
library that pygame uses, but directly, and the graphics card scales the canvas.
pygame still delivers the events of the window.
"""

from __future__ import annotations

import ctypes
import sys
from ctypes import POINTER, byref, c_char_p, c_int, c_uint32, c_void_p

import pygame

_CENTERED = 0x2FFF0000
_RESIZABLE, _ALLOW_HIGHDPI = 0x20, 0x2000
_FULLSCREEN_DESKTOP = 0x1001
_ACCELERATED = 0x2
_ARGB8888 = 0x16362004
_MASKS = (0xFF0000, 0xFF00, 0xFF)
_STREAMING = 1
_LINEAR = 1


class _SdlRect(ctypes.Structure):
    _fields_ = [("x", c_int), ("y", c_int), ("w", c_int), ("h", c_int)]


def _sdl_function(sdl: ctypes.CDLL, name: str, result: type | None, *arguments: type):
    function = getattr(sdl, name)
    function.restype = result
    function.argtypes = arguments
    return function


class SharpWindow:
    """Shows a canvas as large as the window allows."""

    def __init__(self, title: str, size: tuple[int, int], canvas: pygame.Surface) -> None:
        """Raises an OSError if there can't be such a window."""

        if canvas.get_bitsize() != 32 or canvas.get_masks()[:3] != _MASKS:
            raise OSError("The canvas has an unexpected format")
        # The library is found through a module of pygame that uses it.
        sdl = ctypes.CDLL(pygame.display.__file__)
        try:
            self._load_functions(sdl)
        except AttributeError as error:
            raise OSError("SDL can't be reached") from error
        self._window = self._create_window(
            title.encode(), _CENTERED, _CENTERED, *size, _RESIZABLE | _ALLOW_HIGHDPI
        )
        self._renderer = self._window and self._create_renderer(
            self._window, -1, _ACCELERATED
        )
        self._texture = self._renderer and self._create_texture(
            self._renderer, _ARGB8888, _STREAMING, *canvas.get_size()
        )
        if not self._texture:
            self.close()
            raise OSError("SDL can't open the window")
        self._set_scale_mode(self._texture, _LINEAR)
        self._is_fullscreen = False

    def _load_functions(self, sdl: ctypes.CDLL) -> None:
        pointer, number = c_void_p, POINTER(c_int)
        self._create_window = _sdl_function(
            sdl, "SDL_CreateWindow", pointer, c_char_p, c_int, c_int, c_int, c_int, c_uint32
        )
        self._create_renderer = _sdl_function(
            sdl, "SDL_CreateRenderer", pointer, pointer, c_int, c_uint32
        )
        self._create_texture = _sdl_function(
            sdl, "SDL_CreateTexture", pointer, pointer, c_uint32, c_int, c_int, c_int
        )
        self._set_scale_mode = _sdl_function(
            sdl, "SDL_SetTextureScaleMode", c_int, pointer, c_int
        )
        self._get_size = _sdl_function(
            sdl, "SDL_GetWindowSize", None, pointer, number, number
        )
        self._get_pixels = _sdl_function(
            sdl, "SDL_GetRendererOutputSize", c_int, pointer, number, number
        )
        self._get_mouse = _sdl_function(sdl, "SDL_GetMouseState", c_uint32, number, number)
        self._update = _sdl_function(
            sdl, "SDL_UpdateTexture", c_int, pointer, pointer, pointer, c_int
        )
        self._clear = _sdl_function(sdl, "SDL_RenderClear", c_int, pointer)
        self._copy = _sdl_function(
            sdl, "SDL_RenderCopy", c_int, pointer, pointer, pointer, POINTER(_SdlRect)
        )
        self._show = _sdl_function(sdl, "SDL_RenderPresent", None, pointer)
        self._set_fullscreen = _sdl_function(
            sdl, "SDL_SetWindowFullscreen", c_int, pointer, c_uint32
        )
        self._destroy = _sdl_function(sdl, "SDL_DestroyWindow", None, pointer)

    @property
    def size(self) -> tuple[int, int]:
        """In the units of mouse positions, not in pixels."""

        width, height = c_int(), c_int()
        self._get_size(self._window, byref(width), byref(height))
        return width.value, height.value

    @property
    def pixels(self) -> tuple[int, int]:
        width, height = c_int(), c_int()
        self._get_pixels(self._renderer, byref(width), byref(height))
        return width.value, height.value

    @property
    def pointer(self) -> tuple[int, int]:
        """Where the mouse is; pygame only knows it for its own window."""

        x, y = c_int(), c_int()
        self._get_mouse(byref(x), byref(y))
        return x.value, y.value

    def present(self, canvas: pygame.Surface) -> None:
        """Shows the canvas in the middle, with black margins if the window has
        another shape."""

        width, height = self.pixels
        canvas_width, canvas_height = canvas.get_size()
        scale = min(width / canvas_width, height / canvas_height)
        shown = (round(canvas_width * scale), round(canvas_height * scale))
        rect = _SdlRect((width - shown[0]) // 2, (height - shown[1]) // 2, *shown)
        self._update(self._texture, None, canvas._pixels_address, canvas.get_pitch())
        self._clear(self._renderer)
        self._copy(self._renderer, self._texture, None, byref(rect))
        self._show(self._renderer)

    def toggle_fullscreen(self) -> None:
        self._is_fullscreen = not self._is_fullscreen
        self._set_fullscreen(self._window, _FULLSCREEN_DESKTOP if self._is_fullscreen else 0)

    def close(self) -> None:
        if self._window:
            self._destroy(self._window)
            self._window = None


def open_sharp_window(
    title: str, size: tuple[int, int], canvas_size: tuple[int, int]
) -> tuple[SharpWindow, pygame.Surface] | None:
    """The window and a canvas for it, or None where pygame's own window will do
    or has to."""

    if sys.platform != "darwin" or pygame.display.get_driver() != "cocoa":
        return None
    # pygame wants a window of its own before it converts any picture.
    pygame.display.set_mode((1, 1), pygame.HIDDEN)
    canvas = pygame.Surface(canvas_size).convert()
    try:
        return SharpWindow(title, size, canvas), canvas
    except OSError as error:
        print(f"The window won't be as sharp as possible: {error}")
        return None
