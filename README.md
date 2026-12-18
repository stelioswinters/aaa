# ArcadeBlock for PlayStation Vita

ArcadeBlock 1.9.15 is a native PS Vita homebrew port of the fourteen-game ArcadeBlock collection.

This repository branch, `arcadeblock-vita-port`, contains the isolated Vita port, its runtime compatibility layer, build scripts, tests, and release documentation. It does not replace the original desktop/source release.

## Install

1. Transfer `ArcadeBlock_Vita.vpk` to a PS Vita configured to run homebrew.
2. Open the VPK in VitaShell and install it.
3. Launch ArcadeBlock from its LiveArea bubble.

See [vita-port/README.md](vita-port/README.md) for controls, save locations, diagnostics, and developer build instructions.

## Included games

The original launcher and all fourteen cartridges are retained. The app uses a 960x544 Vita display and maps Vita buttons, D-pad, analog stick, and touchscreen input onto the existing game controls.

## Saves and privacy

Game saves and settings are stored locally on the Vita. Most data lives under `ux0:data/ArcadeBlock`; BlockaBlock retains its established path under `ux0:data/Blockablock/saves`. The app has no account requirement, online service, network client, analytics, or telemetry.

## Build and validation

The native VPK is built by [GitHub Actions](.github/workflows/arcadeblock-vita.yml). CI compiles the Vita runtime, runs the compatibility and storage tests, validates all fourteen game sources, executes the deterministic collection stress suite, and checks the final VPK and SHA-256 checksum.

- [Vita port status](vita-port/PORTING_STATUS.md)
- [Compatibility audit](vita-port/VITA_COMPATIBILITY_AUDIT.md)
- [Release readiness and remaining gates](vita-port/RELEASE_READINESS.md)
- [User installation and controls](vita-port/README.md)

A passing CI build is not proof of physical-device compatibility. Do not describe the port as hardware-tested until it has been installed and exercised on a real Vita.

## Licensing

No project-wide license is supplied here for the original ArcadeBlock game code or assets. Do not assume that this source or its assets may be reused or redistributed independently. Third-party components retain their own licenses and notices.

The binary package currently includes notices for Ren'Py Vita, pygame_sdl2, CPython for Vita, and DejaVu fonts. Public redistribution of the bundled PVR driver modules and completion of the full dependency notice review still need explicit confirmation. See the release-readiness document before mirroring or publishing the VPK.
