"""Host-side regression tests for the Vita runtime boot shim.

A fake pygame_sdl2 surface executes the real Vita adapter without requiring
a Vita, SDL display, or native multimedia libraries.
"""
from __future__ import annotations

import os
import runpy
import sys
import types
import wave
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RUNTIME = ROOT / "runtime" / "renpy.py"


class FakeRect(tuple):
    def __new__(cls, x=0, y=0, w=0, h=0):
        return tuple.__new__(cls, (int(x), int(y), int(w), int(h)))

    @property
    def w(self): return self[2]
    @property
    def h(self): return self[3]
    @property
    def topleft(self): return self[0], self[1]


class FakeEvent:
    def __init__(self, event_type, attrs=None):
        self.type = event_type
        for key, value in (attrs or {}).items():
            setattr(self, key, value)


class FakeSound:
    def __init__(self, file=None, **kwargs):
        self.file = file
        self.kwargs = kwargs


class FakeChannel:
    def __init__(self, channel_id):
        self.channel_id = channel_id
        self.volume = None

    def set_volume(self, value):
        self.volume = float(value)
        return self.volume

    def get_busy(self): return False


class FakeController:
    def __init__(self): self.opened = False
    def is_controller(self): return True
    def init(self): self.opened = True


class FakeMixer:
    def __init__(self):
        self.spec = (44100, 16, 2)
        self.pre_init_args = None
        self.init_args = None

    def pre_init(self, frequency=22050, size=-16, channels=2, buffersize=4096):
        self.pre_init_args = (frequency, size, channels, buffersize)
        self.spec = (frequency, size, channels)
        return self.pre_init_args

    def init(self, frequency=22050, size=-16, channels=2, buffer=4096, **kwargs):
        self.init_args = (frequency, size, channels, buffer, kwargs)
        self.spec = (frequency, size, channels)

    def get_init(self): return self.spec

    Sound = FakeSound
    Channel = FakeChannel


def load_adapter():
    pg = types.ModuleType("pygame")
    constants = {
        "K_RETURN": 13, "K_ESCAPE": 27, "K_SPACE": 32, "K_z": 122,
        "K_LSHIFT": 304, "K_x": 120, "K_TAB": 9, "K_p": 112,
        "K_UP": 273, "K_DOWN": 274, "K_RIGHT": 275, "K_LEFT": 276,
        "FULLSCREEN": 1, "SCALED": 2, "SYSTEM_CURSOR_ARROW": 0,
        "KEYDOWN": 2, "KEYUP": 3,
        "CONTROLLERBUTTONDOWN": 100, "CONTROLLERBUTTONUP": 101,
        "JOYBUTTONDOWN": 102, "JOYBUTTONUP": 103,
        "CONTROLLERAXISMOTION": 104, "JOYAXISMOTION": 105,
        "JOYHATMOTION": 106,
        "CONTROLLER_AXIS_LEFTX": 0, "CONTROLLER_AXIS_LEFTY": 1,
        "CONTROLLER_BUTTON_A": 0, "CONTROLLER_BUTTON_B": 1,
        "CONTROLLER_BUTTON_X": 2, "CONTROLLER_BUTTON_Y": 3,
        "CONTROLLER_BUTTON_LEFTSHOULDER": 4,
        "CONTROLLER_BUTTON_RIGHTSHOULDER": 5,
        "CONTROLLER_BUTTON_BACK": 6, "CONTROLLER_BUTTON_START": 7,
        "CONTROLLER_BUTTON_DPAD_UP": 11, "CONTROLLER_BUTTON_DPAD_DOWN": 12,
        "CONTROLLER_BUTTON_DPAD_LEFT": 13, "CONTROLLER_BUTTON_DPAD_RIGHT": 14,
    }
    for key, value in constants.items(): setattr(pg, key, value)
    pg.Rect = FakeRect
    pg.draw = types.SimpleNamespace(
        rect=lambda *a, **k: FakeRect(0, 0, 1, 1),
        circle=lambda *a, **k: FakeRect(0, 0, 1, 1),
        ellipse=lambda *a, **k: FakeRect(0, 0, 1, 1),
        lines=lambda *a, **k: FakeRect(0, 0, 1, 1),
        line=lambda *a, **k: FakeRect(0, 0, 1, 1),
    )

    queue = []
    pg.event = types.SimpleNamespace(
        get=lambda *a, **k: list(queue),
        Event=lambda t, a=None: FakeEvent(t, a),
    )
    pg.event_queue = queue
    native_pressed = [False] * 512
    pg.key = types.SimpleNamespace(get_pressed=lambda: native_pressed)
    pg.mouse = types.SimpleNamespace(set_cursor=lambda *a, **k: None)
    pg.mixer = FakeMixer()

    font_obj = types.SimpleNamespace(
        set_bold=lambda value: None,
        set_italic=lambda value: None,
    )
    pg.font = types.SimpleNamespace(
        get_default_font=lambda: "freesansbold.ttf",
        Font=lambda *a, **k: font_obj,
    )
    display_calls = []
    pg.display = types.SimpleNamespace(
        set_mode=lambda *a, **k: display_calls.append((a, k)) or object(),
        set_caption=lambda *a, **k: None,
    )
    pg.display_calls = display_calls

    controller = FakeController()
    pg.controller = types.SimpleNamespace(
        get_count=lambda: 1,
        Controller=lambda index: controller,
    )
    pg.joystick = types.SimpleNamespace(get_count=lambda: 0)
    pg.init = lambda *a, **k: 0

    pygame_sdl2 = types.ModuleType("pygame_sdl2")
    pygame_sdl2.import_as_pygame = lambda: sys.modules.__setitem__("pygame", pg)
    sndarray = types.ModuleType("pygame_sdl2.sndarray")
    pygame_sdl2.sndarray = sndarray
    sys.modules["pygame_sdl2"] = pygame_sdl2
    sys.modules["pygame_sdl2.sndarray"] = sndarray
    sys.modules.pop("pygame", None)

    captured = {}
    original_run_path = runpy.run_path
    old_avoid_gl = os.environ.get("PYGAME_SDL2_AVOID_GL")
    old_render_driver = os.environ.get("SDL_RENDER_DRIVER")
    old_framebuffer_accel = os.environ.get("SDL_FRAMEBUFFER_ACCELERATION")
    runpy.run_path = lambda path, **kwargs: captured.update(path=path, kwargs=kwargs)
    try:
        namespace = {"__name__": "__main__"}
        exec(compile(RUNTIME.read_text(encoding="utf-8"), str(RUNTIME), "exec"), namespace)
        avoid_gl = os.environ.get("PYGAME_SDL2_AVOID_GL")
        render_driver = os.environ.get("SDL_RENDER_DRIVER")
        framebuffer_accel = os.environ.get("SDL_FRAMEBUFFER_ACCELERATION")
    finally:
        runpy.run_path = original_run_path
        for key, old_value in (
            ("PYGAME_SDL2_AVOID_GL", old_avoid_gl),
            ("SDL_RENDER_DRIVER", old_render_driver),
            ("SDL_FRAMEBUFFER_ACCELERATION", old_framebuffer_accel),
        ):
            if old_value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = old_value
    return namespace, pg, controller, captured, avoid_gl, render_driver, framebuffer_accel


def assert_event_list(events, expected):
    actual = [(event.type, getattr(event, "key", None)) for event in events]
    assert actual == expected, (actual, expected)


def main():
    ns, pg, controller, captured, avoid_gl, render_driver, framebuffer_accel = load_adapter()
    assert avoid_gl == "1", avoid_gl
    assert render_driver == "VITA gxm", render_driver
    assert framebuffer_accel == "1", framebuffer_accel
    assert captured["path"] == "ux0:app/ABLK00001/ArcadeBlock_1.9.15.py"
    assert captured["kwargs"] == {"run_name": "__main__"}
    assert callable(ns["_show_boot_error"])
    assert ns["BOOT_LOG_PATH"] == "ux0:data/ArcadeBlock/boot.log"
    assert ns["APP_HOME"] == "ux0:app/ABLK00001"

    pg.init()
    assert controller.opened

    # A controller face button maps to the keyboard contract and releases cleanly.
    pg.event_queue[:] = [FakeEvent(pg.CONTROLLERBUTTONDOWN, {"button": pg.CONTROLLER_BUTTON_A})]
    assert_event_list(ns["_event_get"](), [(pg.KEYDOWN, pg.K_RETURN)])
    assert pg.key.get_pressed()[pg.K_RETURN]
    pg.event_queue[:] = [FakeEvent(pg.CONTROLLERBUTTONUP, {"button": pg.CONTROLLER_BUTTON_A})]
    assert_event_list(ns["_event_get"](), [(pg.KEYUP, pg.K_RETURN)])
    assert not pg.key.get_pressed()[pg.K_RETURN]

    # Separate controller-button and joystick-button event streams may
    # describe the same physical button. Release only after both are up.
    pg.event_queue[:] = [FakeEvent(pg.CONTROLLERBUTTONDOWN, {"button": pg.CONTROLLER_BUTTON_A})]
    assert_event_list(ns["_event_get"](), [(pg.KEYDOWN, pg.K_RETURN)])
    pg.event_queue[:] = [FakeEvent(pg.JOYBUTTONDOWN, {"button": 0})]
    assert_event_list(ns["_event_get"](), [])
    pg.event_queue[:] = [FakeEvent(pg.CONTROLLERBUTTONUP, {"button": pg.CONTROLLER_BUTTON_A})]
    assert_event_list(ns["_event_get"](), [])
    pg.event_queue[:] = [FakeEvent(pg.JOYBUTTONUP, {"button": 0})]
    assert_event_list(ns["_event_get"](), [(pg.KEYUP, pg.K_RETURN)])

    # A controller D-pad button and a joystick hat can overlap as well.
    pg.event_queue[:] = [FakeEvent(pg.CONTROLLERBUTTONDOWN, {"button": pg.CONTROLLER_BUTTON_DPAD_UP})]
    assert_event_list(ns["_event_get"](), [(pg.KEYDOWN, pg.K_UP)])
    pg.event_queue[:] = [FakeEvent(pg.JOYHATMOTION, {"value": (0, 1)})]
    assert_event_list(ns["_event_get"](), [])
    pg.event_queue[:] = [FakeEvent(pg.CONTROLLERBUTTONUP, {"button": pg.CONTROLLER_BUTTON_DPAD_UP})]
    assert_event_list(ns["_event_get"](), [])
    pg.event_queue[:] = [FakeEvent(pg.JOYHATMOTION, {"value": (0, 0)})]
    assert_event_list(ns["_event_get"](), [(pg.KEYUP, pg.K_UP)])

    # Analog-stick and hat directions are separate sources. Releasing one
    # cannot cancel a direction that remains held by the other.
    pg.event_queue[:] = [FakeEvent(pg.CONTROLLERAXISMOTION, {"axis": 1, "value": -20000})]
    assert_event_list(ns["_event_get"](), [(pg.KEYDOWN, pg.K_UP)])
    pg.event_queue[:] = [FakeEvent(pg.JOYHATMOTION, {"value": (0, 1)})]
    assert_event_list(ns["_event_get"](), [])
    pg.event_queue[:] = [FakeEvent(pg.CONTROLLERAXISMOTION, {"axis": 1, "value": 0})]
    assert_event_list(ns["_event_get"](), [])
    assert pg.key.get_pressed()[pg.K_UP]
    pg.event_queue[:] = [FakeEvent(pg.JOYHATMOTION, {"value": (0, 0)})]
    assert_event_list(ns["_event_get"](), [(pg.KEYUP, pg.K_UP)])
    assert not pg.key.get_pressed()[pg.K_UP]

    # Hat activity cannot erase a different live analog direction.
    pg.event_queue[:] = [FakeEvent(pg.CONTROLLERAXISMOTION, {"axis": 0, "value": 22000})]
    assert_event_list(ns["_event_get"](), [(pg.KEYDOWN, pg.K_RIGHT)])
    pg.event_queue[:] = [FakeEvent(pg.JOYHATMOTION, {"value": (0, 1)})]
    assert_event_list(ns["_event_get"](), [(pg.KEYDOWN, pg.K_UP)])
    pg.event_queue[:] = [FakeEvent(pg.JOYHATMOTION, {"value": (0, 0)})]
    assert_event_list(ns["_event_get"](), [(pg.KEYUP, pg.K_UP)])
    assert pg.key.get_pressed()[pg.K_RIGHT]
    pg.event_queue[:] = [FakeEvent(pg.CONTROLLERAXISMOTION, {"axis": 0, "value": 0})]
    assert_event_list(ns["_event_get"](), [(pg.KEYUP, pg.K_RIGHT)])

    # Vita display is fixed to 960x544 regardless of desktop requests.
    pg.display.set_mode((1280, 720), 0)
    args, _kwargs = pg.display_calls[-1]
    assert args == ((960, 544), 0), args
    assert len(pg.display_calls) == 1, pg.display_calls

    # Do not retry failed Vita window creation: the native backend supports
    # one window, and a failed first creation may leave native state behind.
    attempted = []
    def fail_window(*args, **kwargs):
        attempted.append((args, kwargs))
        raise RuntimeError("expected synthetic window failure")
    ns["_original_set_mode"] = fail_window
    try:
        ns["_vita_set_mode"]((640, 480), 0)
    except RuntimeError as exc:
        assert str(exc) == "expected synthetic window failure"
    else:
        raise AssertionError("Vita display error was swallowed")
    assert len(attempted) == 1, attempted
    assert attempted[0][0] == ((960, 544), 0), attempted
    assert ns["_VITA_WINDOW_CREATION_FAILED"] is True

    # Once native window creation has failed, do not attempt a second window
    # just to draw the error panel. Keep the original failure in boot.log.
    calls_before_error_panel = len(pg.display_calls)
    ns["_show_boot_error"]("Startup failed", "synthetic window failure")
    assert len(pg.display_calls) == calls_before_error_panel

    # On a real Vita, fail fast rather than silently accepting a CPU-bound
    # software framebuffer if the accelerated GXM renderer is unavailable.
    ns["_VITA_WINDOW_CREATION_FAILED"] = False
    ns["_IS_VITA"] = True
    ns["_original_set_mode"] = lambda *a, **k: object()
    pg.display.get_renderer_name = lambda: "software"
    try:
        ns["_vita_set_mode"]((960, 544), 0)
    except RuntimeError as exc:
        assert "requires the accelerated VITA gxm renderer" in str(exc)
    else:
        raise AssertionError("Slow software framebuffer was accepted on Vita")
    assert ns["_VITA_WINDOW_CREATION_FAILED"] is True

    # The native GXM renderer is the only accepted Vita presentation backend.
    ns["_VITA_WINDOW_CREATION_FAILED"] = False
    pg.display.get_renderer_name = lambda: "VITA gxm"
    assert ns["_vita_set_mode"]((960, 544), 0) is not None
    assert ns["_VITA_WINDOW_CREATION_FAILED"] is False
    ns["_IS_VITA"] = False

    # Signed Pygame 16-bit audio sizes are translated for SDL's native API.
    pg.mixer.pre_init(44100, -16, 2, 512)
    assert pg.mixer.pre_init_args == (44100, 0x8010, 2, 512)
    pg.mixer.init(48000, -16, 2, 1024)
    assert pg.mixer.init_args[:4] == (48000, 0x8010, 2, 1024)

    # Raw PCM is wrapped as the WAV stream consumed by pygame_sdl2.
    sound = pg.mixer.Sound(buffer=bytes(32))
    with wave.open(sound.file, "rb") as wav:
        assert wav.getnchannels() == 2
        assert wav.getsampwidth() == 2
        assert wav.getframerate() == 48000
        assert wav.getnframes() == 8

    channel = pg.mixer.Channel(3)
    assert channel.set_volume(1.0, 0.5) == 0.75

    # PopABlock only relies on these Vector2 methods.
    vector = pg.Vector2(3, 4)
    assert vector.length_squared() == 25
    assert vector.length() == 5
    vector.scale_to_length(10)
    assert vector.x == 6 and vector.y == 8
    vector.normalize_ip()
    assert abs(vector.length() - 1.0) < 1e-9

    print("Vita runtime adapter regressions passed.")


if __name__ == "__main__":
    main()
