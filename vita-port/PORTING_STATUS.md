# ArcadeBlock Vita Port Status

## Current candidate

- Product baseline: ArcadeBlock 1.9.15.
- Target: PlayStation Vita homebrew VPK.
- Active branch: `arcadeblock-vita-port`.
- App title ID: `ABLK00001`.
- Native display: 960x544, with the original 1280x720 logical canvas scaled by the launcher.
- All fourteen game cartridges remain embedded in the original launcher.
- The Windows/source release remains unchanged.

## Current implementation

The port uses the Grimiku Ren'Py Vita 8 CPython 3.11 and pygame_sdl2 runtime as a native Vita application host. ArcadeBlock remains a Python/Pygame game collection. The Vita layer supplies the compatibility pieces needed by the existing games.

- Bundled minimal NumPy-compatible array implementation for the exact operations used by ArcadeBlock.
- Bundled `pygame_sdl2.sndarray` module for generated PCM.
- Pygame surface, draw, Vector2, mixer, font, and controller compatibility adapters.
- Controller buttons and analog directions are translated into the keyboard events already used by the games.
- Analog-stick and D-pad state is tracked independently, so releasing one input source cannot cancel a direction still held by the other.
- Touch input is exposed through SDL's mouse event compatibility.
- Local save paths are directed to Vita user storage.
- The VPK includes the Vita SELF executable, Python runtime archive, PVR modules, fonts, LiveArea assets, application source, and third-party notices.

## Automated release gates

The build workflow runs:

1. NumPy subset contract tests.
2. Vita runtime adapter tests using a fake pygame_sdl2 surface, including overlapping analog-stick and D-pad input, button release, 960x544 display setup, audio format conversion, raw PCM WAV wrapping, channel volume adaptation, and Vector2 operations.
3. ArcadeBlock's integrated launcher `--check`.
4. The deterministic full-collection stress suite.
5. The native VitaSDK / CPython / SDL / PVR build.
6. VPK ZIP integrity and required-file checks plus SHA-256 generation.

The desktop regression suite covers all fourteen game sources and the MergeABlock physics/rendering stress path. A passing desktop suite is not a substitute for Vita hardware acceptance.

## Hardware acceptance still required

No physical Vita is available to this build environment. Do not describe the package as physically device-tested until the following are completed on hardware:

- Install from VitaShell and launch from LiveArea.
- Confirm the title, icon, background, and startup screen render correctly.
- Exercise Cross, Circle, Square, Triangle, D-pad, analog stick, L/R shoulders, Start, Select, and touchscreen.
- Launch and play every one of the fourteen games, including pause, back, restart, and game-over flows.
- Check music, sound effects, mixer startup recovery, and repeated audio playback.
- Confirm saves survive an app close and device restart, including BlockaBlock's legacy save path.
- Test suspend/resume, low-storage behavior, and a long session for crashes, memory growth, and heat.
- Test uninstall/reinstall without damaging the user's saved data.

## Release status

The native build and host-side regression checks are automated. Physical Vita acceptance remains outstanding, so this is a hardened public-release candidate, not a claim of fully hardware-certified release readiness.


## December 17, 2026 startup and LiveArea revision

- Added persistent ux0:data/ArcadeBlock/boot.log capture for the native Python startup path, including import failures and uncaught tracebacks.
- The adapter now sets the app directory as the working directory before starting the game, removing dependence on the Vita process launch directory.
- Added a Vita-native error panel. Startup and handled runtime errors no longer rely on desktop Tk dialogs.
- Replaced the previous framed icon and floating-block artwork with full-bleed, restrained block-grid artwork. Removed the LiveArea tagline; the app icon uses the full tile mark without a small monogram.
- Automated checks cover the source and adapter. The error-panel and rendering changes still require confirmation on physical Vita hardware.


## December 17, 2026 Vita home-directory correction

The device startup log confirmed that `user_data_dir()` failed before the app created its display. The default argument to `os.environ.get("XDG_DATA_HOME", Path.home() / ...)` evaluated `Path.home()` even though XDG_DATA_HOME was set, and Vita has no configured Unix home. The Vita branch now selects the writable `ux0:data` root without calling Path.home(), the boot adapter supplies HOME/USERPROFILE fallbacks for libraries, and a regression test exercises the storage function with HOME removed and Path.home() forced to fail.


## December 17, 2026 Vita pygame_sdl2 initialization correction

The latest device log shows that storage initialization now succeeds and execution reaches font creation. The first fatal issue was that the shared startup helper called `pygame.get_init()`, an API not exposed at the top level by the bundled pygame_sdl2 compatibility package. That raised an exception before `pygame.init()` ran. The helper swallowed it and continued to the audio fallback, leaving the SDL and font subsystems uninitialized. The startup helper now calls the idempotent `pygame.init()` directly, explicitly initializes and verifies the display and font subsystems, and reports initialization failures instead of hiding them. The regression suite now simulates the pygame_sdl2 API without a top-level `get_init()` and checks that display and font initialization still occurs.


## December 17, 2026 Vita display-window correction

The next device log shows that Pygame initialization now reaches `ArcadeBlockApp._set_display()`, but SDL window creation fails with `pygame_sdl2.error: Invalid window`. The upstream pygame_sdl2 `Window` constructor adds `SDL_WINDOW_OPENGL` by default even when the caller does not request it, unless `PYGAME_SDL2_AVOID_GL=1` is set. SDL's Vita backend does not support this default OpenGL path unless the optional PVR GL configuration is enabled. ArcadeBlock uses software Pygame surfaces, so the Vita shim now sets `PYGAME_SDL2_AVOID_GL=1` before importing pygame_sdl2 and creates one 960x544 native software window without an unnecessary fullscreen/OpenGL request. The old fallback tried to create a second window after the first failed, which could also conflict with the Vita backend's one-window limit; it has been removed. The runtime adapter test now verifies the no-GL environment, fixed software-window flags, and single-attempt error behavior.

This diagnosis is supported by the upstream pygame_sdl2 display implementation, the SDL Vita driver implementation, and SDL's documented limitations for OpenGL windows on Vita. Physical-device launch still needs confirmation.


The Vita window wrapper now makes exactly one native window-creation attempt. When SDL rejects it, the error is preserved in the boot log and the shim skips an immediate second window creation for the diagnostic panel, avoiding the Vita driver's single-window state hazard.


The software-window path also needs SDL's Vita framebuffer fallback enabled. VitaSDK's packaged SDL2 disables the `CreateWindowFramebuffer`, `UpdateWindowFramebuffer`, and `DestroyWindowFramebuffer` callbacks, but pygame_sdl2 uses `SDL_GetWindowSurface()` when it runs without OpenGL. The native build now rebuilds the exact VitaSDK SDL2 release with those callbacks enabled, retains the native GXM renderer, verifies the source archive checksum, and adds a null-allocation guard to prevent an out-of-memory framebuffer from being dereferenced.


## December 17, 2026 native Vita build #60

GitHub Actions run #60 completed successfully from source commit `856fcf2df747c077dbc6ebe21af1186ccf4fb7e7`. The expanded host checks passed: whole-port Python compilation, Ruff undefined-name checks, NumPy compatibility, Vita runtime adapter, storage and pygame_sdl2 initialization regressions, launcher QA for all fourteen embedded games, and the deterministic collection stress suite with 193,570 targeted checks.

The native build downloaded and checksum-verified SDL 2.32.8, compiled the patched Vita video and framebuffer sources, linked and installed the rebuilt `libSDL2.a`, built the Ren'Py Vita executable, created the Vita SELF `eboot.bin`, and passed final VPK integrity and required-file checks. The resulting build artifact is the first package in this line to include both the no-OpenGL software-window path and the rebuilt SDL software-framebuffer support.

This verifies the native build and package, not physical hardware behavior. The user still needs one device launch confirmation before the hardware acceptance checklist can be marked complete.


## December 18, 2026: Vita 0–1 FPS rendering correction

The first bootable package used the SDL2 Vita direct window-framebuffer callbacks. Upstream SDL's Vita video source explicitly leaves these disabled due to high-framerate problems. The direct path exposes a CDRAM display buffer as the Pygame drawing surface, which is a poor match for ArcadeBlock's CPU-rendered full-frame surfaces.

The build has been corrected to keep those callbacks disabled and force SDL's native accelerated `VITA gxm` renderer for the SDL window-texture path. If GXM is unavailable, the launcher now fails with the selected renderer in `ux0:data/ArcadeBlock/boot.log` instead of silently accepting the slow software route. The pygame_sdl2 build adds a reusable streaming texture presenter that uploads the original Pygame surface and lets GXM scale it to the 960x544 display, bypassing the extra CPU scale and window-surface blit. The launcher and embedded game bridge record periodic frame, event, draw/present and total game frame timings to help isolate any remaining hardware-specific bottleneck.

Host regression coverage now checks the GXM environment settings and verifies that the slow software renderer is rejected while `VITA gxm` is accepted. This native renderer/presenter patch still needs a fresh Vita build and physical-device performance confirmation.


## December 18, 2026: DMA upload and Vita bus clocks

The GXM presenter now uses Vita DMA for large contiguous Pygame surfaces. Before DMA reads cached source pixels, it calls `sceCompatCache(SCE_COMPAT_CACHE_WRITEBACK, ...)`; it then uses `sceDmacMemcpy` into the locked GXM streaming texture. This is restricted to frames at least 64 KiB (65,536 bytes) with contiguous source rows and matching source/texture pitches. If cache writeback or DMA fails, if pitches differ, or if the frame is smaller, the presenter falls back to SDL's original `SDL_UpdateTexture` path. DMA success is any non-negative SDK return.

The native launcher applies minimum clock floors of CPU 444 MHz, GPU 222 MHz, BUS 222 MHz, and GPU crossbar 166 MHz. It only raises a clock when it is below the floor, preserving higher values already selected by the user. Actual values are placed in the environment and written to `ux0:data/ArcadeBlock/boot.log`. These are public Vita user-mode clock controls. No kernel overclock or custom power plugin is required.

The DMA motivation is supported by independent Vita GXM work: Turbo GreenVita reports its old CPU copy from uncached CDRAM taking about 20.5 ms for a 720p NV12 frame, reduced to about 1.06 ms using DMA. Those measurements belong to that project and are not an ArcadeBlock benchmark. ArcadeBlock still requires on-device measurement. Its per-game log reports frame and presentation time; compare those with the logged clock rates. A future optimisation candidate is triple streaming textures with per-texture GXM scene tracking, but it is intentionally deferred until actual ArcadeBlock timings show texture-reuse stalls.


### Embedded game render sizes

The embedded source bundle was inspected from the last successful VPK. Several games request a 1920x1080 software surface (including FluxABlock, MatchABlock, MirrorBlock, PopABlock, RiskyBlock, SlideABlock and StackABlock); others use 1280x720 or 1066x600. Those sizes are preserved in the DMA build so each game's original coordinate and save-state geometry remains intact. The direct presenter scales on the GXM GPU and the upload now uses DMA where the layout allows it.


## December 18, 2026: Remove per-frame GXM streaming upload stall

The first DMA presenter revision added `sceGxmFinish(data->gxm_context)` for every streaming texture lock. That is a full-context GPU completion wait on every presented game frame. Upstream SDL's Vita renderer only waits in this lock path for render-target textures; its streaming lock returns the texture backing memory directly, and its unlock path specifically avoids extra upload work. The custom streaming presenter now follows that behavior: it retains the render-target safety wait but does not force the entire GPU queue to finish before each ordinary streaming upload. This removes an unnecessary CPU/GPU serialization point while preserving the original SDL fallback behavior. CI now inspects the exact lock replacement and fails if a streaming-texture finish is reintroduced.

This is a code-level performance correction, not a measured on-device FPS claim. The VPK built before this correction still contains the extra wait. A new native build is required, followed by physical Vita timing validation.


## December 18, 2026: Fix startup crash from unbalanced GXM presenter locks

The Build #86 device log identified a fatal redraw error: `pygame_sdl2.error: Surfaces must not be locked during blit`, raised on the next title-screen frame while blitting the background. Inspection of the generated `present_surface` method found two successful `SDL_LockSurface(source.surface)` calls followed by only one `SDL_UnlockSurface(source.surface)`. The persistent 960x544 Pygame framebuffer therefore retained a positive SDL lock count after its first presentation and crashed on the next redraw.

The presenter now acquires the source surface lock exactly once and places all work after acquisition inside its matching `try/finally`, guaranteeing one unlock on successful and exceptional paths. The streaming texture lock now has its own `try/finally` and is always released even if cache or DMA work raises.

Build-time guards reject any generated presenter that has more or fewer than one source-surface lock/unlock or one streaming-texture lock/unlock, or whose release is not protected by a matching `finally`. A dedicated `test_vita_presenter_patch.py` regression is part of CI. The next VPK must pass this native build and then be checked on the Vita for repeated frame redraw, title-to-selector navigation, cartridge launch, return to title, and reopen stability. The Build #86 package should not be used because it contains the unbalanced lock bug.


## December 18, 2026: Build #91 lock-balance fix packaged successfully

GitHub Actions run #91 (run ID `50251249437`) completed successfully from code commit `aa0e4c3acc2b2f7080b8ca9d64b19bac75c8806a` on `arcadeblock-vita-port`. The workflow ran the presenter lock-balance regression test before the native build. The full ArcadeBlock QA, all fourteen cartridge source checks, deterministic collection stress suite, native Vita build, and final VPK integrity checks passed.

The generated package is `ArcadeBlock_Vita.vpk`, artifact ID `17205419702`. Its SHA-256 is `f183e503c62ff7b68092407436018a6d62a01ffe39133e59d3f6efb8a3a7622b`. The downloaded artifact archive and the VPK itself both pass ZIP integrity checks, and the embedded build checksum matches an independent calculation.

Build #91 replaces Build #86 as the current install candidate. Build #86 remains invalid and must not be used. Build #91 has not yet been confirmed on physical Vita hardware. In particular, repeat-frame redraw, title/selector navigation, cartridge launch and return, FPS, long-session stability, and device-specific behavior remain open until tested on the console.


## December 18, 2026: Vita idle-render and branding pass

A device report after Build #91 still showed 0-1 FPS with one CPU core near full utilization and the remaining cores mostly idle. This indicates a serial bottleneck, but the CPU counters alone do not identify whether the time is spent in Python drawing, texture upload, cache maintenance, DMA, or GXM presentation. The presenter already emits per-stage timing for those operations, and game presentation timing is written separately.

The Vita launcher polls static title, selector, settings, and help pages at 30 Hz but leaves the last submitted framebuffer on the display while the screen is unchanged. It performs no GXM present, software redraw, source-surface lock, cache flush, or DMA upload on idle ticks. The first frame always draws, and any input event or active status message triggers a normal redraw and texture upload. Embedded game rendering remains separate from this idle-menu optimization.

The title wordmark uses a taller DejaVu Sans bold face with a consistent cyan/white treatment. The home-screen bubble icon and LiveArea images now share one uniform 4x4 arrangement of same-sized colored blocks. The build regression test generates and checks all four image assets and validates the idle-render behavior.

This is a menu-side rendering optimization and brand consistency pass. It is not a claim that the 0-1 FPS issue is fixed inside active cartridges. The latest native candidate must pass CI and then be checked on physical hardware.


## December 18, 2026: Rotate GXM upload textures to overlap CPU and GPU work

The 0-1 FPS report and single saturated CPU core show that work is concentrated on the main rendering path. The earlier presenter reused one GXM streaming texture every frame. That makes every CPU/DMA upload target the same allocation that the GPU may still be sampling.

The native presenter now allocates three streaming textures and rotates uploads between them. The build wraps SDL's `sceGxmEndScene` call to capture the GXM context that submitted the display scene. Before a texture slot is reused, the presenter calls `sceGxmFinish` on the recorded renderer context. Since the window renderer uses one GXM context, a finish retires all its submitted scenes; the code therefore clears all three slot markers after that fence. The other texture slots can remain in flight between fences, allowing CPU upload and GPU rendering to overlap.

The existing DMA path, source cache writeback, safe source and texture lock release, and CPU-upload fallback are retained. The idle launcher now leaves its last submitted framebuffer on display without any repeated GXM presents. It always performs the first full draw before it can enter the idle-skip path.

The triple-texture and scene-capture changes are guarded by `test_vita_triple_buffer_patch.py`. The first idle frame, zero-render static-menu polling, shared 4x4 LiveArea/bubble logo, and taller wordmark are covered by `test_vita_render_optimizations.py`. Build #118 is the current native build attempt. This is a pipeline optimization, not an on-device FPS claim. Active gameplay performance still requires measuring a real cartridge on the Vita.


## December 18, 2026: final performance and release cleanup candidate

Build #112 contains the corrected Cython scene-hook quoting and a new regression test that compiles the embedded build-patch Python before native compilation. The previous Build #109 reached source QA successfully but stopped before compilation because the Cython C snippet prematurely terminated its Python string. That quoting has been fixed on the current branch.

The full regression sequence passed in Build #109 before the script-level failure: presenter lock balance, GXM triple-buffer checks, LiveArea assets, NumPy/runtime/storage tests, all fourteen game-source QA, and deterministic stress tests. Build #112 is the first native build attempt after the embedded-script parser test was added.

Performance changes carried into Build #112:
- DMA upload remains the primary path for aligned 32-bit surfaces, with an SDL CPU-upload fallback for unsupported layouts.
- Three GXM streaming textures rotate across frames. The GXM context is captured at EndScene and fenced before the ring is reused.
- Static launcher pages draw once, then skip all rendering while idle. Input polling continues.
- The title logo and home-screen/LiveArea block mark share the new consistent branding.

No hardware FPS figure is claimed. The supplied device log measured approximately 0.9 to 1.1 FPS and 889 to 970 ms in the combined title draw/present path on Build #91. Build #112 must first build successfully, then its actual frame timing must be measured on the Vita before normal gameplay FPS can be declared achieved.


## December 18, 2026: correct slow-frame status timer accounting

The Build #91 title log showed 0.9 to 1.1 draw/present frames per second, with event processing under 1 ms. The launcher used a capped 50 ms animation delta for the status-message timer. When a frame itself took close to one second, the status timer therefore advanced by only 50 ms per real second and kept forcing redraws long after the message should have expired.

The main loop now tracks both values separately: the animation delta remains capped at 50 ms, while status-message expiry uses the actual elapsed frame time. This allows the zero-render idle-menu path to engage after the message has genuinely expired. A regression test requires both the capped animation delta and the real elapsed timer delta. This is a targeted fix for the exact slow title-screen path in the supplied device log.

Build #115 is the current native package attempt. The triple-texture GXM presenter, DMA upload, idle-menu skip, real-time status timer, and branding changes are all included. Do not claim a normal gameplay FPS until the built VPK has been installed and measured on the Vita.


## December 18, 2026: keep static status banners on the submitted frame

The slow title draw was also being retriggered by a visible status banner. Even though the banner text itself does not change, the main loop used the remaining status duration as a reason to redraw every frame. This could keep the 0-1 FPS path active while an audio warning remained visible.

The launcher now decrements status duration with real elapsed time in the main loop, preserves the existing framebuffer while the banner remains visible, and redraws only once when the banner expires so it disappears. The animation delta remains capped at 50 ms. Regression coverage requires the real-time timer and the one-redraw expiry path, and rejects decrementing the status timer using the capped animation delta.

Build #118 is the current automated native build attempt. It includes the static menu idle skip, status-banner behavior, DMA presenter, triple-texture GXM rotation, and updated branding.


The Build #117 attempt was superseded after its new regression test retained one stale assertion from the previous status-timer condition. The implementation was unchanged; the assertion now checks the new one-time status-expiry redraw condition. Build #118 is the current native attempt.


## December 18, 2026: Build #118 completed

- GitHub Actions run: `50263390491`, successful.
- Build commit: `85f61f10baf251a92e2e47399169f4249c48c80b`.
- Artifact ID: `17212569313`.
- VPK size: 24,255,917 bytes.
- VPK SHA-256: `4c976a205536df935e32353851846abd8a7d06d86a21c5c5f64c215fbb3414b4`.
- Artifact ZIP integrity passed. VPK ZIP integrity passed. The embedded game archive contains and validates all 14 game source files. The checksum sidecar matches an independent calculation.
- Build #118 includes the DMA presenter, three rotating GXM textures with completion tracking, zero-render idle menus, real-time status expiry with a one-time removal redraw, the updated taller wordmark, and matching uniform 4x4 bubble/LiveArea logo.
- The CI run passed the rendering, presenter lock-balance, triple-buffer, runtime/storage, all 14 game-source, and deterministic stress regressions.

Build #118 is the latest automated install candidate. It has not been tested on physical Vita hardware. The previous 0-1 FPS report was measured on the title screen before the real-time status timer and no-render idle changes. The next acceptance test is to install Build #118, leave the title untouched for several seconds, navigate the selector, launch a game, play for at least one minute, and then inspect `ux0:data/ArcadeBlock/boot.log` for `[VITA PERF GAME]` and `[VITA PERF PRESENT]` measurements. Do not mark normal gameplay FPS as hardware-confirmed until this is done.
