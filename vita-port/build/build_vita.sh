#!/usr/bin/env bash
set -euo pipefail

ROOT="$GITHUB_WORKSPACE"
CPY="$RUNNER_TEMP/cpython-vita"
REN="$RUNNER_TEMP/RenPy-Vita-8"

echo "== Build patched CPython 3.11 for Vita =="
git clone --depth 1 --branch patch-1 https://github.com/Grimiku/cpython-vita.git "$CPY"
cd "$CPY"
test "$(git rev-parse HEAD)" = "5dd178c51a7c844ba50279aa43eb82a3abf50b1f"
python3 - <<'PY'
from pathlib import Path
p = Path("build_vita.sh")
s = p.read_text()
old = './configure --build=x86_64-pc-linux-gnu --host=arm-vita-eabi --with-build-python=python3.11 --prefix="$PREFIX" --disable-test-modules --with-ensurepip=no --disable-ipv6 CONFIG_SITE="config.site" CFLAGS="-Wl,-q,-z,nocopyreloc" CPPFLAGS="-Wl,-q,-z,nocopyreloc"'
new = 'CONFIG_SITE=config.site CFLAGS="-Wl,-q,-z,nocopyreloc" CPPFLAGS="-Wl,-q,-z,nocopyreloc" ./configure --build=x86_64-pc-linux-gnu --host=arm-vita-eabi --with-build-python=python3.11 --prefix="$PREFIX" --disable-test-modules --with-ensurepip=no --disable-ipv6'
if old not in s:
    raise SystemExit("Vita CPython configure line not found")
s = s.replace(old, new).replace("make -j$(nproc)", "make -j2")
# Configure occasionally marks these POSIX APIs present while cross-compiling,
# but Vita newlib has no declarations or implementations for them. Remove the
# generated capability macros before compilation; ArcadeBlock never uses them.
needle = "make -j2"
if needle not in s:
    raise SystemExit("Vita CPython build command not found")
patch_command = """python3 - <<'PATCH'
from pathlib import Path
config = Path("pyconfig.h")
lines = config.read_text().splitlines()
unsupported = (
    "#define HAVE_GETPRIORITY ",
    "#define HAVE_SETPRIORITY ",
    "#define HAVE_BROKEN_NICE ",
    "#define HAVE_NICE ",
)
config.write_text("\\n".join(line for line in lines if not line.startswith(unsupported)) + "\\n")
PATCH
make -j2"""
s = s.replace(needle, patch_command, 1)
p.write_text(s)

# Vita's newlib does not expose the POSIX process-priority calls. They are
# optional CPython conveniences and ArcadeBlock never uses them.
site = Path("config.site")
site_text = site.read_text() if site.exists() else ""
for probe in ("ac_cv_func_getpriority=no", "ac_cv_func_setpriority=no"):
    if probe not in site_text:
        site_text += probe + "\n"
site.write_text(site_text)

# Vita's POSIX semaphore ABI is not compatible with CPython's optional
# multiprocessing.SemLock implementation. ArcadeBlock uses no multiprocessing,
# so leave the pure-Python package dormant and omit its unsupported C extension.
setup = Path("Modules/Setup")
setup_lines = setup.read_text().splitlines()
patched = []
for line in setup_lines:
    if line.lstrip().startswith("_multiprocessing "):
        patched.append("# Vita build: multiprocessing semaphore extension is unsupported")
        patched.append("#" + line)
    else:
        patched.append(line)
setup.write_text("\n".join(patched) + "\n")

# configure also generates Modules/Setup.stdlib from this template, which has
# a separate multiprocessing switch. Disable that route as well.
stdlib_template = Path("Modules/Setup.stdlib.in")
template_lines = stdlib_template.read_text().splitlines()
template_lines = [
    "# Vita build: multiprocessing semaphore module is unsupported"
    if line.lstrip().startswith("@MODULE__MULTIPROCESSING_TRUE@_multiprocessing ")
    else line
    for line in template_lines
]
stdlib_template.write_text("\n".join(template_lines) + "\n")
PY
bash build_vita.sh
bash compile_modules_vita.sh

echo "== Rebuild SDL2 with Vita software-framebuffer support =="
# VitaSDK's packaged SDL2 disables its framebuffer callbacks because of
# high-framerate behavior. pygame_sdl2 uses SDL_GetWindowSurface in software
# mode, so without the callbacks it cannot create its display surface. Keep
# the normal GXM renderer enabled and restore the SDL Vita fallback framebuffer.
SDL_VERSION="2.32.8"
SDL_ARCHIVE="$RUNNER_TEMP/SDL2-$SDL_VERSION.tar.gz"
SDL_SRC="$RUNNER_TEMP/SDL2-$SDL_VERSION"
curl --fail --location --retry 5 --retry-delay 3 \
  "https://github.com/libsdl-org/SDL/releases/download/release-$SDL_VERSION/SDL2-$SDL_VERSION.tar.gz" \
  --output "$SDL_ARCHIVE"
echo "0ca83e9c9b31e18288c7ec811108e58bac1f1bb5ec6577ad386830eac51c787e  $SDL_ARCHIVE" | sha256sum --check
tar -xzf "$SDL_ARCHIVE" -C "$RUNNER_TEMP"

python3 - "$SDL_SRC" <<'PY'
from pathlib import Path
import sys

root = Path(sys.argv[1])
video = root / "src/video/vita/SDL_vitavideo.c"
source = video.read_text()
disabled = """    /*
        // Disabled, causes issues on high-framerate updates. SDL still emulates this.
        device->CreateWindowFramebuffer = VITA_CreateWindowFramebuffer;
        device->UpdateWindowFramebuffer = VITA_UpdateWindowFramebuffer;
        device->DestroyWindowFramebuffer = VITA_DestroyWindowFramebuffer;
    */
"""
if disabled not in source:
    raise SystemExit("Pinned SDL Vita framebuffer block changed; refusing a slow direct CDRAM path")

# SDL's generic SDL_GetWindowSurface path can expose a hardware-backed
# SDL_CreateWindowTexture. Force the native Vita GXM renderer for ArcadeBlock,
# and keep the upstream direct CDRAM framebuffer callbacks disabled.
core = root / "src/video/SDL_video.c"
source = core.read_text()
old = """            if (SDL_CreateWindowTexture(_this, window, &format, &pixels, &pitch) < 0) {
                /* !!! FIXME: if this failed halfway (made renderer, failed to make texture, etc),
"""
new = """            if (SDL_CreateWindowTexture(_this, window, &format, &pixels, &pitch) < 0) {
#if defined(SDL_VIDEO_DRIVER_VITA)
                SDL_LogError(SDL_LOG_CATEGORY_VIDEO,
                             "Vita GXM window-texture creation failed: %s", SDL_GetError());
#endif
                /* !!! FIXME: if this failed halfway (made renderer, failed to make texture, etc),
"""
if old not in source:
    raise SystemExit("Pinned SDL window-texture failure block changed")
core.write_text(source.replace(old, new, 1))

# Backport SDL's July 2026 Vita GXM cache invalidation fix to SDL 2.32.8.
# SDL2 stores renderer-private data in renderer->driverdata and returns int,
# where zero means success. Keep this patch matched to the pinned SDL2 ABI.
import re
renderer = root / "src/render/vitagxm/SDL_render_vita_gxm.c"
rs = renderer.read_text()

def patch_gxm_texture_function(source, name, return_type):
    token = "static " + return_type + " " + name + "("
    search_from = 0
    while True:
        function_start = source.find(token, search_from)
        if function_start < 0:
            raise SystemExit("Could not locate SDL 2 GXM function: " + name)
        opening_brace = source.find("{", function_start)
        semicolon = source.find(";", function_start)
        if semicolon >= 0 and semicolon < opening_brace:
            search_from = semicolon + 1
            continue
        break

    body_start = opening_brace + 1
    body_end = source.find("\n}", body_start)
    if body_end < 0:
        raise SystemExit("Could not find end of SDL 2 GXM function: " + name)
    body = source[body_start:body_end]
    declaration = "    VITA_GXM_RenderData *data = (VITA_GXM_RenderData *)renderer->driverdata;\n"
    if "VITA_GXM_RenderData *data" not in body:
        body = "\n" + declaration + body
    if "data->drawstate.texture = NULL;" not in body:
        if return_type == "int":
            position = body.rfind("    return 0;")
            if position < 0:
                raise SystemExit("Could not find SDL2 success return in " + name)
            body = body[:position] + "    data->drawstate.texture = NULL;\n" + body[position:]
        else:
            body += "\n    data->drawstate.texture = NULL;\n"
    return source[:body_start] + body + source[body_end:]

for function_name in (
    "VITA_GXM_UpdateTexture",
    "VITA_GXM_UpdateTextureYUV",
    "VITA_GXM_UpdateTextureNV",
    "VITA_GXM_UnlockTexture",
):
    return_type = "void" if function_name == "VITA_GXM_UnlockTexture" else "int"
    rs = patch_gxm_texture_function(rs, function_name, return_type)

# A streaming texture can still be sampled by the previous GXM scene when
# the next frame begins. Wait before exposing its backing memory to the DMA
# writer, not only when the texture is a render target.
lock_anchor = """    VITA_GXM_RenderData *data = (VITA_GXM_RenderData *)renderer->driverdata;
    VITA_GXM_TextureData *vita_texture = (VITA_GXM_TextureData *)texture->driverdata;

    *pixels =
"""
lock_replacement = """    VITA_GXM_RenderData *data = (VITA_GXM_RenderData *)renderer->driverdata;
    VITA_GXM_TextureData *vita_texture = (VITA_GXM_TextureData *)texture->driverdata;

    if (vita_texture->tex->gxm_rendertarget) {
        sceGxmFinish(data->gxm_context);
    }

    *pixels =
"""
if lock_anchor not in rs:
    raise SystemExit("Could not locate SDL2 GXM texture-lock synchronization point")
rs = rs.replace(lock_anchor, lock_replacement, 1)

destroy_anchor = """    texture->driverdata = NULL;
}

static void VITA_GXM_DestroyRenderer"""
destroy_replacement = """    texture->driverdata = NULL;
    if (data->drawstate.texture == texture) {
        data->drawstate.texture = NULL;
    }
    if (data->drawstate.target == texture) {
        data->drawstate.target = NULL;
    }
}

static void VITA_GXM_DestroyRenderer"""
if destroy_anchor in rs:
    rs = rs.replace(destroy_anchor, destroy_replacement, 1)
elif "if (data->drawstate.texture == texture)" not in rs:
    raise SystemExit("Could not locate SDL2 GXM texture-destroy invalidation point")
renderer.write_text(rs)
PY

SDL_BUILD="$SDL_SRC/build"
cmake -S "$SDL_SRC" -B "$SDL_BUILD" \
  -DCMAKE_TOOLCHAIN_FILE="$VITASDK/share/vita.toolchain.cmake" \
  -DCMAKE_INSTALL_PREFIX="$VITASDK/arm-vita-eabi" \
  -DCMAKE_BUILD_TYPE=Release -DSDL_TEST=OFF \
  -DCMAKE_C_FLAGS="-std=gnu11 -Wno-error=implicit-function-declaration -Wno-error=int-conversion -Wno-error=incompatible-pointer-types" \
  -DCMAKE_CXX_FLAGS="-std=gnu++11 -Wno-error=implicit-function-declaration -Wno-error=int-conversion -Wno-error=incompatible-pointer-types"
cmake --build "$SDL_BUILD" --parallel 2
cmake --install "$SDL_BUILD"
test -s "$VITASDK/arm-vita-eabi/lib/libSDL2.a"

echo "== Prepare RenPy Vita / pygame_sdl2 sources =="
cd "$RUNNER_TEMP"
git clone --depth 1 --branch v0.2.1 --recurse-submodules https://github.com/Grimiku/RenPy-Vita-8.git "$REN"
test "$(git -C "$REN" rev-parse HEAD)" = "6b028e46a67d9c4d7edffc35cb20c8c4adff88c3"
cd "$REN"
git submodule update --init --recursive

# Pygame_sdl2 adds SDL_WINDOW_OPENGL to every window unless this opt-out is
# honored. The Vita app uses software surfaces, so its shim must set this
# variable before creating a window. Fail the build if the pinned dependency
# no longer implements the exact opt-out that the runtime relies on.
PYGAME_DISPLAY="pygame_sdl2/src/pygame_sdl2/display.pyx"
grep -Fq 'PYGAME_SDL2_AVOID_GL' "$PYGAME_DISPLAY"
grep -Fq 'if int(_get_hint("PYGAME_SDL2_AVOID_GL", "0"))' "$PYGAME_DISPLAY"

# PVR_PSP2 is not part of the stock VitaSDK bootstrap. Fetch its open
# header/NID database and generate the weak import stubs needed by the PVR
# renderer before configuring the Ren'Py executable.
PVR_SRC="$RUNNER_TEMP/PVR_PSP2"
git clone --depth 1 https://github.com/GrapheneCt/PVR_PSP2.git "$PVR_SRC"
test "$(git -C "$PVR_SRC" rev-parse HEAD)" = "ae4df4b723f3f1aa629b1f3b276b9cca6d663891"

PVR_INCLUDE_DIR="$RUNNER_TEMP/pvr-include"
mkdir -p "$PVR_INCLUDE_DIR/gpu_es4"
cp "$PVR_SRC/include/gpu_es4/psp2_pvr_hint.h" "$PVR_INCLUDE_DIR/gpu_es4/psp2_pvr_hint.h"
export PVR_INCLUDE_DIR

PVR_STUB_DIR="$RUNNER_TEMP/pvr-stubs"
mkdir -p "$PVR_STUB_DIR"
vita-libs-gen \
  "$PVR_SRC/lib/vitasdk_out/gpu_es4_ext.yml" \
  "$PVR_SRC/lib/vitasdk_out/IMGEGL.yml" \
  "$PVR_SRC/lib/vitasdk_out/GLESv2.yml" \
  "$PVR_SRC/lib/vitasdk_out/GLESv1_CM.yml" \
  "$PVR_STUB_DIR"
make -C "$PVR_STUB_DIR" -j2
# vita-libs-gen adds a leading "lib" to the YAML library key. These YML
# names already start with "lib", so the generated archives are "liblib...".
# Install every generated strong/weak archive without renaming it, matching
# the upstream Ren'Py CMake link names such as libgpu_es4_ext_stub_weak.
find "$PVR_STUB_DIR" -maxdepth 1 -name '*.a' -print -quit | grep -q .
cp "$PVR_STUB_DIR"/*.a "$VITASDK/arm-vita-eabi/lib/"

# The PVR binary runtime bundle is separate from the development headers.
PVR_ZIP="$RUNNER_TEMP/RenPy_Vita_8_v0.2.1_PVR.zip"
PVR_DIR="$RUNNER_TEMP/pvr-runtime"
mkdir -p "$PVR_DIR"
curl --fail --location --retry 5 --retry-delay 3 \
  "https://github.com/Grimiku/RenPy-Vita-8/releases/download/v0.2.1/RenPy_Vita_8_v0.2.1_PVR.zip" \
  --output "$PVR_ZIP"
echo "139a48dbcf7c8766a0ba7ada4e7db12a52d45b7600ce211f1b7c7ff15b16826e  $PVR_ZIP" | sha256sum --check
unzip -q "$PVR_ZIP" -d "$PVR_DIR"

# Apply small VitaSDK API compatibility fixes to the Ren'Py Vita movie helper.
python3 - <<'PY'
from pathlib import Path
p = Path("renpy-8/module/renpy_vita.c")
s = p.read_text()
if "#include <malloc.h>" not in s:
    s = s.replace("#include <stdlib.h>\n", "#include <stdlib.h>\n#include <malloc.h>\n", 1)

old_streams = r"""        int n = sceAvPlayerStreamCount(movie_player);
        printf("Stream count: %d\n", n);

        for (int i = 0; i < n; i++) {
            sceAvPlayerGetStreamInfo(movie_player, i, &info);

            if (info.type == SCE_AVPLAYER_AUDIO) {
                printf("Video: audio stream: freq=%d, channels=%d\n",
                        info.details.audio.sampleRate, info.details.audio.channelCount);

                // Enable
                printf("Enable audio stream\n");
                sceAvPlayerEnableStream(movie_player, i);
            } else if (info.type == SCE_AVPLAYER_VIDEO) {
                printf("Video: video stream: width=%d, height=%d, lang=%d\n",
                        info.details.video.width, info.details.video.height, info.details.video.languageCode);

                // Enable
                printf("Enable video stream\n");
                sceAvPlayerEnableStream(movie_player, i);
            }
        }
"""
new_streams = r"""        int n = 0;
        // VitaSDK's public AVPlayer API exposes GetStreamInfo but not the
        // older StreamCount/EnableStream calls used by this upstream source.
        // Query a bounded range and let AVPlayer select its default streams.
        for (int i = 0; i < 16; i++) {
            memset(&info, 0, sizeof(SceAvPlayerStreamInfo));
            if (sceAvPlayerGetStreamInfo(movie_player, i, &info) < 0) {
                break;
            }
            n++;
            if (info.type == SCE_AVPLAYER_AUDIO) {
                printf("Video: audio stream: freq=%d, channels=%d\n",
                        info.details.audio.sampleRate, info.details.audio.channelCount);
            } else if (info.type == SCE_AVPLAYER_VIDEO) {
                printf("Video: video stream: width=%d, height=%d, lang=%d\n",
                        info.details.video.width, info.details.video.height, info.details.video.languageCode);
            }
        }
        printf("Stream count (queried): %d\n", n);
"""
if old_streams not in s:
    raise SystemExit("Could not locate old AVPlayer stream enumeration block")
s = s.replace(old_streams, new_streams, 1)
s = s.replace("uint8_t *src_slices[3] = { nv12_data,",
              "const uint8_t *src_slices[3] = { nv12_data,", 1)
p.write_text(s)

# Patch CMake's include search path to include the PVR release's headers.
cmake = Path("renpy-vita/CMakeLists.txt")
cs = cmake.read_text()
marker = '    "include/module/pygame_sdl2/src"\n'
if marker not in cs:
    raise SystemExit("Could not locate Vita CMake include list")
cs = cs.replace(marker, marker + '    "$ENV{PVR_INCLUDE_DIR}"\n', 1)
# The upstream CMake file links taihen_stub, but the complete Ren'Py Vita
# source tree contains no taiHEN calls or symbols. VSH bridge calls are linked
# by SceVshBridge_stub below, so this stale dependency is unnecessary.
cs = cs.replace("  taihen_stub\n", "")
if "taihen_stub" in cs:
    raise SystemExit("Unremoved taihen_stub linker dependency")

# SDL2_mixer is built statically with ModPlug, OpusFile and libxmp-lite
# enabled by the VitaSDK package recipe. Its static references must be resolved
# after SDL2_mixer itself. ModPlug is C++ and therefore also needs libstdc++.
sdl_audio_anchor = "  SDL2_mixer \n  SDL2_image \n"
if sdl_audio_anchor not in cs:
    raise SystemExit("Could not locate SDL2_mixer dependency block")
cs = cs.replace(
    sdl_audio_anchor,
    "  SDL2_mixer \n  modplug \n  stdc++ \n  opusfile \n  xmp-lite \n  SDL2_image \n",
    1,
)

# Static archives are order-sensitive with GNU ld. vorbisfile references
# vorbis/ogg, opusfile references opus/ogg, and the LAME archive's bundled
# mpglib interface references mpg123. Put providers after their consumers.
# The pinned Ren'Py Vita 8 CMake file orders these archives as
# vorbis, vorbisfile, ogg, mpg123, FLAC, mikmod, opus, swresample,
# mp3lame, avutil. GNU ld is order-sensitive: put each consumer before
# its providers so SDL2_mixer's transitive symbols resolve.
audio_order = (
    "  vorbis\n  vorbisfile\n  ogg\n"
    "  mpg123\n  FLAC\n  mikmod\n  opus\n"
    "  swresample \n  mp3lame\n  avutil \n"
)
if audio_order not in cs:
    raise SystemExit("Could not locate pinned Ren'Py Vita audio-library block")
cs = cs.replace(
    audio_order,
    "  vorbisfile\n  vorbis\n  ogg\n"
    "  FLAC\n  mikmod\n  opus\n"
    "  swresample \n  mp3lame\n  mpg123\n  avutil \n",
    1,
)
# vita-elf-create appends SCE module/import metadata to the first
# PT_LOAD segment. The default GNU ld script can place the next segment so
# close to the code segment that the metadata no longer fits. Reserve the
# documented 8 KiB gap after .eh_frame without adding file-backed payload.
linker_script = Path("renpy-vita/vita-sce-room.ld")
linker_script.write_text(
    "/* Reserve room for Vita SCE metadata after the executable code segment. */\n"
    "SECTIONS\n"
    "{\n"
    "    . += 0x2000;\n"
    "} INSERT AFTER .eh_frame;\n"
)
link_flags = (
    'set_property(TARGET "${ELF}" APPEND_STRING PROPERTY LINK_FLAGS '
    '" -Wl,-T,${CMAKE_CURRENT_SOURCE_DIR}/vita-sce-room.ld -Wl,--wrap=sceGxmEndScene")\n'
)
insert_before = 'vita_create_self("${SELF}"\n'
if insert_before not in cs:
    raise SystemExit("Could not locate vita_create_self in Vita CMake file")
cs = cs.replace(insert_before, link_flags + "\n" + insert_before, 1)
# Add Vita user-mode DMA and cache-maintenance imports for the GXM upload.
if "SceKernelDmacMgr_stub" not in cs:
    power_anchor = "  ScePower_stub\n"
    if power_anchor not in cs:
        raise SystemExit("Could not locate ScePower_stub in Vita link libraries")
    cs = cs.replace(
        power_anchor,
        power_anchor + "  SceKernelDmacMgr_stub\n  SceCompat_stub\n",
        1,
    )
cmake.write_text(cs)

# Avoid noisy distutils 'no commands supplied' messages. --name executes the
# Cython generation pass, then exits without attempting a host-native build.
runner = Path("renpy-vita/all_in_one.bash")
rs = runner.read_text()
rs = rs.replace("PYGAME_SDL2_STATIC=1 python3 setup.py\n",
                "PYGAME_SDL2_STATIC=1 python3 setup.py --name\n", 1)
rs = rs.replace("RENPY_DEPS_INSTALL=$VITASDK/arm-vita-eabi RENPY_STATIC=1 python3 setup.py\n",
                "RENPY_DEPS_INSTALL=$VITASDK/arm-vita-eabi RENPY_STATIC=1 python3 setup.py --name\n", 1)
rs = rs.replace("rm tinyfiledialogs.c _renpytfd.c sdl2.c pygame_sdl2.mixer.c pygame_sdl2.font.c pygame_sdl2.mixer_music.c",
                "rm -f tinyfiledialogs.c _renpytfd.c sdl2.c pygame_sdl2.mixer.c pygame_sdl2.font.c pygame_sdl2.mixer_music.c", 1)
runner.write_text(rs)

# pygame_sdl2 normally copies each software frame to the SDL window surface
# and asks SDL to update that surface. Use the already-created Vita GXM
# renderer directly instead: upload the original Pygame surface once as a
# streaming texture and let GXM scale it into the physical 960x544 viewport.
display_pxd = Path("pygame_sdl2/src/pygame_sdl2/display.pxd")
ds = display_pxd.read_text()
window_anchor = """    cdef SDL_Window *window
    cdef SDL_Surface *window_surface
    cdef public Surface surface
"""
window_replacement = """    cdef SDL_Window *window
    cdef SDL_Surface *window_surface
    cdef public Surface surface
    cdef SDL_Renderer *present_renderer
    cdef SDL_Texture *present_texture
    cdef SDL_Texture *present_textures[3]
    cdef void *present_scene_contexts[3]
    cdef int present_texture_w
    cdef int present_texture_h
    cdef int present_texture_format
    cdef int present_active_index
    cdef int present_next_index
"""
if window_anchor not in ds:
    raise SystemExit("Could not locate pygame_sdl2 Window fields")
display_pxd.write_text(ds.replace(window_anchor, window_replacement, 1))

display = Path("pygame_sdl2/src/pygame_sdl2/display.pyx")
ds = display.read_text()
imports_anchor = """from libc.stdlib cimport calloc, free
from pygame_sdl2.locals import SRCALPHA, GL_SWAP_CONTROL
"""
imports_replacement = """from libc.stdlib cimport calloc, free
from libc.stdint cimport uintptr_t
from pygame_sdl2.locals import SRCALPHA, GL_SWAP_CONTROL
import time

cdef double _vita_present_stats_start = 0.0
cdef int _vita_present_stats_frames = 0
cdef double _vita_present_stats_clear = 0.0
cdef double _vita_present_stats_lock = 0.0
cdef double _vita_present_stats_upload = 0.0
cdef double _vita_present_stats_cache = 0.0
cdef double _vita_present_stats_dma = 0.0
cdef double _vita_present_stats_cpu_upload = 0.0
cdef double _vita_present_stats_copy = 0.0
cdef double _vita_present_stats_present = 0.0
cdef int _vita_present_stats_dma_ok = 0
cdef int _vita_present_stats_cpu_fallback = 0
cdef int _vita_present_stats_last_cache = 0
cdef int _vita_present_stats_last_dma = 0
cdef int _vita_present_stats_last_pitch = 0
cdef int _vita_present_stats_last_source_pitch = 0
cdef int _vita_present_stats_last_bytes = 0

""" + """
cdef extern from "psp2/kernel/dmac.h":
    int sceDmacMemcpy(void *dst, const void *src, unsigned int size)

cdef extern from "psp2/compat.h":
    int sceCompatCache(int mode, void *addr, unsigned int size)

cdef extern from *:
    """
    #include <psp2/gxm.h>

    static int vita_gxm_capture_active = 0;
    static SceGxmContext *vita_gxm_captured_context = NULL;

    int __real_sceGxmEndScene(
        SceGxmContext *context,
        const SceGxmNotification *vertexNotification,
        const SceGxmNotification *fragmentNotification
    );

    int __wrap_sceGxmEndScene(
        SceGxmContext *context,
        const SceGxmNotification *vertexNotification,
        const SceGxmNotification *fragmentNotification
    ) {
        int result = __real_sceGxmEndScene(
            context, vertexNotification, fragmentNotification);
        if (result >= 0 && vita_gxm_capture_active) {
            vita_gxm_captured_context = context;
        }
        return result;
    }

    static void vita_gxm_capture_begin(void) {
        vita_gxm_captured_context = NULL;
        vita_gxm_capture_active = 1;
    }

    static void *vita_gxm_capture_end(void) {
        vita_gxm_capture_active = 0;
        return (void *)vita_gxm_captured_context;
    }

    static void vita_gxm_finish_scene(void *context) {
        if (context != NULL) {
            sceGxmFinish((SceGxmContext *)context);
        }
    }
    """
    void vita_gxm_capture_begin()
    void *vita_gxm_capture_end()
    void vita_gxm_finish_scene(void *context)
"""
if "sceDmacMemcpy" not in ds:
    if imports_anchor not in ds:
        raise SystemExit("Could not locate pygame_sdl2 display imports for Vita DMA")
    ds = ds.replace(imports_anchor, imports_replacement, 1)
init_anchor = """        self.create_flags = flags

        # If we do not get the AVOID_GL hint, we always create a GL-compatible
"""
init_replacement = """        self.create_flags = flags
        self.present_renderer = NULL
        self.present_texture = NULL
        for i in range(3):
            self.present_textures[i] = NULL
            self.present_scene_contexts[i] = NULL
        self.present_texture_w = 0
        self.present_texture_h = 0
        self.present_texture_format = SDL_PIXELFORMAT_UNKNOWN
        self.present_active_index = -1
        self.present_next_index = 0

        # If we do not get the AVOID_GL hint, we always create a GL-compatible
"""
if init_anchor not in ds:
    raise SystemExit("Could not locate pygame_sdl2 Window initialization")
ds = ds.replace(init_anchor, init_replacement, 1)

window_surface_anchor = """            self.window_surface = SDL_GetWindowSurface(self.window)

            # If the surface is 32-bit, we can use it directly. Otherwise,
"""
window_surface_replacement = """            self.window_surface = SDL_GetWindowSurface(self.window)
            if self.window_surface == NULL:
                raise error()

            # If the surface is 32-bit, we can use it directly. Otherwise,
"""
if window_surface_anchor not in ds:
    raise SystemExit("Could not locate pygame_sdl2 SDL_GetWindowSurface call")
ds = ds.replace(window_surface_anchor, window_surface_replacement, 1)

surface_anchor = """            self.create_surface()

        except:
"""
surface_replacement = """            self.create_surface()
            if self.gl_context == NULL:
                self.present_renderer = SDL_GetRenderer(self.window)

        except:
"""
if surface_anchor not in ds:
    raise SystemExit("Could not locate pygame_sdl2 window surface creation")
ds = ds.replace(surface_anchor, surface_replacement, 1)

destroy_anchor = """        if self.gl_context != NULL:
            SDL_GL_DeleteContext(self.gl_context)

        if self.surface:
"""
destroy_replacement = """        cdef int i
        for i in range(3):
            if self.present_scene_contexts[i] != NULL:
                vita_gxm_finish_scene(self.present_scene_contexts[i])
                break
        for i in range(3):
            if self.present_textures[i] != NULL:
                SDL_DestroyTexture(self.present_textures[i])
                self.present_textures[i] = NULL
            self.present_scene_contexts[i] = NULL
        self.present_texture = NULL
        self.present_active_index = -1
        self.present_next_index = 0

        if self.gl_context != NULL:
            SDL_GL_DeleteContext(self.gl_context)

        if self.surface:
"""
if destroy_anchor not in ds:
    raise SystemExit("Could not locate pygame_sdl2 Window.destroy")
ds = ds.replace(destroy_anchor, destroy_replacement, 1)

method_anchor = """    def get_surface(self):
        return self.surface
"""
method_replacement = '''    def present_surface(self, Surface source, dest=None, clear_color=(0, 0, 0)):
        """Present a Pygame surface through the native SDL renderer.

        On Vita this uses the GXM renderer created by SDL's accelerated
        window-surface path. The source remains in normal Pygame memory;
        GXM handles the final scaling and display copy.
        """
        global _vita_present_stats_start, _vita_present_stats_frames
        global _vita_present_stats_clear, _vita_present_stats_lock
        global _vita_present_stats_upload, _vita_present_stats_cache
        global _vita_present_stats_dma, _vita_present_stats_cpu_upload
        global _vita_present_stats_copy, _vita_present_stats_present
        global _vita_present_stats_dma_ok, _vita_present_stats_cpu_fallback
        global _vita_present_stats_last_cache, _vita_present_stats_last_dma
        global _vita_present_stats_last_pitch, _vita_present_stats_last_source_pitch
        global _vita_present_stats_last_bytes
        cdef SDL_Rect dstrect
        cdef SDL_Rect *dst_ptr = NULL
        cdef Uint32 pixel_format
        cdef int width
        cdef int height
        cdef int result
        cdef int texture_pitch
        cdef int cache_result
        cdef int dma_result
        cdef unsigned int upload_size
        cdef void *upload_pixels
        cdef bint uploaded
        cdef Uint8 red
        cdef Uint8 green
        cdef Uint8 blue
        cdef Uint8 alpha
        cdef double t_frame
        cdef double t_clear
        cdef double t_surface_locked
        cdef double t_upload_end
        cdef double t_copy_end
        cdef double t_present_end
        cdef double t_stage
        cdef double cache_ms
        cdef double dma_ms
        cdef double cpu_upload_ms
        cdef double stage_ms
        cdef int frames
        cdef double elapsed
        cdef int target_index
        cdef int i
        cdef void *scene_context

        if self.gl_context != NULL:
            return False

        if self.present_renderer == NULL:
            self.present_renderer = SDL_GetRenderer(self.window)
        if self.present_renderer == NULL:
            return False

        width = source.surface.w
        height = source.surface.h
        if width <= 0 or height <= 0:
            return False
        pixel_format = source.surface.format.format

        if (self.present_textures[0] == NULL or
                self.present_texture_w != width or
                self.present_texture_h != height or
                self.present_texture_format != pixel_format):
            # Finish the renderer once before destroying any textures it may
            # still be sampling. All three texture slots share this GXM
            # context, so one finish retires every outstanding scene.
            for i in range(3):
                if self.present_scene_contexts[i] != NULL:
                    vita_gxm_finish_scene(self.present_scene_contexts[i])
                    break
            for i in range(3):
                if self.present_textures[i] != NULL:
                    SDL_DestroyTexture(self.present_textures[i])
                    self.present_textures[i] = NULL
                self.present_scene_contexts[i] = NULL
            self.present_texture = NULL
            self.present_active_index = -1
            self.present_next_index = 0

            for i in range(3):
                self.present_textures[i] = SDL_CreateTexture(
                    self.present_renderer, pixel_format,
                    SDL_TEXTUREACCESS_STREAMING, width, height)
                if self.present_textures[i] == NULL:
                    for i in range(3):
                        if self.present_textures[i] != NULL:
                            SDL_DestroyTexture(self.present_textures[i])
                            self.present_textures[i] = NULL
                    raise error()
                if SDL_SetTextureBlendMode(
                        self.present_textures[i], SDL_BLENDMODE_NONE):
                    for i in range(3):
                        if self.present_textures[i] != NULL:
                            SDL_DestroyTexture(self.present_textures[i])
                            self.present_textures[i] = NULL
                    raise error()

            self.present_texture_w = width
            self.present_texture_h = height
            self.present_texture_format = pixel_format

        target_index = self.present_next_index
        scene_context = self.present_scene_contexts[target_index]
        if scene_context != NULL:
            # SDL uses one GXM context for this renderer. Finishing that
            # context retires every queued scene, not only the target slot.
            # Clear every slot marker so we do not redundantly fence again
            # on each of the next two texture rotations.
            vita_gxm_finish_scene(scene_context)
            for i in range(3):
                self.present_scene_contexts[i] = NULL
        self.present_texture = self.present_textures[target_index]

        if dest is not None:
            dstrect.x = int(dest[0])
            dstrect.y = int(dest[1])
            dstrect.w = int(dest[2])
            dstrect.h = int(dest[3])
            dst_ptr = &dstrect

        red = int(clear_color[0]) if len(clear_color) > 0 else 0
        green = int(clear_color[1]) if len(clear_color) > 1 else 0
        blue = int(clear_color[2]) if len(clear_color) > 2 else 0
        alpha = int(clear_color[3]) if len(clear_color) > 3 else 255

        t_frame = time.perf_counter()
        if SDL_SetRenderDrawColor(self.present_renderer, red, green, blue, alpha):
            raise error()
        if SDL_RenderClear(self.present_renderer):
            raise error()
        t_clear = time.perf_counter()

        cache_ms = 0.0
        dma_ms = 0.0
        cpu_upload_ms = 0.0
        if SDL_LockSurface(source.surface):
            raise error()
        try:
            t_surface_locked = time.perf_counter()
            uploaded = False
            upload_size = <unsigned int>(source.surface.pitch * height)
            _vita_present_stats_last_bytes = <int>upload_size
            _vita_present_stats_last_source_pitch = source.surface.pitch
            _vita_present_stats_last_pitch = 0
            _vita_present_stats_last_cache = 0
            _vita_present_stats_last_dma = 0

            # Vita CDRAM is uncached. Flush the cached Pygame source surface,
            # then let the DMA engine transfer it into the GXM streaming
            # texture. Keep SDL's CPU uploader as a safe fallback.
            if (upload_size >= 65536 and
                    source.surface.pitch == width * source.surface.format.BytesPerPixel and
                    (source.surface.pitch & 15) == 0 and
                    (upload_size & 15) == 0 and
                    (<uintptr_t>source.surface.pixels & 15) == 0):
                if SDL_LockTexture(
                        self.present_texture, NULL, &upload_pixels, &texture_pitch) == 0:
                    try:
                        _vita_present_stats_last_pitch = texture_pitch
                        if (texture_pitch == source.surface.pitch and
                                (<uintptr_t>upload_pixels & 15) == 0):
                            t_stage = time.perf_counter()
                            cache_result = sceCompatCache(
                                2, source.surface.pixels, upload_size)
                            cache_ms = time.perf_counter() - t_stage
                            _vita_present_stats_last_cache = cache_result
                            if cache_result == 0:
                                t_stage = time.perf_counter()
                                dma_result = sceDmacMemcpy(
                                    upload_pixels, source.surface.pixels, upload_size)
                                dma_ms = time.perf_counter() - t_stage
                                _vita_present_stats_last_dma = dma_result
                                uploaded = (dma_result >= 0)
                    finally:
                        SDL_UnlockTexture(self.present_texture)

            if not uploaded:
                t_stage = time.perf_counter()
                result = SDL_UpdateTexture(
                    self.present_texture, NULL,
                    source.surface.pixels, source.surface.pitch)
                cpu_upload_ms = time.perf_counter() - t_stage
            else:
                result = 0
        finally:
            SDL_UnlockSurface(source.surface)
        t_upload_end = time.perf_counter()
        if result:
            raise error()

        if SDL_RenderCopy(self.present_renderer, self.present_texture, NULL, dst_ptr):
            raise error()
        t_copy_end = time.perf_counter()
        vita_gxm_capture_begin()
        SDL_RenderPresent(self.present_renderer)
        scene_context = vita_gxm_capture_end()
        if scene_context == NULL:
            raise RuntimeError("Vita GXM did not report the completed presenter scene")
        self.present_scene_contexts[target_index] = scene_context
        self.present_active_index = target_index
        self.present_next_index = (target_index + 1) % 3
        t_present_end = time.perf_counter()

        if _vita_present_stats_start <= 0.0:
            _vita_present_stats_start = t_frame
        _vita_present_stats_frames += 1
        _vita_present_stats_clear += (t_clear - t_frame) * 1000.0
        _vita_present_stats_lock += (t_surface_locked - t_clear) * 1000.0
        _vita_present_stats_upload += (t_upload_end - t_surface_locked) * 1000.0
        _vita_present_stats_cache += cache_ms * 1000.0
        _vita_present_stats_dma += dma_ms * 1000.0
        _vita_present_stats_cpu_upload += cpu_upload_ms * 1000.0
        _vita_present_stats_copy += (t_copy_end - t_upload_end) * 1000.0
        _vita_present_stats_present += (t_present_end - t_copy_end) * 1000.0
        if uploaded:
            _vita_present_stats_dma_ok += 1
        else:
            _vita_present_stats_cpu_fallback += 1

        elapsed = t_present_end - _vita_present_stats_start
        if elapsed >= 5.0:
            frames = max(1, _vita_present_stats_frames)
            print(
                "[VITA PERF PRESENT] frames={} clear_ms={:.1f} surface_lock_ms={:.1f} upload_total_ms={:.1f} cache_ms={:.1f} dma_ms={:.1f} cpu_upload_ms={:.1f} render_copy_ms={:.1f} render_present_ms={:.1f} dma_ok={} cpu_fallback={} size={}x{} pitch={}/{} bytes={} cache_rc={} dma_rc={}".format(
                    frames,
                    _vita_present_stats_clear / frames,
                    _vita_present_stats_lock / frames,
                    _vita_present_stats_upload / frames,
                    _vita_present_stats_cache / frames,
                    _vita_present_stats_dma / frames,
                    _vita_present_stats_cpu_upload / frames,
                    _vita_present_stats_copy / frames,
                    _vita_present_stats_present / frames,
                    _vita_present_stats_dma_ok,
                    _vita_present_stats_cpu_fallback,
                    width,
                    height,
                    _vita_present_stats_last_pitch,
                    _vita_present_stats_last_source_pitch,
                    _vita_present_stats_last_bytes,
                    _vita_present_stats_last_cache,
                    _vita_present_stats_last_dma,
                )
            )
            _vita_present_stats_start = t_present_end
            _vita_present_stats_frames = 0
            _vita_present_stats_clear = 0.0
            _vita_present_stats_lock = 0.0
            _vita_present_stats_upload = 0.0
            _vita_present_stats_cache = 0.0
            _vita_present_stats_dma = 0.0
            _vita_present_stats_cpu_upload = 0.0
            _vita_present_stats_copy = 0.0
            _vita_present_stats_present = 0.0
            _vita_present_stats_dma_ok = 0
            _vita_present_stats_cpu_fallback = 0
        return True

    def present_cached_surface(self, dest=None, clear_color=(0, 0, 0)):
        """Re-present the last uploaded texture without touching CPU pixels."""
        cdef SDL_Rect dstrect
        cdef SDL_Rect *dst_ptr = NULL
        cdef Uint8 red
        cdef Uint8 green
        cdef Uint8 blue
        cdef Uint8 alpha
        cdef void *scene_context

        if self.present_renderer == NULL or self.present_active_index < 0:
            return False
        self.present_texture = self.present_textures[self.present_active_index]

        if dest is not None:
            dstrect.x = int(dest[0])
            dstrect.y = int(dest[1])
            dstrect.w = int(dest[2])
            dstrect.h = int(dest[3])
            dst_ptr = &dstrect

        red = int(clear_color[0]) if len(clear_color) > 0 else 0
        green = int(clear_color[1]) if len(clear_color) > 1 else 0
        blue = int(clear_color[2]) if len(clear_color) > 2 else 0
        alpha = int(clear_color[3]) if len(clear_color) > 3 else 255

        if SDL_SetRenderDrawColor(self.present_renderer, red, green, blue, alpha):
            raise error()
        if SDL_RenderClear(self.present_renderer):
            raise error()
        if SDL_RenderCopy(self.present_renderer, self.present_texture, NULL, dst_ptr):
            raise error()
        vita_gxm_capture_begin()
        SDL_RenderPresent(self.present_renderer)
        scene_context = vita_gxm_capture_end()
        if scene_context == NULL:
            raise RuntimeError("Vita GXM did not report the cached presenter scene")
        self.present_scene_contexts[self.present_active_index] = scene_context
        return True

    def get_surface(self):
        return self.surface
'''
if method_anchor not in ds:
    raise SystemExit("Could not locate pygame_sdl2 Window.get_surface")
ds = ds.replace(method_anchor, method_replacement, 1)

# A single SDL surface lock must always have exactly one matching unlock.
# A duplicate lock leaves the persistent Pygame framebuffer locked after
# presentation and crashes on the next frame's first blit.
if method_replacement.count("SDL_LockSurface(source.surface)") != 1:
    raise SystemExit("Vita presenter must lock its source surface exactly once")
if method_replacement.count("SDL_UnlockSurface(source.surface)") != 1:
    raise SystemExit("Vita presenter must unlock its source surface exactly once")
lock_at = method_replacement.index("SDL_LockSurface(source.surface)")
try_at = method_replacement.index("        try:", lock_at)
unlock_at = method_replacement.index("SDL_UnlockSurface(source.surface)")
finally_at = method_replacement.rfind("        finally:", try_at, unlock_at)
if not (lock_at < try_at < finally_at < unlock_at):
    raise SystemExit("Vita source-surface unlock is not protected by the matching finally")
texture_lock_at = method_replacement.index("SDL_LockTexture(")
texture_try_at = method_replacement.index("                    try:", texture_lock_at)
texture_unlock_at = method_replacement.index("SDL_UnlockTexture(self.present_texture)", texture_try_at)
texture_finally_at = method_replacement.rfind("                    finally:", texture_try_at, texture_unlock_at)
if method_replacement.count("SDL_LockTexture(") != 1:
    raise SystemExit("Vita presenter must lock its streaming texture exactly once")
if method_replacement.count("SDL_UnlockTexture(self.present_texture)") != 1:
    raise SystemExit("Vita presenter must unlock its streaming texture exactly once")
if not (texture_lock_at < texture_try_at < texture_finally_at < texture_unlock_at):
    raise SystemExit("Vita streaming-texture unlock is not protected by the matching finally")

module_anchor = """def get_surface():
    if main_window is None:
        return None

    return main_window.get_surface()
"""
module_replacement = """def get_surface():
    if main_window is None:
        return None

    return main_window.get_surface()


def present_surface(Surface source, dest=None, clear_color=(0, 0, 0)):
    if main_window is None:
        return False
    return main_window.present_surface(source, dest, clear_color)


def present_cached(dest=None, clear_color=(0, 0, 0)):
    if main_window is None:
        return False
    return main_window.present_cached_surface(dest, clear_color)


def get_renderer_name():
    cdef SDL_Renderer *renderer
    cdef SDL_RendererInfo info

    if main_window is None:
        return None
    renderer = SDL_GetRenderer(main_window.window)
    if renderer == NULL:
        return None
    if SDL_GetRendererInfo(renderer, &info):
        return None
    if info.name == NULL:
        return None
    return (<bytes>info.name).decode("utf-8", "replace")
"""
if module_anchor not in ds:
    raise SystemExit("Could not locate pygame_sdl2 display.get_surface function")
ds = ds.replace(module_anchor, module_replacement, 1)
display.write_text(ds)
PY

cp "$ROOT/vita-port/runtime/sndarray.py" pygame_sdl2/src/pygame_sdl2/sndarray.py

# pygame_sdl2 accepts Pygame's fill(..., special_flags=...) argument but its
# current implementation ignores it. Route the two blend modes used by
# FluxABlock through pygame_sdl2's native blitter instead of a slow Python loop.
python3 - <<'PY'
from pathlib import Path
surface = Path("pygame_sdl2/src/pygame_sdl2/surface.pyx")
source = surface.read_text()
anchor = """        cdef int err

        if rect is not None:
"""
replacement = """        cdef int err

        if special_flags:
            if rect is None:
                rect = self.get_rect()
            elif not isinstance(rect, Rect):
                rect = Rect(rect)
            if rect.w <= 0 or rect.h <= 0:
                return Rect(0, 0, 0, 0)
            temp = Surface((rect.w, rect.h), SRCALPHA, 32)
            temp.fill(color)
            return self.blit(temp, rect.topleft, special_flags=special_flags)

        if rect is not None:
"""
if anchor not in source:
    raise SystemExit("Could not locate pygame_sdl2 Surface.fill implementation")
surface.write_text(source.replace(anchor, replacement, 1))
PY

python3 - <<'PY'
from pathlib import Path

main = Path("renpy-vita/source/main.c")
s = main.read_text()
da = "PyMODINIT_FUNC PyInit_pygame_sdl2_error(void);\n"
dd = "PyMODINIT_FUNC PyInit_pygame_sdl2_font(void);\nPyMODINIT_FUNC PyInit_pygame_sdl2_mixer(void);\nPyMODINIT_FUNC PyInit_pygame_sdl2_mixer_music(void);\n"
if "PyInit_pygame_sdl2_mixer_music" not in s:
    if da not in s: raise SystemExit("Pygame module declarations not found")
    s = s.replace(da, da + dd, 1)
ea = '        {"pygame_sdl2.error", PyInit_pygame_sdl2_error},\n'
ed = '        {"pygame_sdl2.font", PyInit_pygame_sdl2_font},\n        {"pygame_sdl2.mixer", PyInit_pygame_sdl2_mixer},\n        {"pygame_sdl2.mixer_music", PyInit_pygame_sdl2_mixer_music},\n'
if '"pygame_sdl2.mixer_music"' not in s:
    if ea not in s: raise SystemExit("Pygame module table not found")
    s = s.replace(ea, ea + ed, 1)

# Only raise performance clocks when below the required floor. The setters
# are absolute, so preserve higher frequencies selected through PSVshell.
clock_anchor = """    /* Ren'Py is a bit CPU heavy. Increase CPU clocks */
    scePowerSetArmClockFrequency(444);
"""
clock_replacement = """    /* ArcadeBlock performance floors. Preserve higher user overclocks. */
    if (scePowerGetArmClockFrequency() < 444) {
        scePowerSetArmClockFrequency(444);
    }
    if (scePowerGetGpuClockFrequency() < 222) {
        scePowerSetGpuClockFrequency(222);
    }
    if (scePowerGetBusClockFrequency() < 222) {
        scePowerSetBusClockFrequency(222);
    }
    if (scePowerGetGpuXbarClockFrequency() < 166) {
        scePowerSetGpuXbarClockFrequency(166);
    }
    {
        char value[16];
        snprintf(value, sizeof(value), "%d", scePowerGetArmClockFrequency());
        SDL_setenv("ARCADEBLOCK_VITA_CPU_MHZ", value, 1);
        snprintf(value, sizeof(value), "%d", scePowerGetGpuClockFrequency());
        SDL_setenv("ARCADEBLOCK_VITA_GPU_MHZ", value, 1);
        snprintf(value, sizeof(value), "%d", scePowerGetBusClockFrequency());
        SDL_setenv("ARCADEBLOCK_VITA_BUS_MHZ", value, 1);
        snprintf(value, sizeof(value), "%d", scePowerGetGpuXbarClockFrequency());
        SDL_setenv("ARCADEBLOCK_VITA_XBAR_MHZ", value, 1);
    }
"""

if clock_anchor not in s:
    raise SystemExit("Could not locate pinned Ren'Py power-clock block")
s = s.replace(clock_anchor, clock_replacement, 1)
main.write_text(s)

script = Path("renpy-vita/all_in_one.bash")
s = script.read_text()
anchor = "mkdir -p tmp_build\n"
if "vita-port/runtime/numpy.py" not in s:
    if anchor not in s: raise SystemExit("Temporary Python directory not found")
    s = s.replace(anchor, anchor + 'cp "$GITHUB_WORKSPACE/vita-port/runtime/numpy.py" tmp_build/numpy.py\n', 1)
# Normalize the upstream removal line robustly across whitespace changes.
lines = s.splitlines()
patched_lines = []
found_remove = False
for line in lines:
    if ("tinyfiledialogs.c" in line and "_renpytfd.c" in line
            and "pygame_sdl2.mixer.c" in line and "pygame_sdl2.font.c" in line):
        patched_lines.append("rm -f tinyfiledialogs.c _renpytfd.c sdl2.c")
        found_remove = True
        continue
    if "PYGAME_SDL2_STATIC=1" in line and "python3 setup.py" in line and "--name" not in line:
        line = line.replace("python3 setup.py", "python3 setup.py --name", 1)
    if "RENPY_STATIC=1" in line and "python3 setup.py" in line and "--name" not in line:
        line = line.replace("python3 setup.py", "python3 setup.py --name", 1)
    patched_lines.append(line)
if not found_remove:
    raise SystemExit("Could not locate upstream Pygame C-module removal command")
script.write_text("\n".join(patched_lines) + "\n")

PY

echo "== Compile Python, Pygame and RenPy Vita runtime =="
cd "$REN/renpy-vita"
export OPENSSL_ROOT_DIR="$VITASDK/arm-vita-eabi"
export OPENSSL_INCLUDE_DIR="$VITASDK/arm-vita-eabi/include"
export CMAKE_PREFIX_PATH="$VITASDK/arm-vita-eabi"
bash all_in_one.bash

DIST="$REN/renpy-vita/DistributionTool"
test -s "$DIST/eboot.bin"
test -s "$DIST/lib/python311.zip"
python3 - <<'PY'
from zipfile import ZipFile
with ZipFile("DistributionTool/lib/python311.zip") as z:
    names = set(z.namelist())
    if "numpy.py" not in names:
        raise SystemExit("Runtime ZIP is missing numpy.py")
    # Upstream all_in_one.bash removes the source symlink after compileall
    # and keeps the adjacent bytecode module in the runtime ZIP.
    if not any(name in names for name in (
        "pygame_sdl2/sndarray.py",
        "pygame_sdl2/sndarray.pyc",
    )):
        raise SystemExit("Runtime ZIP is missing pygame_sdl2/sndarray.py or its bytecode")
PY


echo "== Reuse the already verified PVR runtime modules =="
MODULE_SOURCE="$(find "$PVR_DIR" -type f -name libgpu_es4_ext.suprx -print -quit)"
test -n "$MODULE_SOURCE"
MODULE_DIR="$(dirname "$MODULE_SOURCE")"

echo "== Assemble ArcadeBlock application files =="
APP="$RUNNER_TEMP/ArcadeBlock_Vita"
rm -rf "$APP"
mkdir -p "$APP"
# Retain every support file shipped by the upstream PVR runtime, then overlay
# our cross-compiled CPython/Pygame EBOOT and library archive.
cp -a "$PVR_DIR/." "$APP/"
cp -a "$DIST/." "$APP/"
mkdir -p "$APP/module" "$APP/sce_sys/livearea/contents" "$APP/licenses"
mkdir -p "$APP/fonts"
cp "$REN/pygame_sdl2/src/pygame_sdl2/DejaVuSans.ttf" "$APP/fonts/DejaVuSans.ttf"
cp /usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf "$APP/fonts/DejaVuSansMono.ttf"
cp /usr/share/doc/fonts-dejavu-core/copyright "$APP/licenses/DEJAVU_FONTS.txt"
cp -a "$MODULE_DIR/." "$APP/module/"
for module in libgpu_es4_ext.suprx libIMGEGL.suprx libGLESv2.suprx libpvrPSP2_WSEGL.suprx; do
  test -s "$APP/module/$module" || {
    echo "Missing Vita PVR module: $module"
    exit 1
  }
done

cp "$ROOT/vita-port/runtime/renpy.py" "$APP/renpy.py"
cp "$ROOT/vita-port/source/ArcadeBlock_1.9.15.py" "$APP/ArcadeBlock_1.9.15.py"
python3 "$ROOT/vita-port/assets/make_livearea.py"
ASSETS="$ROOT/vita-port/assets"
cp "$ASSETS/icon0.png" "$APP/sce_sys/icon0.png"
cp "$ASSETS/pic0.png" "$APP/sce_sys/pic0.png"
cp "$ASSETS/bg0.png" "$APP/sce_sys/livearea/contents/bg0.png"
cp "$ASSETS/startup.png" "$APP/sce_sys/livearea/contents/startup.png"
cp "$ASSETS/template.xml" "$APP/sce_sys/livearea/contents/template.xml"

cp "$REN/LICENSE" "$APP/licenses/REN_PY_VITA_MIT.txt"
cp "$REN/pygame_sdl2/COPYING.LGPL21" "$APP/licenses/pygame_sdl2-LGPL-2.1.txt"
cp "$REN/pygame_sdl2/COPYING.ZLIB" "$APP/licenses/pygame_sdl2-ZLIB.txt"
cp "$CPY/LICENSE" "$APP/licenses/PYTHON-PSVITA-LICENSE.txt" || true
cat > "$APP/README_VITA.txt" <<'EOF'
ARCADEBLOCK FOR PLAYSTATION VITA
Version 1.9.15

INSTALLATION
Install this VPK with VitaShell on a PS Vita configured to run homebrew.
After installation, launch ArcadeBlock from its LiveArea bubble.

CONTROLS
Cross: confirm / select
Circle: back / pause
Square: action / drop
Triangle: secondary action
D-pad or left analog stick: move / navigate
L shoulder: alternate hold / secondary action
R shoulder: game-specific action
Start: pause shortcut
Select: secondary menu shortcut
Touchscreen: mouse-style menus and in-game interaction

SAVES AND PRIVACY
Most saves and settings are stored locally under ux0:data/ArcadeBlock.
BlockaBlock retains its established path at ux0:data/Blockablock/saves.
No account, network service, online requirement or telemetry is included.

STARTUP DIAGNOSTICS
If startup fails, read ux0:data/ArcadeBlock/boot.log.
Handled game errors are also saved as last_error.log.
The app displays a Vita error panel when a Python startup error is caught.

DISPLAY AND AUDIO
The Vita display runs at 960x544. The games retain their 16:9 logical layout.
Stereo per-channel panning is approximated as a single channel gain by the
current Vita SDL mixer compatibility layer.

RUNTIME CREDITS
Ren'Py Vita 8 CPython 3.11 / SDL2 runtime by Grimiku and contributors.
pygame_sdl2 compatibility layer by Tom Rothamel, Patrick Dawson and contributors.
ArcadeBlock's Pygame and NumPy compatibility adapters are project-specific.
See licenses/ for included third-party notices.
EOF

echo "== Create Vita SFO and VPK package =="
vita-mksfoex -d ATTRIBUTE2=12 -s TITLE_ID=ABLK00001 -s APP_VER=01.00 \
  "ArcadeBlock" "$APP/sce_sys/param.sfo"

cd "$APP"
VPK_ARGS=()
while IFS= read -r -d '' file; do
  rel="$(printf '%s' "$file" | sed 's#^\./##')"
  case "$rel" in
    eboot.bin|sce_sys/param.sfo) continue ;;
  esac
  VPK_ARGS+=(-a "$file=$rel")
done < <(find . -type f -print0)

vita-pack-vpk -s sce_sys/param.sfo -b eboot.bin \
  "${VPK_ARGS[@]}" "$ROOT/ArcadeBlock_Vita.vpk"

echo "== Verify output package =="
unzip -t "$ROOT/ArcadeBlock_Vita.vpk"
unzip -Z1 "$ROOT/ArcadeBlock_Vita.vpk" > "$RUNNER_TEMP/vpk-files.txt"
for path in \
  eboot.bin sce_sys/param.sfo sce_sys/icon0.png sce_sys/pic0.png \
  sce_sys/livearea/contents/bg0.png \
  sce_sys/livearea/contents/startup.png \
  sce_sys/livearea/contents/template.xml \
  renpy.py ArcadeBlock_1.9.15.py lib/python311.zip fonts/DejaVuSans.ttf fonts/DejaVuSansMono.ttf \
  module/libgpu_es4_ext.suprx module/libIMGEGL.suprx \
  module/libGLESv2.suprx module/libpvrPSP2_WSEGL.suprx; do
  grep -Fxq "$path" "$RUNNER_TEMP/vpk-files.txt" || {
    echo "VPK is missing $path"
    exit 1
  }
done
test "$(stat -c %s "$ROOT/ArcadeBlock_Vita.vpk")" -gt 1000000
sha256sum "$ROOT/ArcadeBlock_Vita.vpk" | awk '{print $1 "  ArcadeBlock_Vita.vpk"}' | tee "$ROOT/ArcadeBlock_Vita.sha256"
du -h "$ROOT/ArcadeBlock_Vita.vpk"
echo "VPK package verification passed."
