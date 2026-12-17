"""ArcadeBlock PS Vita boot shim for the Ren'Py-Vita-8 CPython/SDL runtime.

This replaces the Ren'Py script launcher but retains the upstream Vita CPython
bootstrap and pygame_sdl2 C extensions. It is an adaptation layer, not part of
the upstream Ren'Py project.
"""
from __future__ import annotations

import math
import os
import runpy
import sys

# Vita app storage is persistent and writable. The app0: mount is read-only.
os.environ.setdefault("LOCALAPPDATA", "ux0:data")
os.environ.setdefault("XDG_DATA_HOME", "ux0:data")
os.environ.setdefault("SDL_VIDEO_MINIMIZE_ON_FOCUS_LOSS", "0")
os.environ.setdefault("SDL_TOUCH_MOUSE_EVENTS", "1")
os.environ.setdefault("SDL_MOUSE_TOUCH_EVENTS", "1")

# Ren'Py-Vita-8 unmounts app0: before starting Python and addresses the
# installed application by its ux0:app title-ID path.
APP_HOME = "ux0:app/ABLK00001"

import pygame_sdl2
pygame_sdl2.import_as_pygame()
import pygame
import pygame_sdl2.sndarray as _vita_sndarray
pygame.sndarray = _vita_sndarray
sys.modules["pygame.sndarray"] = _vita_sndarray


class Vector2:
    __slots__ = ("x", "y")

    def __init__(self, x=0.0, y=None):
        if y is None:
            if hasattr(x, "__len__"):
                x, y = x[0], x[1]
            else:
                y = x
        self.x, self.y = float(x), float(y)

    def update(self, x, y=None):
        if y is None:
            x, y = x[0], x[1]
        self.x, self.y = float(x), float(y)

    def copy(self): return Vector2(self.x, self.y)
    def length_squared(self): return self.x * self.x + self.y * self.y
    def length(self): return math.sqrt(self.length_squared())
    def normalize(self):
        n = self.length()
        return Vector2(self.x / n, self.y / n) if n else Vector2()
    def normalize_ip(self): self.update(self.normalize())
    def scale_to_length(self, length):
        n = self.length()
        if not n: raise ValueError("Cannot scale a zero-length vector")
        factor = float(length) / n
        self.x *= factor
        self.y *= factor
    def dot(self, other): return self.x * other[0] + self.y * other[1]
    def distance_to(self, other): return (self - other).length()
    def __iter__(self): return iter((self.x, self.y))
    def __len__(self): return 2
    def __getitem__(self, index): return (self.x, self.y)[index]
    def __repr__(self): return f"Vector2({self.x}, {self.y})"
    def __add__(self, other): return Vector2(self.x + other[0], self.y + other[1])
    def __sub__(self, other): return Vector2(self.x - other[0], self.y - other[1])
    def __mul__(self, value): return Vector2(self.x * value, self.y * value)
    def __rmul__(self, value): return self.__mul__(value)
    def __truediv__(self, value): return Vector2(self.x / value, self.y / value)
    def __neg__(self): return Vector2(-self.x, -self.y)
    def __iadd__(self, other): self.x += other[0]; self.y += other[1]; return self
    def __isub__(self, other): self.x -= other[0]; self.y -= other[1]; return self
    def __imul__(self, value): self.x *= value; self.y *= value; return self
    def __itruediv__(self, value): self.x /= value; self.y /= value; return self


pygame.Vector2 = Vector2

# Pygame_sdl2 omits a few desktop-only flags and cursor operations. ArcadeBlock
# intercepts set_mode for each cartridge, so SCALED is only a compatibility
# marker here. Vita has no desktop cursor to change.
if not hasattr(pygame, "SCALED"):
    pygame.SCALED = 0
if not hasattr(pygame, "SYSTEM_CURSOR_ARROW"):
    pygame.SYSTEM_CURSOR_ARROW = 0
pygame.mouse.set_cursor = lambda *args, **kwargs: None

# Pygame_sdl2 lacks Pygame's optional rounded-rectangle argument and
# exposes ellipse() as center plus radii. Keep the 1.9.15 drawing contract
# while using its native accelerated circle and ellipse primitives.
_raw_rect = pygame.draw.rect
_raw_circle = pygame.draw.circle
_raw_ellipse = pygame.draw.ellipse
_raw_lines = pygame.draw.lines
_raw_line = pygame.draw.line

def _draw_arc(surface, color, rect, start_angle, stop_angle, width=1):
    x, y, w, h = [float(v) for v in rect]
    cx, cy, rx, ry = x + w / 2.0, y + h / 2.0, w / 2.0, h / 2.0
    span = stop_angle - start_angle
    steps = max(8, min(96, int(abs(span) * max(rx, ry) / 5.0)))
    points = []
    for i in range(steps + 1):
        angle = start_angle + span * i / steps
        points.append((
            int(round(cx + math.cos(angle) * rx)),
            int(round(cy - math.sin(angle) * ry)),
        ))
    return _raw_lines(surface, color, False, points, max(1, int(width)))

def _draw_rect(surface, color, rect, width=0, **kwargs):
    x, y, w, h = [int(v) for v in rect]
    radius = kwargs.pop("border_radius", 0)
    corner_radii = (
        kwargs.pop("border_top_left_radius", 0),
        kwargs.pop("border_top_right_radius", 0),
        kwargs.pop("border_bottom_left_radius", 0),
        kwargs.pop("border_bottom_right_radius", 0),
    )
    radius = max((int(radius or 0), *(int(r or 0) for r in corner_radii)))
    if w <= 0 or h <= 0:
        return pygame.Rect(x, y, 0, 0)
    radius = max(0, min(radius, w // 2, h // 2))
    if radius == 0:
        return _raw_rect(surface, color, (x, y, w, h), width)

    if int(width) <= 0:
        # The union of two center rectangles and four native circles creates
        # a true filled rounded rectangle without per-pixel Python drawing.
        _raw_rect(surface, color, (x + radius, y, w - 2 * radius, h), 0)
        _raw_rect(surface, color, (x, y + radius, w, h - 2 * radius), 0)
        for cx, cy in (
            (x + radius, y + radius),
            (x + w - radius, y + radius),
            (x + radius, y + h - radius),
            (x + w - radius, y + h - radius),
        ):
            _raw_circle(surface, color, (cx, cy), radius, 0)
        return pygame.Rect(x, y, w, h)

    # Draw each nested border as four straight edges and four quarter arcs.
    # This preserves the source game's rounded borders at every resolution.
    for inset in range(max(1, int(width))):
        xi, yi = x + inset, y + inset
        wi, hi = w - 2 * inset, h - 2 * inset
        if wi <= 0 or hi <= 0:
            break
        ri = max(0, min(radius - inset, wi // 2, hi // 2))
        if ri == 0:
            _raw_rect(surface, color, (xi, yi, wi, hi), 1)
            break
        _raw_line(surface, color, (xi + ri, yi), (xi + wi - ri, yi), 1)
        _raw_line(surface, color, (xi + wi, yi + ri), (xi + wi, yi + hi - ri), 1)
        _raw_line(surface, color, (xi + wi - ri, yi + hi), (xi + ri, yi + hi), 1)
        _raw_line(surface, color, (xi, yi + hi - ri), (xi, yi + ri), 1)
        _draw_arc(surface, color, (xi, yi, 2 * ri, 2 * ri), math.pi / 2, math.pi, 1)
        _draw_arc(surface, color, (xi + wi - 2 * ri, yi, 2 * ri, 2 * ri), 0, math.pi / 2, 1)
        _draw_arc(surface, color, (xi + wi - 2 * ri, yi + hi - 2 * ri, 2 * ri, 2 * ri), 3 * math.pi / 2, 2 * math.pi, 1)
        _draw_arc(surface, color, (xi, yi + hi - 2 * ri, 2 * ri, 2 * ri), math.pi, 3 * math.pi / 2, 1)
    return pygame.Rect(x, y, w, h)

def _draw_ellipse(surface, color, rect, width=0):
    x, y, w, h = [int(v) for v in rect]
    if w <= 0 or h <= 0:
        return pygame.Rect(x, y, 0, 0)
    # Pygame uses a bounding Rect; pygame_sdl2's native primitive uses
    # (center_x, center_y, radius_x, radius_y).
    center = (x + w // 2, y + h // 2, max(1, w // 2), max(1, h // 2))
    return _raw_ellipse(surface, color, center, width)

pygame.draw.rect = _draw_rect
pygame.draw.ellipse = _draw_ellipse
pygame.draw.arc = _draw_arc

# pygame_sdl2 exposes SDL's Uint16 audio format code (AUDIO_S16SYS)
# rather than Pygame's signed size value (-16). Translate on mixer open.
_VITA_AUDIO_S16 = 0x8010  # Little-endian S16, the Vita's native audio format.
_native_mixer_init = pygame.mixer.init
_native_mixer_pre_init = pygame.mixer.pre_init

def _vita_audio_size(size):
    return _VITA_AUDIO_S16 if int(size) == -16 else size

def _vita_mixer_pre_init(frequency=22050, size=-16, channels=2, buffersize=4096):
    # pygame.init() calls the registered native init directly, so translate
    # the stored pre-init format before that happens.
    return _native_mixer_pre_init(frequency, _vita_audio_size(size), channels, buffersize)

def _vita_mixer_init(frequency=22050, size=-16, channels=2, buffer=4096, **kwargs):
    return _native_mixer_init(frequency=frequency, size=_vita_audio_size(size),
                              channels=channels, buffer=buffer, **kwargs)

pygame.mixer.pre_init = _vita_mixer_pre_init
pygame.mixer.init = _vita_mixer_init

# pygame.mixer.Sound(buffer=...) accepts raw PCM in Pygame. pygame_sdl2.Sound
# expects a file or readable WAV stream. Preserve isinstance() semantics.
_NativeSound = pygame.mixer.Sound

class _SoundMeta(type):
    def __instancecheck__(cls, instance):
        return isinstance(instance, _NativeSound)

class _Sound(metaclass=_SoundMeta):
    def __new__(cls, file=None, buffer=None, **kwargs):
        if buffer is not None:
            import io
            import wave
            if isinstance(buffer, memoryview):
                buffer = buffer.tobytes()
            elif hasattr(buffer, "tobytes"):
                # WireBlock passes a 2D NumPy PCM array directly to Sound.
                # Serialize its contiguous C-order samples, not Python rows.
                try:
                    buffer = buffer.tobytes(order="C")
                except TypeError:
                    buffer = buffer.tobytes()
            elif not isinstance(buffer, (bytes, bytearray)):
                buffer = bytes(buffer)
            spec = pygame.mixer.get_init() or (44100, -16, 2)
            rate, fmt, channels = int(spec[0]), int(spec[1]), int(spec[2])
            if fmt not in (-16, 16, _VITA_AUDIO_S16, 0x9010):
                raise ValueError("Vita sound adapter expects signed 16-bit PCM")
            wav_buffer = io.BytesIO()
            with wave.open(wav_buffer, "wb") as wav:
                wav.setnchannels(channels)
                wav.setsampwidth(2)
                wav.setframerate(rate)
                wav.writeframes(bytes(buffer))
            wav_buffer.seek(0)
            file = wav_buffer
        if file is None:
            raise TypeError("Sound requires a file or PCM buffer")
        return _NativeSound(file)

pygame.mixer.Sound = _Sound

# pygame_sdl2 exposes one volume per mixer channel, while ArcadeBlock's
# audio bridge may call the Pygame stereo set_volume(left, right) form.
_NativeChannel = pygame.mixer.Channel

class _ChannelAdapter:
    def __init__(self, channel_id):
        self._channel = _NativeChannel(int(channel_id))

    def set_volume(self, left, right=None):
        if right is None:
            return self._channel.set_volume(float(left))
        # The Vita SDL_mixer port has no per-channel stereo panning API.
        # Averaging the requested sides preserves the intended overall gain.
        return self._channel.set_volume((float(left) + float(right)) * 0.5)

    def __getattr__(self, name):
        return getattr(self._channel, name)

pygame.mixer.Channel = _ChannelAdapter

# Desktop font discovery is unavailable on Vita. Use the regular font
# unpacked into the Vita app folder rather than trying to read from a ZIP path.
if hasattr(pygame.font, "get_default_font"):
    pygame.font.get_default_font = lambda: os.path.join(APP_HOME, "fonts", "DejaVuSans.ttf")
_NativeFont = pygame.font.Font

def _sys_font(name, size, bold=False, italic=False):
    font_name = str(name or "").lower()
    bundled_mono = os.path.join(APP_HOME, "fonts", "DejaVuSansMono.ttf")
    if "mono" in font_name or "courier" in font_name:
        try:
            font = _NativeFont(bundled_mono, int(size))
        except Exception:
            font = _NativeFont(None, int(size))
    else:
        font = _NativeFont(None, int(size))
    try:
        font.set_bold(bool(bold))
        font.set_italic(bool(italic))
    except Exception:
        pass
    return font

pygame.font.SysFont = _sys_font

# Translate Vita physical controls to the keyboard input already used by the
# arcade and all fourteen cartridges. SDL touch is exposed as mouse input.
_BUTTON_KEYS = {}
for _button, _key_name in (
    ("CONTROLLER_BUTTON_A", "K_RETURN"),
    ("CONTROLLER_BUTTON_B", "K_ESCAPE"),
    ("CONTROLLER_BUTTON_X", "K_SPACE"),
    ("CONTROLLER_BUTTON_Y", "K_z"),
    ("CONTROLLER_BUTTON_LEFTSHOULDER", "K_LSHIFT"),
    ("CONTROLLER_BUTTON_RIGHTSHOULDER", "K_x"),
    ("CONTROLLER_BUTTON_BACK", "K_TAB"),
    ("CONTROLLER_BUTTON_START", "K_p"),
    ("CONTROLLER_BUTTON_DPAD_UP", "K_UP"),
    ("CONTROLLER_BUTTON_DPAD_DOWN", "K_DOWN"),
    ("CONTROLLER_BUTTON_DPAD_LEFT", "K_LEFT"),
    ("CONTROLLER_BUTTON_DPAD_RIGHT", "K_RIGHT"),
):
    _button_value = getattr(pygame, _button, None)
    _key_value = getattr(pygame, _key_name, None)
    if _button_value is not None and _key_value is not None:
        _BUTTON_KEYS[int(_button_value)] = int(_key_value)

_held_keys = set()
_axis_keys = set()
_hat_keys = set()
_original_event_get = pygame.event.get
_original_key_get_pressed = pygame.key.get_pressed

class _PressedKeys:
    def __init__(self, native): self.native = native
    def __getitem__(self, key):
        key = int(key)
        try: return bool(self.native[key]) or key in _held_keys or key in _axis_keys or key in _hat_keys
        except Exception: return key in _held_keys or key in _axis_keys or key in _hat_keys
    def __len__(self):
        try: return len(self.native)
        except Exception: return 512
    def __iter__(self):
        for i in range(len(self)):
            yield self[i]

def _key_event(event_type, key):
    return pygame.event.Event(event_type, {"key": key, "mod": 0, "unicode": "", "repeat": False})

def _event_get(*args, **kwargs):
    result = []
    for event in _original_event_get(*args, **kwargs):
        etype = event.type
        if etype in (getattr(pygame, "CONTROLLERBUTTONDOWN", -999), getattr(pygame, "CONTROLLERBUTTONUP", -998)):
            key = _BUTTON_KEYS.get(int(getattr(event, "button", -1)))
            if key is not None:
                down = etype == pygame.CONTROLLERBUTTONDOWN
                (_held_keys.add if down else _held_keys.discard)(key)
                result.append(_key_event(pygame.KEYDOWN if down else pygame.KEYUP, key))
                continue
        if etype in (getattr(pygame, "JOYBUTTONDOWN", -997), getattr(pygame, "JOYBUTTONUP", -996)):
            joystick_map = {
                0: pygame.K_RETURN, 1: pygame.K_ESCAPE, 2: pygame.K_SPACE,
                3: pygame.K_z, 4: pygame.K_LSHIFT, 5: pygame.K_x,
                6: pygame.K_TAB, 7: pygame.K_p,
            }
            key = joystick_map.get(int(getattr(event, "button", -1)))
            if key is not None:
                down = etype == pygame.JOYBUTTONDOWN
                (_held_keys.add if down else _held_keys.discard)(int(key))
                result.append(_key_event(pygame.KEYDOWN if down else pygame.KEYUP, int(key)))
                continue
        if etype == getattr(pygame, "CONTROLLERAXISMOTION", -995):
            axis = int(getattr(event, "axis", -1))
            value = int(getattr(event, "value", 0))
            left_key = right_key = None
            if axis == getattr(pygame, "CONTROLLER_AXIS_LEFTX", 0):
                left_key, right_key = pygame.K_LEFT, pygame.K_RIGHT
            elif axis == getattr(pygame, "CONTROLLER_AXIS_LEFTY", 1):
                left_key, right_key = pygame.K_UP, pygame.K_DOWN
            if left_key is not None:
                active = left_key if value < -11000 else (right_key if value > 11000 else None)
                previous = _axis_keys | _hat_keys
                _axis_keys.discard(int(left_key))
                _axis_keys.discard(int(right_key))
                if active is not None:
                    _axis_keys.add(int(active))
                current = _axis_keys | _hat_keys
                for key in previous - current:
                    result.append(_key_event(pygame.KEYUP, key))
                for key in current - previous:
                    result.append(_key_event(pygame.KEYDOWN, key))
                continue
        if etype == getattr(pygame, "JOYAXISMOTION", -994):
            axis = int(getattr(event, "axis", -1))
            value = int(getattr(event, "value", 0))
            left_key = right_key = None
            if axis == 0:
                left_key, right_key = pygame.K_LEFT, pygame.K_RIGHT
            elif axis == 1:
                left_key, right_key = pygame.K_UP, pygame.K_DOWN
            if left_key is not None:
                active = left_key if value < -11000 else (right_key if value > 11000 else None)
                previous = _axis_keys | _hat_keys
                _axis_keys.discard(int(left_key))
                _axis_keys.discard(int(right_key))
                if active is not None:
                    _axis_keys.add(int(active))
                current = _axis_keys | _hat_keys
                for key in previous - current:
                    result.append(_key_event(pygame.KEYUP, key))
                for key in current - previous:
                    result.append(_key_event(pygame.KEYDOWN, key))
                continue
        if etype == getattr(pygame, "JOYHATMOTION", -993):
            hat = getattr(event, "value", (0, 0))
            x_axis, y_axis = int(hat[0]), int(hat[1])
            previous = _axis_keys | _hat_keys
            _hat_keys.clear()
            if x_axis < 0: _hat_keys.add(int(pygame.K_LEFT))
            if x_axis > 0: _hat_keys.add(int(pygame.K_RIGHT))
            if y_axis > 0: _hat_keys.add(int(pygame.K_UP))
            if y_axis < 0: _hat_keys.add(int(pygame.K_DOWN))
            current = _axis_keys | _hat_keys
            for key in previous - current:
                result.append(_key_event(pygame.KEYUP, key))
            for key in current - previous:
                result.append(_key_event(pygame.KEYDOWN, key))
            continue
        result.append(event)
    return result

pygame.event.get = _event_get
pygame.key.get_pressed = lambda: _PressedKeys(_original_key_get_pressed())

# SDL does not emit physical controller/joystick events until a device is
# opened. ArcadeBlock uses keyboard/mouse input, so open the first Vita device
# automatically after Pygame initializes.
_vita_controller = None
_vita_joystick = None
_original_pygame_init = pygame.init

def _open_vita_input_device():
    global _vita_controller, _vita_joystick
    if _vita_controller is not None or _vita_joystick is not None:
        return
    try:
        controllers = getattr(pygame, "controller", None)
        if controllers is not None and controllers.get_count() > 0:
            for index in range(controllers.get_count()):
                candidate = controllers.Controller(index)
                if candidate.is_controller():
                    candidate.init()
                    _vita_controller = candidate
                    return
    except Exception:
        pass
    try:
        joysticks = getattr(pygame, "joystick", None)
        if joysticks is not None and joysticks.get_count() > 0:
            candidate = joysticks.Joystick(0)
            candidate.init()
            _vita_joystick = candidate
    except Exception:
        pass

def _vita_pygame_init(*args, **kwargs):
    result = _original_pygame_init(*args, **kwargs)
    _open_vita_input_device()
    return result

pygame.init = _vita_pygame_init

# The native screen is fixed at 960x544. ArcadeBlock renders into virtual
# 1280x720 surfaces and its existing viewport scaler presents them.
_original_set_mode = pygame.display.set_mode

def _vita_set_mode(size=(960, 544), flags=0, *args, **kwargs):
    try:
        return _original_set_mode((960, 544), pygame.FULLSCREEN)
    except Exception:
        return _original_set_mode((960, 544), 0)

pygame.display.set_mode = _vita_set_mode
pygame.display.set_caption = lambda *args, **kwargs: None

APP_SOURCE = os.path.join(APP_HOME, "ArcadeBlock_1.9.15.py")
sys.argv = ["ArcadeBlock"]
sys.path.insert(0, APP_HOME)
runpy.run_path(APP_SOURCE, run_name="__main__")
