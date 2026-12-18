# ArcadeBlock Vita Release Readiness

## Current state

The Vita port is a hardware-validation candidate, not yet a publicly certified release.

- Product baseline: ArcadeBlock 1.9.15.
- Active branch: `arcadeblock-vita-port`.
- Vita title ID: `ABLK00001`.
- Native resolution: 960x544.
- Included games: all fourteen cartridges.
- Build #86 is invalid and must not be used. It crashed on the physical Vita because its generated GXM presenter locked the persistent source surface twice and unlocked it once.
- Build #91 completed successfully in GitHub Actions run `50251249437`. The source fix balances source-surface and streaming-texture locks, uses `try/finally` for both, and the dedicated presenter regression test passed as part of the successful build workflow. The new VPK passes package integrity and checksum verification. It is the current install candidate, pending physical Vita acceptance.

## Release gates

### Automated build and source checks

CI covers Python compilation, Ruff undefined-name checks, NumPy compatibility, Vita runtime adapter behavior, storage initialization, presenter surface/texture lock-balance regression, launcher QA for all fourteen cartridges, deterministic stress checks, native VitaSDK compilation, and VPK integrity.

Build #91 completed successfully, compiled all fourteen cartridge sources, passed the integrated launcher QA and deterministic collection stress suite, built the native SELF executable, and passed VPK archive and checksum verification. The dedicated GXM presenter lock-balance regression test also passed.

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


## Build #91 candidate

- GitHub Actions run: `50251249437` (successful).
- Code commit: `aa0e4c3acc2b2f7080b8ca9d64b19bac75c8806a`.
- Artifact ID: `17205419702`.
- VPK SHA-256: `f183e503c62ff7b68092407436018a6d62a01ffe39133e59d3f6efb8a3a7622b`.
- The archived VPK passes ZIP integrity checks and its embedded checksum matches an independent calculation.
- Build #91 replaces Build #86 as the current install candidate. Physical-device launch, repeat-frame redraw, gameplay, performance, and long-session validation are still required. CI success is not a hardware test.


## December 18, 2026: idle-render and branding candidate

The latest code candidate skips all rendering and GXM presentation on idle static launcher pages while continuing input polling. It also uses a taller consistent wordmark and one shared 4x4 tile mark for the Vita bubble and LiveArea images. A new regression test covers these changes.

The device report still indicates a one-core bottleneck at 0-1 FPS after Build #91. The new changes specifically reduce idle menu work. Active cartridge performance is not yet resolved by this pass and must be measured separately using the existing per-stage presenter and game timing logs. The latest native package candidate must pass automated checks and physical Vita testing before it can be marked hardware-validated.


## December 18, 2026: triple-texture GXM presenter candidate

The next performance candidate adds three rotating GXM streaming textures and per-renderer scene tracking. A linker-wrapped `sceGxmEndScene` hook captures the GXM context that submitted the latest scene. Before a slot is reused, the presenter finishes the renderer context and clears the three completed scene markers. This avoids overwriting the single texture used by the prior build while the GPU may still be sampling it, and avoids redundant context fences after a global finish.

The presenter keeps the DMA upload and CPU fallback. Static menu pages keep the last submitted framebuffer displayed and skip all rendering while idle, with an unconditional first draw. Vita icon and LiveArea assets share one uniform 4x4 colored block mark, and the in-game wordmark uses the taller condensed font.

Build #117 is the current automated native build attempt. Do not mark the candidate hardware-validated until installation, repeated redraw, and active gameplay are measured on the Vita. The 0-1 FPS report remains unresolved until real device timing confirms the result.


## Final cleanup candidate: Build #112

- Regressions covered in CI: GXM lock balance, triple-texture scene tracking, embedded build-patch Python syntax, static-menu idle behavior, shared bubble/LiveArea logo layout, runtime adapters, persistence, and all fourteen cartridge sources.
- Source QA and deterministic collection stress checks passed in Build #109 before its embedded build-script quoting failure. The quote fix and parser guard are included in Build #112.
- The native VPK must pass Cython compilation, cross-linking, packaging, archive integrity, and checksum generation before it is considered a build candidate.
- Physical PS Vita testing is still required. The Build #91 log reported 0.9 to 1.1 FPS, with approximately 889 to 970 ms in title draw/present. No claim of normal FPS is made until the new package is measured on the device.


## Build #115: final status-timer correction

A final source correction tracks uncapped real elapsed time separately from the capped animation delta. Status messages now expire in real time, preventing an audio warning from keeping the menu in its expensive redraw path for an extended period when frame times are already slow. The rendering regression test checks that distinction.

Build #115 includes this correction together with the DMA presenter, triple GXM texture rotation, static-menu zero-render path, and updated LiveArea/logo assets. Automated native build and package verification are still pending. Physical Vita testing remains necessary to confirm normal gameplay FPS.


## Build #117: status-banner and idle-menu correction

Status messages no longer force a continuous full-screen redraw. The launcher counts their duration using real elapsed time, keeps the currently displayed framebuffer visible, and redraws once to remove a message after it expires. Animation time remains separately capped for stable movement. The new regression test covers this behavior.

Build #118 is the current automated package attempt. It contains the complete rendering/branding changes and must pass native build, archive, and checksum checks. Physical PS Vita validation remains the only way to certify the actual frame rate.


Build #117 was superseded to remove one stale assertion in the status-banner regression test. The timer and renderer implementation did not change. Build #118 is the current CI candidate.


## Build #118 successful native package

- Workflow run: `50263390491`, conclusion: success.
- Build commit: `85f61f10baf251a92e2e47399169f4249c48c80b`.
- Artifact ID: `17212569313`.
- VPK SHA-256: `4c976a205536df935e32353851846abd8a7d06d86a21c5c5f64c215fbb3414b4`.
- VPK archive integrity: passed.
- Embedded 14-game archive integrity: passed.
- Checksum sidecar: matches independent SHA-256 calculation.
- Native executable and package upload: successful.
- Regression suite: passed, including presenter lock balance, GXM triple-buffer scene tracking, idle-menu/status timer, branding assets, storage/runtime, all 14 cartridge source checks, and deterministic stress suite.

The current candidate is Build #118. CI success verifies compilation and package integrity, not the physical device's achieved FPS. Install and measure title idle behavior plus active-game FPS on the Vita before claiming the 0-1 FPS issue is conclusively solved.
