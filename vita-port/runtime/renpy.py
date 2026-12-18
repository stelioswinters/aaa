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
import time
import traceback

# Vita app storage is persistent and writable. The app0: mount is read-only.
os.environ.setdefault("LOCALAPPDATA", "ux0:data")
os.environ.setdefault("XDG_DATA_HOME", "ux0:data")
os.environ.setdefault("SDL_VIDEO_MINIMIZE_ON_FOCUS_LOSS", "0")
os.environ.setdefault("SDL_TOUCH_MOUSE_EVENTS", "1")
os.environ.setdefault("SDL_MOUSE_TOUCH_EVENTS", "1")

# pygame_sdl2 creates an OpenGL window by default, even when set_mode() is
# called without OPENGL. SDL's standard Vita video driver does not support
# that default OpenGL path unless its optional PVR GL backend is configured.
# ArcadeBlock renders into software Pygame surfaces, so explicitly request a
# normal SDL/Vita window before pygame_sdl2 is imported or creates a window.
os.environ["PYGAME_SDL2_AVOID_GL"] = "1"
# Use SDL2's native Vita GXM renderer for the software-surface upload.
# This is not OpenGL: it is the accelerated SDL renderer compiled by default
# for Vita and avoids writing every game pixel directly into CDRAM.
os.environ["SDL_RENDER_DRIVER"] = "VITA gxm"
os.environ["SDL_FRAMEBUFFER_ACCELERATION"] = "1"

# Ren'Py-Vita-8 unmounts app0: before starting Python and addresses the
# installed application by its ux0:app title-ID path.

APP_HOME = "ux0:app/ABLK00001"
BOOT_LOG_PATH = "ux0:data/ArcadeBlock/boot.log"
_BOOT_LOG = None
_ERROR_SCREEN_SHOWN = False
_VITA_WINDOW_CREATION_FAILED = False
_IS_VITA = (sys.platform == "vita" or os.path.isfile(APP_HOME + "/eboot.bin"))
# Vita does not create a Unix home directory for the application.
# Provide the writable data mount for pathlib and third-party libraries that
# consult HOME, while keeping ArcadeBlock's own XDG storage location explicit.
if _IS_VITA:
    if not os.environ.get("HOME"):
        os.environ["HOME"] = "ux0:data"
    if not os.environ.get("USERPROFILE"):
        os.environ["USERPROFILE"] = "ux0:data"

def _boot_note(message):
    if _BOOT_LOG is None:
        return
    try:
        _BOOT_LOG.write(str(message) + "\n")
        _BOOT_LOG.flush()
    except Exception:
        pass

if _IS_VITA:
    try:
        os.makedirs("ux0:data/ArcadeBlock", exist_ok=True)
        _BOOT_LOG = open(BOOT_LOG_PATH, "w", encoding="utf-8", buffering=1)
        sys.stdout = _BOOT_LOG
        sys.stderr = _BOOT_LOG
    except Exception:
        _BOOT_LOG = None

_boot_note("ArcadeBlock Vita Python shim started")
_boot_note("platform=" + sys.platform)
_boot_note("app_home=" + APP_HOME)
for _clock_name in ("CPU", "GPU", "BUS", "XBAR"):
    _clock_value = os.environ.get("ARCADEBLOCK_VITA_" + _clock_name + "_MHZ")
    if _clock_value:
        _boot_note("Vita " + _clock_name + " clock=" + _clock_value + " MHz")


_boot_note("Importing pygame_sdl2")
try:
    import pygame_sdl2
    pygame_sdl2.import_as_pygame()
    import pygame
    import pygame_sdl2.sndarray as _vita_sndarray
    pygame.sndarray = _vita_sndarray
    sys.modules["pygame.sndarray"] = _vita_sndarray
    _boot_note("pygame_sdl2 and pygame imported")
except BaseException:
    _boot_note("FATAL: could not import Vita multimedia modules")
    _boot_note(traceback.format_exc())
    raise


def _show_boot_error(title, message):
    """Show a readable Vita error panel and leave the full traceback on disk."""
    global _ERROR_SCREEN_SHOWN
    _ERROR_SCREEN_SHOWN = True
    _boot_note("ERROR: " + str(title))
    _boot_note(str(message))
    if _VITA_WINDOW_CREATION_FAILED:
        _boot_note("Skipped on-screen error panel because native Vita window creation already failed.")
        return
    pg = sys.modules.get("pygame")
    if pg is None:
        return
    try:
        try:
            if not pg.display.get_init():
                pg.display.init()
        except Exception:
            pass
        screen = pg.display.get_surface()
        if screen is None:
            screen = pg.display.set_mode((960, 544), getattr(pg, "FULLSCREEN", 0))
        screen.fill((11, 16, 31))
        pg.draw.rect(screen, (27, 38, 63), (28, 28, 904, 488), 0)
        pg.draw.rect(screen, (72, 179, 220), (28, 28, 904, 5), 0)
        title_font = pg.font.Font(None, 34)
        body_font = pg.font.Font(None, 22)
        hint_font = pg.font.Font(None, 18)
        title_surface = title_font.render("ARCADEBLOCK COULD NOT START", True, (242, 247, 255))
        screen.blit(title_surface, (58, 58))
        pg.draw.rect(screen, (54, 72, 104), (58, 112, 844, 2), 0)
        text = (str(message).strip() or "An unknown startup error occurred.")
        text = text.replace("\r", " ").replace("\n", " ")
        max_width = 820
        lines = []
        current = ""
        for word in text.split():
            candidate = word if not current else current + " " + word
            if body_font.size(candidate)[0] <= max_width:
                current = candidate
            else:
                if current:
                    lines.append(current)
                current = word
        if current:
            lines.append(current)
        for index, line in enumerate(lines[:11]):
            surface = body_font.render(line, True, (210, 220, 237))
            screen.blit(surface, (58, 142 + index * 29))
        log_line = hint_font.render("Diagnostic saved to ux0:data/ArcadeBlock/boot.log", True, (111, 201, 220))
        screen.blit(log_line, (58, 472))
        hint = hint_font.render("Press Cross or Circle to close", True, (179, 190, 210))
        screen.blit(hint, (58, 495))
        pg.display.flip()
        started = time.time()
        while time.time() - started < 45:
            for event in pg.event.get():
                if event.type == getattr(pg, "QUIT", -1):
                    return
                if event.type == getattr(pg, "KEYDOWN", -2):
                    if getattr(event, "key", None) in (
                        getattr(pg, "K_RETURN", -3),
                        getattr(pg, "K_ESCAPE", -4),
                    ):
                        return
                if event.type == getattr(pg, "MOUSEBUTTONDOWN", -5):
                    return
            pg.time.wait(50)
    except Exception:
        _boot_note("Could not draw the Vita startup error panel:")
        _boot_note(traceback.format_exc())


sys._arcadeblock_error_dialog = _show_boot_error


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

_controller_button_keys = set()
_joystick_button_keys = set()
_controller_axis_keys = set()
_joystick_axis_keys = set()
_hat_keys = set()

def _active_keys():
    return (_controller_button_keys | _joystick_button_keys |
            _controller_axis_keys | _joystick_axis_keys | _hat_keys)

def _append_key_transitions(events, previous, current):
    for key in sorted(previous - current):
        events.append(_key_event(pygame.KEYUP, key))
    for key in sorted(current - previous):
        events.append(_key_event(pygame.KEYDOWN, key))

_original_event_get = pygame.event.get
_original_key_get_pressed = pygame.key.get_pressed

class _PressedKeys:
    def __init__(self, native): self.native = native
    def __getitem__(self, key):
        key = int(key)
        try: return bool(self.native[key]) or key in _active_keys()
        except Exception: return key in _active_keys()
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
                previous = _active_keys()
                (_controller_button_keys.add if down else _controller_button_keys.discard)(key)
                _append_key_transitions(result, previous, _active_keys())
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
                key = int(key)
                previous = _active_keys()
                (_joystick_button_keys.add if down else _joystick_button_keys.discard)(key)
                _append_key_transitions(result, previous, _active_keys())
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
                previous = _active_keys()
                _controller_axis_keys.discard(int(left_key))
                _controller_axis_keys.discard(int(right_key))
                if active is not None:
                    _controller_axis_keys.add(int(active))
                _append_key_transitions(result, previous, _active_keys())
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
                previous = _active_keys()
                _joystick_axis_keys.discard(int(left_key))
                _joystick_axis_keys.discard(int(right_key))
                if active is not None:
                    _joystick_axis_keys.add(int(active))
                _append_key_transitions(result, previous, _active_keys())
                continue
        if etype == getattr(pygame, "JOYHATMOTION", -993):
            hat = getattr(event, "value", (0, 0))
            x_axis, y_axis = int(hat[0]), int(hat[1])
            previous = _active_keys()
            _hat_keys.clear()
            if x_axis < 0: _hat_keys.add(int(pygame.K_LEFT))
            if x_axis > 0: _hat_keys.add(int(pygame.K_RIGHT))
            if y_axis > 0: _hat_keys.add(int(pygame.K_UP))
            if y_axis < 0: _hat_keys.add(int(pygame.K_DOWN))
            _append_key_transitions(result, previous, _active_keys())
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
    global _VITA_WINDOW_CREATION_FAILED
    # The Vita driver is inherently full-screen. Do not request OpenGL or
    # retry window creation with a second SDL window if the first fails.
    # PYGAME_SDL2_AVOID_GL above makes pygame_sdl2 omit its implicit GL flag.
    _boot_note("Creating software display window 960x544; avoid_gl=" +
               os.environ.get("PYGAME_SDL2_AVOID_GL", "unset"))
    try:
        screen = _original_set_mode((960, 544), 0)
        renderer_query = getattr(pygame.display, "get_renderer_name", None)
        renderer_name = renderer_query() if callable(renderer_query) else None
        _boot_note("SDL renderer=" + repr(renderer_name))
        if _IS_VITA and renderer_name != "VITA gxm":
            raise RuntimeError(
                "ArcadeBlock requires the accelerated VITA gxm renderer; "
                "refusing the slow direct-framebuffer fallback. Renderer=" +
                repr(renderer_name))
        return screen
    except Exception:
        _VITA_WINDOW_CREATION_FAILED = True
        _boot_note("Vita SDL window creation failed:")
        _boot_note(traceback.format_exc())
        raise

pygame.display.set_mode = _vita_set_mode
pygame.display.set_caption = lambda *args, **kwargs: None

APP_SOURCE = os.path.join(APP_HOME, "ArcadeBlock_1.9.15.py")
sys.argv = ["ArcadeBlock"]
if APP_HOME not in sys.path:
    sys.path.insert(0, APP_HOME)

_boot_note("source_path=" + APP_SOURCE)
try:
    if _IS_VITA:
        os.chdir(APP_HOME)
        _boot_note("working directory set to app home")
    else:
        _boot_note("host adapter test: app working directory unchanged")
    runpy.run_path(APP_SOURCE, run_name="__main__")
    _boot_note("ArcadeBlock entry script returned")
except SystemExit as exc:
    code = getattr(exc, "code", 0)
    _boot_note("ArcadeBlock exited with code " + repr(code))
    if code not in (None, 0, False) and not _ERROR_SCREEN_SHOWN:
        _show_boot_error("ArcadeBlock startup failed",
                         "The game stopped with exit code " + repr(code) +
                         ". See ux0:data/ArcadeBlock/boot.log.")
    raise
except BaseException as exc:
    _boot_note("FATAL: unhandled exception while running ArcadeBlock")
    _boot_note(traceback.format_exc())
    _show_boot_error("ArcadeBlock startup failed",
                     type(exc).__name__ + ": " + str(exc) +
                     "\\nFull details: ux0:data/ArcadeBlock/boot.log")
    raise
finally:
    _boot_note("Vita Python shim shutdown")
    if _BOOT_LOG is not None:
        try:
            _BOOT_LOG.flush()
            _BOOT_LOG.close()
        except Exception:
            pass
