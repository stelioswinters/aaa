"""Regression checks for Vita menu and LiveArea rendering improvements."""
from __future__ import annotations

import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "source" / "ArcadeBlock_1.9.15.py"
ASSET_SCRIPT = ROOT / "assets" / "make_livearea.py"


def test_launcher_avoids_idle_menu_redraws() -> None:
    source = SOURCE.read_text(encoding="utf-8")
    required = (
        'static_pages = ("title", "selector", "settings", "help")',
        "tick_rate = 30 if is_static_page else FPS",
        "and self.page in static_pages and not events",
        "and self.status_timer <= 0",
        "has_presented = False",
        "has_presented = True",
        "avoid all render,",
        "real_dt = max(0.0, self.clock.tick(tick_rate) / 1000.0)",
        "dt = min(0.05, real_dt)",
        "self.real_frame_dt = real_dt",
        "status_expired = False",
        "self.status_timer = max(0.0, self.status_timer - real_dt)",
        "and not status_expired",
        'self._text(self.status_message, self.fonts["tiny"]',
    )
    missing = [marker for marker in required if marker not in source]
    assert not missing, f"Vita static-menu optimization missing: {missing}"
    assert "self.status_timer = max(0.0, self.status_timer - dt)" not in source


def test_tall_consistent_wordmark() -> None:
    source = SOURCE.read_text(encoding="utf-8")
    assert 'display = "DejaVu Sans"' in source
    assert '"huge": pg.font.SysFont(display, 96, bold=True)' in source
    assert 'self._cached_text("ARCADE", font, PALETTE["cyan"])' in source
    assert 'self._cached_text("BLOCK", font, PALETTE["white"])' in source
    assert "math.sin(self.animation_time * 2.7" not in source


def test_shared_bubble_and_livearea_logo_assets() -> None:
    spec = importlib.util.spec_from_file_location("make_livearea", ASSET_SCRIPT)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)

    coordinates = {(x, y) for x, y, _ in module.LOGO_PATTERN}
    assert len(module.LOGO_PATTERN) == 16
    assert coordinates == {(x, y) for x in range(4) for y in range(4)}
    assert "DejaVuSansCondensed-Bold.ttf" in module.FONT_BOLD

    module.main()
    from PIL import Image

    expected_sizes = {
        "icon0.png": (128, 128),
        "pic0.png": (960, 544),
        "bg0.png": (840, 500),
        "startup.png": (280, 158),
    }
    for filename, size in expected_sizes.items():
        with Image.open(ASSET_SCRIPT.parent / filename) as image:
            assert image.size == size, (filename, image.size, size)


def main() -> None:
    test_launcher_avoids_idle_menu_redraws()
    test_tall_consistent_wordmark()
    test_shared_bubble_and_livearea_logo_assets()
    print("Vita rendering and branding regression checks passed.")


if __name__ == "__main__":
    main()
