"""Regression checks for the Vita GXM triple-texture presenter."""
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BUILD_SCRIPT = ROOT / "build" / "build_vita.sh"


def generated_presenter() -> tuple[str, str]:
    build = BUILD_SCRIPT.read_text(encoding="utf-8")
    marker = "method_replacement = '''"
    start = build.index(marker) + len(marker)
    end = build.index("\n'''", start)
    method = build[start:end]

    cached_marker = "    def present_cached_surface"
    cached_start = method.index(cached_marker)
    cached_end = method.index("    def get_surface(self):", cached_start)
    return method[:cached_start], method[cached_start:cached_end]



def assert_embedded_build_patch_parses(build: str) -> None:
    # The build script executes this embedded Python program to patch Cython
    # and Ren'Py sources. A quote typo here can make the shell-fed Python fail
    # before Cython starts, even though the presenter source checks pass.
    marker = "# Apply small VitaSDK API compatibility fixes to the Ren'Py Vita movie helper."
    marker_at = build.index(marker)
    heredoc_marker = "python3 - <<'PY'\\n"
    start_at = build.index(heredoc_marker, marker_at) + len(heredoc_marker)
    end_at = build.index("\\nPY\\n", start_at)
    embedded = build[start_at:end_at]
    compile(embedded, str(BUILD_SCRIPT) + ":embedded-patch", "exec")

def main() -> None:
    build = BUILD_SCRIPT.read_text(encoding="utf-8")
    live, cached = generated_presenter()
    assert_embedded_build_patch_parses(build)

    # Each frame gets a separate texture slot. The GXM context that sampled a
    # slot is captured at EndScene and waited only before that slot is reused.
    required_build = (
        "cdef SDL_Texture *present_textures[3]",
        "cdef void *present_scene_contexts[3]",
        "cdef int present_active_index",
        "cdef int present_next_index",
        "__wrap_sceGxmEndScene",
        "__real_sceGxmEndScene",
        "vita_gxm_capture_begin()",
        "vita_gxm_capture_end()",
        "vita_gxm_finish_scene(void *context)",
        "-Wl,--wrap=sceGxmEndScene",
    )
    missing = [marker for marker in required_build if marker not in build]
    assert not missing, f"GXM triple-buffer patch incomplete: {missing}"

    assert "target_index = self.present_next_index" in live
    assert "vita_gxm_finish_scene(scene_context)" in live
    assert "for i in range(3):\n                self.present_scene_contexts[i] = NULL" in live
    assert "self.present_texture = self.present_textures[target_index]" in live
    assert "self.present_scene_contexts[target_index] = scene_context" in live
    assert "self.present_next_index = (target_index + 1) % 3" in live
    assert live.index("vita_gxm_finish_scene(scene_context)") < live.index("SDL_LockTexture(")
    assert live.index("vita_gxm_capture_begin()") < live.index("SDL_RenderPresent(self.present_renderer)")
    assert live.index("SDL_RenderPresent(self.present_renderer)") < live.index(
        "self.present_scene_contexts[target_index] = scene_context"
    )

    assert "self.present_texture = self.present_textures[self.present_active_index]" in cached
    assert "self.present_scene_contexts[self.present_active_index] = scene_context" in cached
    assert "vita_gxm_capture_begin()" in cached
    assert "SDL_LockTexture(" not in cached
    assert live.count("SDL_LockSurface(source.surface)") == 1
    assert live.count("SDL_UnlockSurface(source.surface)") == 1
    assert live.count("SDL_LockTexture(") == 1
    assert live.count("SDL_UnlockTexture(self.present_texture)") == 1

    print("Vita GXM triple-buffer regression passed.")


if __name__ == "__main__":
    main()
