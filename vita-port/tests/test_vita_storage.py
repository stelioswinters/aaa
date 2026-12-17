"""Regression test for Vita's missing per-user home directory.

Executes the actual user_data_dir function from the game source with a Vita
platform marker, no HOME environment variable, and Path.home disabled.
"""
from __future__ import annotations

import ast
import os
import shutil
import tempfile
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

SOURCE = Path(__file__).resolve().parents[1] / "source" / "ArcadeBlock_1.9.15.py"


def main() -> None:
    parsed = ast.parse(SOURCE.read_text(encoding="utf-8"), filename=str(SOURCE))
    function = next(
        node for node in parsed.body
        if isinstance(node, ast.FunctionDef) and node.name == "user_data_dir"
    )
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

    print("Vita storage regression passed without HOME or Path.home().")


if __name__ == "__main__":
    main()
