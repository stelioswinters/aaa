# ArcadeBlock for PlayStation Vita

ArcadeBlock 1.9.15 is a native PS Vita homebrew port of the fourteen-game ArcadeBlock collection.

## Install

1. Transfer `ArcadeBlock_Vita.vpk` to the Vita.
2. Open it in VitaShell and install it.
3. Launch ArcadeBlock from the LiveArea bubble.

The Vita must already be configured to run homebrew applications.

## Controls

| Vita input | ArcadeBlock action |
|---|---|
| Cross | Confirm / select |
| Circle | Back / pause |
| Square | Action / drop |
| Triangle | Secondary action |
| D-pad / left analog stick | Move / navigate |
| L shoulder | Alternate hold / secondary action |
| R shoulder | Game-specific action |
| Start | Pause shortcut |
| Select | Secondary menu shortcut |
| Touchscreen | Mouse-style menus and in-game interaction |

Individual games may use different subsets of the shared controls. The original on-screen guides remain available.

If startup fails, the Vita build keeps a diagnostic log at `ux0:data/ArcadeBlock/boot.log`; handled game errors are also saved as `last_error.log`. The launcher now shows a readable error panel instead of silently closing when a Python startup error is caught.

## Data and privacy

Most saves and settings are stored locally under `ux0:data/ArcadeBlock`. BlockaBlock preserves its established save location at `ux0:data/Blockablock/saves`. The app has no account system, online requirement, network client, or telemetry.

## Developer build

The native build is automated by `.github/workflows/arcadeblock-vita.yml` on the `arcadeblock-vita-port` branch. It pins the Vita CPython, Ren'Py Vita, and PVR sources, runs the source and adapter tests, builds the native runtime, packages the VPK, checks the package contents, and writes a SHA-256 checksum.

See [PORTING_STATUS.md](PORTING_STATUS.md) for the current gate status, [VITA_COMPATIBILITY_AUDIT.md](VITA_COMPATIBILITY_AUDIT.md) for the detailed API and validation record, and [RELEASE_READINESS.md](RELEASE_READINESS.md) for the hardware and public redistribution gates.

## Release limitation

Automated source, runtime-adapter, and package checks cannot replace physical acceptance. Installation, LiveArea, real display/GPU, controller/touch, audio, suspend/resume, saves, and long-session performance must still be confirmed on an actual Vita before claiming hardware-tested release readiness.

## Runtime notices

The package includes the Ren'Py Vita 8 CPython/SDL runtime, pygame_sdl2, PVR modules, DejaVu fonts, and their applicable license notices under `licenses/`.


## Vita startup and storage

The Vita build explicitly uses `ux0:data` as its home fallback and data root. It does not depend on a Unix `HOME` entry being supplied by the Vita launcher. Startup diagnostics are written to `ux0:data/ArcadeBlock/boot.log`.
