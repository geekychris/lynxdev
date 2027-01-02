# lynxdev SDK

The library every project links (reference: [docs/sdk.md](../docs/sdk.md)).

## Versioning

`LYNX_SDK_VERSION` (sdk/include/lynxhw.h, included by every SDK header) is
`major * 10000 + minor * 100 + patch`.

- **patch**: fixes, faster code, docs. No API change.
- **minor**: additions only (new functions, headers, macros). Every existing
  program builds and behaves the same.
- **major**: a change that can break a program (renamed or removed function,
  changed meaning, memory map change). Only with the platform owner's
  agreement and every project in the repo updated in the same PR.

```c
#if LYNX_SDK_VERSION < 10100
#error needs lynxdev SDK 1.1
#endif
```

Changes to `sdk/` go through a PR that keeps `./lynx selftest` green.

## The shared 6502 core (sdk/vendor/retro-cores)

[geekychris/retro-cores](https://github.com/geekychris/retro-cores) `6502/` is the
CPU-only maths the C64 and Atari 8-bit kits share (RETROKIT-41, RETROKIT-44),
vendored here with `git subtree --squash`, so the repo still builds with no
network fetch:

```sh
# take a new version of the core (then ./lynx selftest)
git subtree pull --prefix sdk/vendor/retro-cores https://github.com/geekychris/retro-cores.git main --squash
```

Change it in retro-cores (host tests: `make -C 6502/tests`, which also checks
that `mul.s` assembles to the same bytes for the 6502, 65C02 and the Lynx's
65SC02), not in place here. `sdk/project.mk` puts its modules in `lynxsdk.lib`
after the SDK's own, with its `include/` directories on the include path, so a
game can include `fix88.h`, `fix16.h`, `fixmath.h` (`mul8`, `mulu16`, `mul16`,
`mulq8`, `mulq14`: quarter-square tables, ~30 cycles for 8 x 8; the tables go in
the `MULTAB` segment, 2 KB, which `cfg/lynx.cfg` and `cfg/lynx-coll.cfg` place
when a program links them) and `vec3.h`. A program links only what it calls;
no game calls them yet (`rnd.c` they do use). `projects/coretest`
runs the core on the 65SC02 and checks it against cc65's own arithmetic.

`lynxrnd.h` is the core's `rnd.h` with `-DRC6502_RND8` (project.mk): an exported `rnd_state`
(Lunar Rider's `gen.s` steps it inline), `rnd8`, an 8-bit `rnd_range` by multiply, a zero seed
becomes `$ACE1`. `sdk/src/rnd.c` only includes the core's `rnd.c`, so the module keeps its
place in the library and no game's bytes moved (RETROKIT-47).

What stays in the SDK, and why:

| Module | Why |
|---|---|
| `math.c` (`lynxmath.h`) | Suzy's hardware multiply and divide: machine-bound |
| the rest | Suzy sprites, Mikey timers, audio and palette, the frame timer, input, log, text: machine-bound |

Rendering stays per machine. The core's `include/caps.h` is the portable capability interface, and
lynxdev implements all of it (`sdk/include/lynxcaps.h`, `sdk/src/caps.c`): a tile map and sprites
composed by Suzy into the TGI driver's two buffers, box collisions and Mikey audio. It is opt-in: a
program that calls no `caps_*` function links none of it. `projects/capstest` checks every hook.

## Changelog

- **1.3.0** (additions only): caps.h backend (`lynxcaps.h`: `caps_init`, frame, double buffer,
  sprites, scroll, tiles, sound). `lynxrnd.h` is now the shared core's `rnd.c` (same API, same
  bytes) (RETROKIT-47).

- **1.2.0**: cheaper sound: `snd_tone` ~1.3k cycles (was ~6.4k; a sweep was a
  32-bit software divide every frame), `snd_period` on Suzy's divider in asm
  (~170), `SND_PERIOD(hz)` compile-time periods + `snd_tone_p` / `snd_freq_p`.
  `spr_box` (exact w x h boxes as sprites). Log: `lynx_log_s` (~20 cycles a
  character, was ~150) and `lynx_log_u` (~160, was ~1.3k) in asm. `math_mul16`
  / `math_div32` ~200-270 cycles (were ~1.2k). Same API.

- **1.1.0**: lynxtext.h (3x5 Suzy font, 40 columns), lynxmath.h (Suzy multiply/divide,
  `box_hit`).

- **1.0.0**: first release: lynx.cfg / lynx-coll.cfg memory maps, project.mk,
  log ($FCF0/$FCF1, compiled out with RELEASE=1), TGI-based screen + frame
  counter, palette, shapes, text, Suzy sprites (lynxspr.h), input, Mikey sound
  effects, rnd, template.
