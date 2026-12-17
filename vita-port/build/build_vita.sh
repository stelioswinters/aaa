#!/usr/bin/env bash
set -euo pipefail

ROOT="$GITHUB_WORKSPACE"
CPY="$RUNNER_TEMP/cpython-vita"
REN="$RUNNER_TEMP/RenPy-Vita-8"

echo "== Build patched CPython 3.11 for Vita =="
git clone --depth 1 --branch patch-1 https://github.com/Grimiku/cpython-vita.git "$CPY"
cd "$CPY"
python3 - <<'PY'
from pathlib import Path
p = Path("build_vita.sh")
s = p.read_text()
old = './configure --build=x86_64-pc-linux-gnu --host=arm-vita-eabi --with-build-python=python3.11 --prefix="$PREFIX" --disable-test-modules --with-ensurepip=no --disable-ipv6 CONFIG_SITE="config.site" CFLAGS="-Wl,-q,-z,nocopyreloc" CPPFLAGS="-Wl,-q,-z,nocopyreloc"'
new = 'CONFIG_SITE=config.site CFLAGS="-Wl,-q,-z,nocopyreloc" CPPFLAGS="-Wl,-q,-z,nocopyreloc" ./configure --build=x86_64-pc-linux-gnu --host=arm-vita-eabi --with-build-python=python3.11 --prefix="$PREFIX" --disable-test-modules --with-ensurepip=no --disable-ipv6'
if old not in s:
    raise SystemExit("Vita CPython configure line not found")
s = s.replace(old, new).replace("make -j$(nproc)", "make -j2")
p.write_text(s)
PY
bash build_vita.sh
bash compile_modules_vita.sh

echo "== Prepare RenPy Vita / pygame_sdl2 sources =="
cd "$RUNNER_TEMP"
git clone --depth 1 --recurse-submodules https://github.com/Grimiku/RenPy-Vita-8.git "$REN"
cd "$REN"
git submodule update --init --recursive
cp "$ROOT/vita-port/runtime/sndarray.py" pygame_sdl2/src/pygame_sdl2/sndarray.py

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
old_rm = "rm tinyfiledialogs.c _renpytfd.c sdl2.c pygame_sdl2.mixer.c pygame_sdl2.font.c pygame_sdl2.mixer_music.c"
new_rm = "rm tinyfiledialogs.c _renpytfd.c sdl2.c"
if old_rm not in s: raise SystemExit("Pygame C-module removal line not found")
script.write_text(s.replace(old_rm, new_rm, 1))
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
    for name in ("numpy.py", "pygame_sdl2/sndarray.py"):
        if name not in names:
            raise SystemExit("Runtime ZIP is missing " + name)
PY
