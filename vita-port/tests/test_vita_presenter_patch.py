"""Regression checks for the generated native Vita GXM presenter patch."""
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BUILD_SCRIPT = ROOT / "build" / "build_vita.sh"


def generated_presenter() -> str:
    build = BUILD_SCRIPT.read_text(encoding="utf-8")
    marker = "method_replacement = '''"
    start = build.index(marker) + len(marker)
    end = build.index("\n'''", start)
    return build[start:end]


def assert_paired_lock(method: str, acquire: str, release: str, indent: str) -> None:
    acquire_count = method.count(acquire)
    release_count = method.count(release)
    assert acquire_count == 1, (acquire, acquire_count)
    assert release_count == 1, (release, release_count)

    acquire_at = method.index(acquire)
    try_at = method.index(indent + "try:", acquire_at)
    release_at = method.index(release, try_at)
    finally_at = method.rfind(indent + "finally:", try_at, release_at)
    assert acquire_at < try_at < finally_at < release_at, (
        acquire, try_at, finally_at, release_at
    )


def main() -> None:
    method = generated_presenter()

    # Each Pygame framebuffer lock must be released before the next game
    # frame begins. A double lock with a single unlock crashes on the
    # following frame's first background blit.
    assert_paired_lock(
        method,
        "SDL_LockSurface(source.surface)",
        "SDL_UnlockSurface(source.surface)",
        "        ",
    )

    # Texture locks also need guaranteed cleanup if cache/DMA work raises.
    assert_paired_lock(
        method,
        "SDL_LockTexture(",
        "SDL_UnlockTexture(self.present_texture)",
        "                    ",
    )

    print("Vita presenter lock-balance regression passed.")


if __name__ == "__main__":
    main()
