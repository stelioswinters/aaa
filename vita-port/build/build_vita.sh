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
enabled = """    /* ArcadeBlock uses pygame_sdl2 software display surfaces. Retain the
       Vita framebuffer fallback while leaving the native GXM renderer enabled. */
    device->CreateWindowFramebuffer = VITA_CreateWindowFramebuffer;
    device->UpdateWindowFramebuffer = VITA_UpdateWindowFramebuffer;
    device->DestroyWindowFramebuffer = VITA_DestroyWindowFramebuffer;
"""
if disabled not in source:
    raise SystemExit("Pinned SDL Vita framebuffer callback block changed")
video.write_text(source.replace(disabled, enabled, 1))

framebuffer = root / "src/video/vita/SDL_vitaframebuffer.c"
source = framebuffer.read_text()
old_alloc = """    if (sceKernelGetMemBlockBase(*uid, &mem) < 0) {
        return NULL;
    }
"""
new_alloc = """    if (sceKernelGetMemBlockBase(*uid, &mem) < 0) {
        sceKernelFreeMemBlock(*uid);
        *uid = -1;
        return NULL;
    }
"""
if old_alloc not in source:
    raise SystemExit("Pinned SDL Vita GPU allocation block changed")
source = source.replace(old_alloc, new_alloc, 1)
old_buffer = """    data->buffer = vita_gpu_alloc(
        SCE_KERNEL_MEMBLOCK_TYPE_USER_CDRAM_RW,
        4 * SCREEN_W * SCREEN_H,
        &data->buffer_uid);

    // SDL_memset the buffer to black
"""
new_buffer = """    data->buffer_uid = -1;
    data->buffer = vita_gpu_alloc(
        SCE_KERNEL_MEMBLOCK_TYPE_USER_CDRAM_RW,
        4 * SCREEN_W * SCREEN_H,
        &data->buffer_uid);
    if (!data->buffer) {
        return SDL_SetError("Unable to allocate Vita software framebuffer");
    }

    // SDL_memset the buffer to black
"""
if old_buffer not in source:
    raise SystemExit("Pinned SDL Vita framebuffer allocation call changed")
framebuffer.write_text(source.replace(old_buffer, new_buffer, 1))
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
