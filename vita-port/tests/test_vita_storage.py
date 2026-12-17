"""Regression tests for Vita storage and pygame_sdl2 startup compatibility."""
from __future__ import annotations

import ast
import os
import shutil
import tempfile
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

SOURCE = Path(__file__).resolve().parents[1] / "source" / "ArcadeBlock_1.9.15.py"


def extract_function(name: str):
    parsed = ast.parse(SOURCE.read_text(encoding="utf-8"), filename=str(SOURCE))
    return next(
        node for node in parsed.body
        if isinstance(node, ast.FunctionDef) and node.name == name
    )


def test_vita_storage() -> None:
    function = extract_function("user_data_dir")
    isolated = ast.Module(body=[function], type_ignores=[])
    namespace = {
        "Path": Path,
        "os": os,
        "sys": SimpleNamespace(platform="vita"),
        "shutil": shutil,
        "APP_NAME": "ArcadeBlock",
        "LEGACY_SAVE_FILES": (),
        "__file__": str(SOURCE),
    }
    exec(compile(isolated, str(SOURCE), "exec"), namespace)

    with tempfile.TemporaryDirectory(prefix="arcadeblock-vita-data-") as root:
        # Simulate the Vita launcher: XDG data is available, HOME is not.
        with patch.dict(os.environ, {"XDG_DATA_HOME": root}, clear=True):
            with patch.object(
                Path, "home",
                side_effect=AssertionError("Vita storage must not call Path.home()"),
            ):
                result = namespace["user_data_dir"]()

        expected = Path(root) / "ArcadeBlock"
        assert result == expected, (result, expected)
        assert expected.is_dir(), "Vita data directory was not created"


def test_vita_pygame_sdl2_initialization() -> None:
    function = extract_function("initialize_pygame")
    isolated = ast.Module(body=[function], type_ignores=[])
    namespace = {"_ensure_audio_mixer": lambda _pygame: True}
    exec(compile(isolated, str(SOURCE), "exec"), namespace)

    calls = []

    class Subsystem:
        def __init__(self, name):
            self.name = name
            self.initialized = False

        def get_init(self):
            return self.initialized

        def init(self):
            calls.append(self.name + ".init")
            self.initialized = True

    display = Subsystem("display")
    font = Subsystem("font")
    mixer = SimpleNamespace(
        pre_init=lambda *args: calls.append("mixer.pre_init")
    )

    # pygame_sdl2 has no pygame.get_init() at the module root. The test
    # intentionally omits that attribute to catch accidental use of it.
    pygame = SimpleNamespace(
        init=lambda: calls.append("pygame.init"),
        display=display,
        font=font,
        mixer=mixer,
    )

    assert namespace["initialize_pygame"](pygame) is True
    assert "pygame.init" in calls, calls
    assert "display.init" in calls, calls
    assert "font.init" in calls, calls
    assert display.get_init(), "Display subsystem remained uninitialized"
    assert font.get_init(), "Font subsystem remained uninitialized"


def main() -> None:
    test_vita_storage()
    test_vita_pygame_sdl2_initialization()
    print("Vita storage regression passed without HOME or Path.home().")
    print("Vita pygame_sdl2 startup regression passed without pygame.get_init().")


if __name__ == "__main__":
    main()
