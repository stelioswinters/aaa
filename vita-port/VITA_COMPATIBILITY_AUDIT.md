# ArcadeBlock 1.9.15 Vita API Compatibility Audit

This is a static source audit, not a claim that the Vita runtime has been tested.

## Shared Pygame surface area

All fourteen cartridges use the core Pygame rendering stack:
- `Surface`, `Rect`, `draw`, `display`, `font`, `event`, and `time`.
- Keyboard event constants and key state handling.
- The collection also uses mouse input for menus and in-game actions.

A Vita port therefore needs working surface creation, alpha surfaces, primitive drawing, font rendering, display presentation, event polling, timing, and a consistent Vita-to-keyboard/controller mapping.

## APIs needing explicit compatibility work

| API / behavior | Where it appears | Porting concern |
|---|---|---|
| `pygame.sndarray` | All 14 cartridges | Not safe to assume present in pygame_sdl2. |
| `pygame.mixer` | Most cartridges | Ren'Py-Vita-8 build script removes its pygame_sdl2 mixer C modules. Replace audio backend or build compatible mixer support. |
| NumPy | Launcher audio path | Uses array creation, conversion, clipping, statistics and waveform operations. Must be built for Vita or removed from the runtime path. |
| `pygame.Vector2` | PopABlock | Verify availability and behavior in pygame_sdl2. |
| `pygame.BLEND_RGBA_ADD`, `BLEND_RGBA_MULT` | FluxABlock | Verify blend flags and surface blitting behavior. |
| `pygame.SCALED`, `FULLSCREEN`, `DOUBLEBUF` | Several cartridges | Adapt to fixed 960x544 Vita display and avoid relying on desktop window resizing. |
| `pygame.SYSTEM_CURSOR_ARROW` | MirrorBlock, RiskyBlock | Cursor behavior is not meaningful on a controller-first device. |
| `pygame.mouse` | Multiple games | Map Vita touch and controller input while preserving existing mouse-oriented UI. |

## Per-cartridge special cases

- FluxABlock: additive and multiplicative RGBA blending, fullscreen/scaled display.
- PopABlock: Vector2, transform, mixer, generated sound.
- MergeABlock: mouse motion, mouse buttons, transform, mixer, custom error handling.
- MirrorBlock and RiskyBlock: system cursor control.
- WireBlock: heavier event/display usage and mouse support.
- All cartridges import or reference the shared sound array path.

## Baseline checks completed

- Python 3.13.5 bytecode compilation: passed for the launcher and stress suite.
- ArcadeBlock 1.9.15 built-in launcher validation: passed.
- Full deterministic collection stress run, seed 1990416: passed.
- Targeted checks and source compiles: 193,570 passed.
- All fourteen embedded game modules compiled and matched the release archive.

These checks validate the existing desktop source and its logic. They do not validate pygame_sdl2, Vita rendering, Vita controls, audio output, memory behavior, or a VPK installation.
