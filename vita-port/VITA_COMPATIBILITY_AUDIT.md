# ArcadeBlock 1.9.15 Vita Compatibility and Release Audit

## Scope

Static and host-side audit of the exact 1.9.15 game source, the Vita boot adapter, the small NumPy compatibility module, and the native VPK build pipeline. This record distinguishes automated evidence from physical-device acceptance.

## Game source and API inventory

- The embedded ZIP contains exactly fourteen expected cartridge modules and passes CRC validation.
- Each embedded module compiles.
- The launcher `--check` passes with the existing audio, display, persistence, crash recovery, selector, guides, cartridge regression, and rendering safeguards.
- The source imports only Python standard-library modules plus pygame and NumPy. No network client, account, analytics, or telemetry dependency is present.
- The NumPy shim covers the actual NumPy attributes referenced by the fourteen embedded games: `array`, `ascontiguousarray`, `clip`, `column_stack`, `concatenate`, `cos`, `exp`, `floor`, `int16`, `linspace`, `ones_like`, `pi`, `random.normal`, `sign`, `sin`, `zeros`, and `zeros_like`.
- The only cartridge-specific Vector2 calls are `length_squared`, `length`, and `scale_to_length`, all implemented by the Vita adapter.

## Vita compatibility layer

- `pygame.sndarray` is supplied by the packaged `pygame_sdl2.sndarray` bytecode module.
- Signed 16-bit Pygame mixer initialization is translated to SDL's native little-endian S16 format.
- Raw PCM passed to `pygame.mixer.Sound(buffer=...)` is wrapped as a WAV stream for pygame_sdl2.
- Stereo channel-volume requests are converted to a mean gain because the Vita mixer exposes a single volume level per channel. Per-channel stereo panning is therefore not preserved.
- Rounded rectangles and ellipse argument differences are adapted in Python while fill, circle, line, and ellipse drawing operations remain native SDL primitives.
- Vita controller button events, joystick button events, analog axes, and D-pad hats map to the existing game keyboard contract.
- Analog-stick and D-pad direction state is tracked independently, so releasing one input source cannot cancel another source that is still held.
- The game window is fixed to 960x544. Desktop cursor operations are harmless no-ops.
- Save data is directed to `ux0:data/ArcadeBlock`, with BlockaBlock's existing save location preserved under `ux0:data/Blockablock/saves`.

## Automated validation performed

- ArcadeBlock 1.9.15 launcher `--check`: passed.
- Full deterministic collection stress suite, seed 1990416: passed 193,570 targeted checks and cartridge source compiles.
- Embedded archive: fourteen modules, CRC passed, all fourteen compile.
- Vita NumPy subset contract: passed on host Python using the exact `numpy.py` shipped in the runtime archive.
- Vita runtime adapter contract: tested with a fake pygame_sdl2 surface to cover controller transitions, simultaneous analog and hat directions, fixed display mode, mixer format translation, PCM WAV wrapping, channel volume adaptation, and Vector2 methods.
- Python syntax compilation of the launcher, stress suite, and Vita boot adapter: passed.
- VPK container: ZIP integrity passed; expected `eboot.bin`, SFO, LiveArea assets, runtime archive, fonts, PVR modules, source and license notices are present.
- The executable begins with the Vita SCE header and contains a little-endian 32-bit ARM ELF payload.
- SHA-256 is generated from the final VPK by the build workflow.

## Manual acceptance not completed

No physical PS Vita was available to this build environment. The following cannot be inferred from host-side tests and remain release gates:

- Actual VitaShell installation and LiveArea launch.
- GPU/PVR rendering on the target device.
- Real controller and touchscreen behavior across every game.
- Actual audio playback, long-session stability, suspend/resume, and performance/memory behavior.
- Save persistence after app/device restart and uninstall/reinstall.

A successful native compilation and passing host tests do not prove physical Vita compatibility. Mark hardware acceptance complete only after testing on a real device and recording the device/firmware, results, and any fixes.


## Startup diagnostics follow-up, December 17, 2026

The original shim sent exceptions through the Ren'Py native launcher, which has no Vita console window. The game's generic error dialog attempted Tkinter, a desktop-only dependency absent from the Vita image. As a result, errors caught during app construction could appear as a short splash followed by a silent return to LiveArea.

The updated branch keeps stdout and stderr in ux0:data/ArcadeBlock/boot.log, records startup checkpoints, changes to ux0:app/ABLK00001 before executing the app, and routes handled errors to a Pygame-based Vita panel. This gives a persistent cause when a native or Python failure remains. It does not substitute for checking the resulting log on the actual device.


## Confirmed device startup failure and fix, December 17, 2026

The user's device log reached the Python game entry point successfully. The first fatal exception was `RuntimeError: Could not determine home directory` from `pathlib.Path.home()` inside the fallback expression used by `user_data_dir()`. The XDG variable was already set, but the fallback is evaluated eagerly as a function argument. This occurred before `ArcadeBlockApp._set_display()`; the later `pygame_sdl2.error: Invalid window` came from the error-reporting screen trying to open a second display after startup had already aborted, and is not evidence that normal display initialization was attempted. The Vita-specific storage branch now avoids home-directory lookup entirely and the boot adapter supplies standard home environment fallbacks.


## Follow-up device log, December 17, 2026

The next device log no longer reports the missing-home-directory error. Execution reaches `ArcadeBlockApp.__init__` and fails when the first font is created, with `pygame_sdl2.error: Library not initialized`. The source-level cause was the startup helper's use of `pygame.get_init()`. The bundled pygame_sdl2 package exposes `pygame.init()` and per-subsystem `pygame.display.get_init()` / `pygame.font.get_init()`, but not the Pygame-ce top-level `pygame.get_init()` method. The resulting `AttributeError` was caught by the helper's broad fallback and initialization returned without starting SDL or the font module. The helper now initializes pygame unconditionally, verifies display initialization, initializes and verifies the font subsystem, and surfaces failures immediately. A regression test uses a pygame_sdl2-shaped fake without top-level `get_init()` to exercise this exact API difference.


## Third device startup failure and display diagnosis, December 17, 2026

The latest device log proves the earlier home-directory and pygame initialization failures are no longer the active crash. The game reached `ArcadeBlockApp._set_display()`, where the SDL Vita backend rejected the first native window. Inspection of the exact pygame_sdl2 `display.pyx` implementation shows its `Window` constructor silently ORs `SDL_WINDOW_OPENGL` into every window by default unless the `PYGAME_SDL2_AVOID_GL` environment variable is set. The SDL Vita video driver only supports the OpenGL path when built and configured with its optional PVR GL backend; SDL's own documentation lists these renderers as disabled by default, and an SDL issue specifically records failure to create Vita windows with `SDL_WINDOW_OPENGL`. ArcadeBlock is a software-surface application and does not need GL. The shim now forces `PYGAME_SDL2_AVOID_GL=1` before importing pygame_sdl2 and requests one plain 960x544 window. It no longer retries a second native window after failure, because the Vita backend supports only one window and an unsuccessful native create may leave partially established driver state. Host regression coverage now asserts this environment, flags, and one-attempt behavior.


## Software display surface follow-up

Inspection of the pinned VitaSDK SDL2 build showed that its Vita video backend leaves the software framebuffer callbacks disabled, while pygame_sdl2 calls `SDL_GetWindowSurface()` when no OpenGL context is used. To prevent the no-OpenGL fix from merely moving the failure to surface creation, the native build now rebuilds the exact SDL 2.32.8 VitaSDK package with the Vita framebuffer callbacks enabled. The native GXM renderer remains available. The framebuffer allocation path also checks for failed GPU-memory allocation and releases a memblock if address lookup fails. This patch is source- and build-validated; physical display behavior still needs Vita hardware confirmation.


## Native build verification, December 17, 2026

GitHub Actions build #60 passed from commit `856fcf2df747c077dbc6ebe21af1186ccf4fb7e7`. The job compiled all port Python files, passed Ruff's undefined-name scan, passed the storage and pygame_sdl2 initialization regression tests, passed the runtime adapter and NumPy compatibility tests, passed all fourteen launcher cartridge checks, and completed 193,570 deterministic stress checks.

The native build verified the SDL 2.32.8 source archive checksum, compiled both patched Vita display files (`SDL_vitavideo.c` and `SDL_vitaframebuffer.c`), linked and installed `libSDL2.a`, linked `eboot.elf`, created the native `eboot.bin`, and passed VPK integrity and required-file validation. The artifact extracted and independently passed its SHA-256 check, ZIP CRC validation, 370-entry duplicate-path check, SFO/title-ID check, SELF header and embedded ELF checks, and required runtime/source/font/module checks.

Physical PS Vita launch and gameplay remain unverified. Keep hardware acceptance open until the user confirms the new package starts on the device.


## 0–1 FPS diagnosis and GXM rendering path, December 18, 2026

The previous bootable build had enabled SDL's direct Vita window-framebuffer callbacks. The upstream SDL2 Vita driver itself keeps these disabled and comments that they cause high-framerate problems. The callbacks expose a CDRAM screen buffer directly to software rendering, so ArcadeBlock's CPU-drawn full-frame content was being written into a graphics-memory display surface.

The next build restores the upstream disabled state and forces the SDL native `VITA gxm` accelerated renderer for SDL's window-texture framebuffer route. That route keeps the Pygame surface in normal memory, uploads it as a texture and uses GXM for the final presentation. A reusable pygame_sdl2 streaming-texture presenter now bypasses ArcadeBlock's CPU scale and extra full-screen blit. The boot shim logs the active renderer and refuses any non-GXM fallback. The game loop also logs periodic `[VITA PERF GAME]` measurements for total frame time and presentation time, while the launcher logs event and draw/present time.

Host tests cover renderer selection and fallback rejection. Build #82 completed successfully from commit `7872b0d76c50ddc974f38bb664132b4199b1d502`, including the native GXM build, VPK integrity checks, and SHA-256 generation. The subsequent release cleanup found and removed a duplicate clock-profile override, and build #83 is validating the corrected minimum-clock behavior. Neither CI build provides physical-device FPS measurements; retain the hardware performance acceptance step until the corrected VPK is run on a real console.


## December 18, 2026: DMA upload and Vita bus clocks

The GXM presenter now uses Vita DMA for large contiguous Pygame surfaces. Before DMA reads cached source pixels, it calls `sceCompatCache(SCE_COMPAT_CACHE_WRITEBACK, ...)`; it then uses `sceDmacMemcpy` into the locked GXM streaming texture. This is restricted to frames at least 64 KiB (65,536 bytes) with contiguous source rows and matching source/texture pitches. If cache writeback or DMA fails, if pitches differ, or if the frame is smaller, the presenter falls back to SDL's original `SDL_UpdateTexture` path. DMA success is any non-negative SDK return.

The corrected native launcher applies minimum clock floors of CPU 444 MHz, GPU 222 MHz, BUS 222 MHz, and GPU crossbar 166 MHz. It only raises clocks below these floors, preserving higher settings selected by the user. Actual values are placed in the environment and written to `ux0:data/ArcadeBlock/boot.log`. These are public Vita user-mode clock controls. No kernel overclock or custom power plugin is required.

The DMA motivation is supported by independent Vita GXM work: Turbo GreenVita reports its old CPU copy from uncached CDRAM taking about 20.5 ms for a 720p NV12 frame, reduced to about 1.06 ms using DMA. Those measurements belong to that project and are not an ArcadeBlock benchmark. ArcadeBlock still requires on-device measurement. Its per-game log reports frame and presentation time; compare those with the logged clock rates. A future optimisation candidate is triple streaming textures with per-texture GXM scene tracking, but it is intentionally deferred until actual ArcadeBlock timings show texture-reuse stalls.


## December 18, 2026: Streaming texture synchronization regression

A source comparison against the exact upstream SDL 2.32.8 Vita GXM implementation found that the prior local patch had expanded the texture-lock completion wait from render-target textures to all streaming textures. SDL's upstream lock path only calls `sceGxmFinish` for render-target textures. Its streaming texture lock returns the underlying GXM texture data pointer without a full-context completion wait, and its unlock implementation explicitly notes that no update is needed and lock/unlock improves framerate. Since ArcadeBlock uploads its full software frame through a streaming texture every frame, the local extra wait serialized the CPU against the GPU on every presentation. The patch now retains the render-target-only wait and removes the streaming wait. CI verifies the exact generated lock replacement. This is the strongest source-level performance regression identified so far, but a real Vita FPS result is still required to establish the effect and identify any remaining CPU-side bottleneck.
