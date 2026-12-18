# ArcadeBlock Vita Release Readiness

## Current state

The Vita port is a hardware-validation candidate, not yet a publicly certified release.

- Product baseline: ArcadeBlock 1.9.15.
- Active branch: `arcadeblock-vita-port`.
- Vita title ID: `ABLK00001`.
- Native resolution: 960x544.
- Included games: all fourteen cartridges.
- Build #86 passed CI and package-integrity checks but crashed on the physical Vita because its generated GXM presenter locked the persistent source surface twice and unlocked it once. Do not use Build #86.
- The source fix now balances both the source-surface and streaming-texture locks, uses `try/finally` for both, and adds a dedicated CI regression check. The replacement VPK must pass Build #87 and repeated-frame hardware launch checks before becoming the new candidate.

## Release gates

### Automated build and source checks

CI covers Python compilation, Ruff undefined-name checks, NumPy compatibility, Vita runtime adapter behavior, storage initialization, presenter surface/texture lock-balance regression, launcher QA for all fourteen cartridges, deterministic stress checks, native VitaSDK compilation, and VPK integrity.

Build #82 completed 193,570 deterministic stress checks, compiled all fourteen cartridge sources, passed the launcher and adapter checks, built the native SELF executable, and passed the VPK archive and checksum checks.

### Physical Vita acceptance

Still required. On a real console, verify:

- VitaShell installation and LiveArea launch.
- At least 100 consecutive title-screen frames with no locked-surface errors.
- Title to selector, selector navigation, launch a cartridge, return to title, and reopen the app.
- Display, icon, background, and startup screen.
- Cross, Circle, Square, Triangle, D-pad, analog stick, L/R, Start, Select, and touchscreen.
- Launch, play, pause, back, restart, and game-over flows in all fourteen games.
- Music, sound effects, repeated playback, and audio recovery.
- Save persistence after app close and device restart.
- Suspend/resume, low-storage behavior, long-session stability, memory use, and heat.

Do not claim measured FPS or hardware stability from CI. The GXM and DMA path still needs real-device measurements. The app logs renderer, clock, game-frame, and presentation timing to `ux0:data/ArcadeBlock/boot.log`.

### Public redistribution and notices

Before public binary distribution, confirm redistribution permission for the PVR runtime modules bundled from the Ren'Py Vita 8 v0.2.1 PVR package. The PVR_PSP2 upstream repository does not show a standalone license file in its repository root, so its binary redistribution terms are not established by this repository alone.

Complete a dependency-by-dependency notice review for the statically linked VitaSDK libraries and the bundled runtime. The current VPK includes notices for Ren'Py Vita, pygame_sdl2 (Zlib and LGPL-2.1), CPython for Vita, and DejaVu fonts. Do not infer that this is a complete notice set for every linked dependency.

The original ArcadeBlock game code and assets have no project-wide license file in this branch. Select and publish an explicit license or usage policy before inviting source reuse. A public download of a binary can be offered under a separate distribution policy, provided all third-party redistribution rights are confirmed.

## Performance implementation notes

- The Vita window uses the native SDL GXM renderer and a reusable streaming texture presenter.
- Large, tightly packed uploads use cache writeback and Vita DMA at a threshold of 65,536 bytes; unsupported layouts and DMA failures fall back to SDL_UpdateTexture.
- The GXM lock path waits for GPU completion only when the texture is a render target, matching SDL's upstream Vita behavior. Normal streaming frame uploads do not force a whole-context GPU wait. DMA is used only for aligned, contiguous frames at least 65,536 bytes; other layouts fall back to SDL_UpdateTexture.
- Clock settings are minimum floors, not forced caps: CPU 444 MHz, GPU 222 MHz, BUS 222 MHz, and GPU XBAR 166 MHz. Higher values already selected by the user are preserved.


## Streaming upload stall correction

The previous VPK included a local GXM change that waited for the whole GPU context before every streaming texture upload. The build source now keeps that wait only for render-target textures, matching upstream SDL 2.32.8. The next build must pass the new regression guard before its VPK can replace the prior package. Physical FPS measurement remains open.
