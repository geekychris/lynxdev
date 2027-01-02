# retro-cores/z80

The Z80 CPU core: maths and game helpers in zsdcc C and z80asm assembly (z88dk),
with no machine dependency (no ULA, gate array, CRTC, VDP, AY or SN76489
registers, no memory map, no harness I/O ports). Extracted from spectrum_dev's
SDK, where it started, and the copy cpc_dev carried (RETROKIT-43); the headers
have the same names and meanings as [`../6502`](../6502/README.md)'s where the
maths is shared.

| Header | Sources | What |
|---|---|---|
| `fix88.h` | `fix88.c`, `fix88_tab.c` | 8.8 fixed point: `fix_sin`/`fix_cos` (256-entry table), `fix_mul`, `fix_div`, `fix_atan2` (0..255 angles), `isqrt16` |
| `fixmath.h` | `fixmath.asm`, `fixmath_isqrt.asm`, `fixmath_muls.asm`, `fixmath.c`, `fixmath_sin14.c`, `rot2d.c`, `rot2d.asm` | 16 x 16 -> 32 multiplies (`mul16`, `mulq14`, `mulq8`, through z88dk's `l_mulu_32_16x16`: the Z80N's `MUL` on the Next), `muls` (shift-and-add, fast for small `a`), `isqrt32` and `isqrt32_fast` (a 384-byte table, ~3x faster), `div_q14`, the Q14 sine `fix_sin14`/`fix_cos14`, and `rot2d` (rotate and scale int8 point lists, ~1,000 T-states a point). On a host compiler the asm functions are inline C models (see Host tests). `muldiv16` is declared for the Next only; its implementation is spectrum_dev's (`sdk/src/next`, Z80N `MUL`). |
| `rnd.h` | `rnd.c` | xorshift16: `rnd_seed`, `rnd16`, `rnd_range` (deterministic, period 65535; the 6502 core's sequence) |
| `gridmove.h` | `gridmove.c`, `gridmove_s.asm` | maze-chase movement on a tile grid: `grid_place`, `grid_move` (stops on every tile centre, tunnel wrap), `grid_choose` (the classic target-tile chase), `grid_dist2`; `gridmove.c` has the C reference of `grid_move` for the host |
| `hiscore.h` | `hiscore.c` | a table of five with three-letter initials (`hs_init`, `hs_rank`, `hs_insert`) and an initials editor for any screen (`hs_edit_begin`, `hs_edit_step`). Drawing the table is the machine's. |
| `inputmap.h` | (the machine's) | input-to-action mapping: the `IN_*` action bits and `input_read`, `input_pressed`, `input_letter`, `input_letter_pressed`, which each machine's input driver implements from its keyboard matrix and joysticks; `hiscore.c` is written against it |

## Using it from a machine

- Vendored with `git subtree` at `sdk/vendor/retro-cores` (see the top README).
- Put `z80/include` on the include path after the machine's own `sdk/include`,
  and compile the `z80/src` files the machine uses into its SDK library next
  to its own `sdk/src`. cpc_dev's and spectrum_dev's `sdk/project.mk` do this
  and keep the library in the same file-name order as before the core moved
  out, so every game's binary stayed byte-identical (mtx_dev adds the modules
  it uses after its own).
- The machine's game header includes `fix88.h`, `rnd.h`, `inputmap.h` and
  `hiscore.h` (cpc_dev: `cpcgame.h`, spectrum_dev: `zxgame.h`), so games still include only that header
  (and `fixmath.h` / `gridmove.h` when they use them).
- `hiscore.c` includes `hiscore_cfg.h`, which the machine supplies on its
  include path: `#define HS_DEFAULT_NAMES {"CPC", "AMS", "Z80", "ACE", "BOB"}`.
- The asm is z80asm (`SECTION code_user` / `bss_user`, C names with a leading
  `_`, arguments on the stack as zsdcc passes them); it uses plain Z80 only.

Which machine uses what:

| | fix88 | fixmath, rot2d | rnd | gridmove | hiscore |
|---|---|---|---|---|---|
| cpc_dev | core | core | core | core | core |
| mtx_dev | own (`sdk/src/fix88.c`, plain C; see below) | core | own (in its `fix88.c`) | core (dot_chase keeps a project copy) | own |
| spectrum_dev | core | core (plus its own Next-only `muldiv16`) | core | core | core |

## Host tests

```sh
make -C z80/tests                                  # host cc only
make -C z80/tests Z80_IMAGE=cpc-dev-toolchain:2    # plus the Z80 run (Docker toolchain image)
```

Two programs:

- `test_core.c` checks the C (and `fixmath.h`'s inline C models of the asm)
  against references computed independently on the host with 64-bit integers
  and libm: both sine tables, `fix_mul`/`fix_div`/`fix_atan2`, `isqrt16`
  exhaustively, `isqrt32`, the multiplies and `div_q14`, `rot2d` within one
  unit of the real rotation, the xorshift sequence and its full period,
  `grid_move` (every tile centre is hit, the tunnel wraps), `grid_choose`'s
  rules, and the high-score table and editor.
- `vectors.c` runs every routine over a fixed set of inputs and prints one
  checksum per routine. It is built with the host `cc` (the C models) and with
  `zcc +test` from the real Z80 sources, asm included, and run in
  `z88dk-ticks`; the two outputs must be identical, so the assembly gives the C
  model's results bit for bit. Without z88dk (no `zcc` on PATH and no
  `Z80_IMAGE`) this half is skipped with a message; `Z80_REQUIRE=1` makes that
  a failure.

The machines' emulator tests exercise the same code on each machine
(cpc_dev: `./cpc test sdktest` and every game's walkthrough replay).

## Not here (and why)

- Video and sound: the Spectrum ULA, the CPC gate array and CRTC, the MTX
  TMS9918 VDP (whose hardware sprites are the MTX's accelerated sprite backend,
  `../include/caps.h`), the AY and the SN76489.
- Input drivers: keyboard matrices, joysticks and the interrupts that latch
  presses (`inputmap.h` is the contract they implement).
- Logging: each machine writes its harness's own port, and the three format
  differently (spectrum_dev: vsnprintf; cpc_dev: a small formatter of its own;
  mtx_dev: stdio). cpc_dev's formatter is the candidate for a shared one.
- mtx_dev's `fixmath.c` (`fix_mul`, `fix_div`, `fix_atan2`, `isqrt16`, `rnd`)
  and `hiscore.c` are its own plain-C versions of the same API. They compile to
  different code (and `hs_insert`/`hs_edit_step` read input differently), and
  `rnd` shares an object with the 8.8 functions, so moving MTX to the core
  would change its games' binaries; that is a follow-up with re-recorded
  walkthroughs.
- spectrum_dev's `fix16` (16.16, the amiga3d engine's) and `vec3`: only the
  Spectrum has them so far (`../6502/src/fix16_model.h` is the C model of its
  `fix16.asm`).
