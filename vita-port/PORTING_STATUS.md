# ArcadeBlock Vita Port Status

## Source baseline
- Windows/source baseline: ArcadeBlock 1.9.15.
- All fourteen games are embedded in the launcher and also present as editable cartridge modules in the complete source archive.
- The source launcher is committed at `vita-port/source/ArcadeBlock_1.9.15.py`.
- The original Windows source and release are not modified.

## Vita runtime investigation
The most promising existing runtime is Grimiku/RenPy-Vita-8, which supplies a Python 3.11 and pygame_sdl2 port for PlayStation Vita. Its published v0.2.1 PVR runtime is intended to be copied into an already-created Ren'Py Vita app. It is not a standalone Python-to-VPK converter.

The upstream build instructions require a Linux/WSL environment, VitaSDK, a custom CPython 3.11 build, SDL2 configured for Vita PVR, Cython 0.29.37, rsync, OpenSSL 1.1.1, and patched FreeType/Harfbuzz. The upstream all_in_one.bash script itself warns that it may fail. A separate Ren'Py PSVita Distribution Tool creates the VPK container, but it expects a valid Ren'Py game folder and LiveArea assets.

## ArcadeBlock compatibility findings
- ArcadeBlock is a Pygame CE application, not a Ren'Py visual novel.
- It imports pygame, pygame.sndarray, NumPy and tkinter. tkinter is used by desktop-only diagnostics/QA paths and must not be required by the Vita runtime.
- The runtime's pygame_sdl2 is a Pygame compatibility layer, not a guarantee of full pygame-ce API compatibility.
- The audio path uses NumPy array operations and pygame.sndarray. These need a Vita-compatible implementation or a deliberate audio rewrite.
- Vita controls, 960x544 layout, lifecycle, local save paths, memory use, audio, and all 14 games still need a native-device acceptance pass.

## Current build status
No VPK has been produced. The current build container has no VitaSDK, Vita compiler, VPK tools, Docker/Podman, or outbound network access. GitHub write access is now working, and this repository branch is prepared for the port work.

## Safe next engineering steps
1. Build a minimal Ren'Py Vita proof-of-runtime using the published PVR runtime and verify that Python code can launch a pygame_sdl2 surface.
2. Run an API compatibility scan for every game and identify unsupported Pygame calls.
3. Replace desktop-only tkinter diagnostics with a platform guard.
4. Port audio generation away from NumPy/sndarray or compile the required compatible modules.
5. Adapt display scaling, Vita button/touch input, pause/resume, and local saves.
6. Package and test on Vita hardware before calling the VPK release-ready.

Do not label a package as playable until the runtime and all fourteen cartridges have been exercised on Vita hardware.
