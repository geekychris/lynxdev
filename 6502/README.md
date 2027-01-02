# retro-cores/6502

The 6502 CPU core: maths and helpers in cc65 C and ca65 assembly, with no
machine dependency (no VIC-II, SID, ANTIC, POKEY or Suzy registers, no memory
map, no harness I/O). Extracted from c64_dev's SDK, where every C64 game links
it (RETROKIT-42). a8dev (Atari 8-bit, 6502) and lynxdev (Atari Lynx, 65SC02)
vendor it too (RETROKIT-44); see "Who uses what" below.

| Header | Sources | What |
|---|---|---|
| `fix88.h` | `fix88.c`, `fix88_tab.c`, `isqrt16.c` | 8.8 fixed point: `fix_sin`/`fix_cos` (256-entry table), `fix_mul`, `fix_div`, `fix_atan2` (0..255 angles), `isqrt16` |
| `fixmath.h` | `mul.s`, `fixmath.c` | quarter-square multiplies in asm: `mul8` (~30 cycles), `mulu16`/`mul16`/`mulq8`/`mulq14` (~200), and `isqrt32` |
| `fix16.h` | `fix16.c`, `fix16_model.h`, `fix16_tab.c`, `fix16_atan.c`, `fix16_exp.c`, `fix16_hyp3.c` | 16.16 fixed point as the amiga3d engine has it, bit for bit: `fmul`, `fdiv`, `fsqrt`, `fhypot`, `fhypot3`, `a3_sin`/`a3_cos`, `fsin`/`fcos`, `fatan2`, `fasin`, `fexp_neg` |
| `vec3.h` | `vec3.c` | Q14 3-D vectors: dot, cross, scale, matrix, exact normalise |
| `rnd.h` | `rnd.c` | xorshift16: `rnd_seed`, `rnd16`, `rnd_range` (deterministic, period 65535); with `RC6502_RND8` also `rnd_state` and `rnd8` (below) |

Build: compile `src/*.c` with `cc65 -t <target>` and `src/*.s` with `ca65`, with
`include/` on the include path, and archive them into the machine's SDK library
(c64_dev's `sdk/project.mk` does this), so a program only links what it calls.
`mul.s` puts its 2 KB of page-aligned tables in the segment `MULTAB`, which the
machine's linker config must define (c64_dev: `sdk/cfg/c64.cfg`), and takes 11
zero-page bytes from `ZEROPAGE`.

`RC6502_C_MUL` (on the machine's compiler command line) builds the multiplies
in C inside `fixmath.c` instead: the machine leaves `mul.s` out of its library
and needs no `MULTAB` segment, and there is no `mul8`. Results are the same
(`(a * b) >> n` with cc65's arithmetic shift is the same floor); the code is
smaller and slower (cc65's long multiply, ~1500 cycles).

`RC6502_RND8` (on the machine's compiler command line) gives `rnd.c` the byte-sized
API lynxdev's games use, with the same sequence: `rnd_state` is exported (asm reads
it), a zero seed becomes `$ACE1` (not 1), there is `rnd8`, and `rnd_range` takes and
returns a byte, as `(rnd8() * n) >> 8` (not a modulo).

The assembly uses only NMOS 6502 opcodes, so it runs the same on the 65C02 and
the Lynx's 65SC02: `make -C 6502/tests asm` checks that `mul.s` links to the
same bytes for all three, and that every C module compiles for the atari, c64
and lynx targets.

A machine's game header may re-export these (c64_dev's `c64game.h` includes
`fix88.h` and `rnd.h`, so games keep including only `c64game.h`).

## Host tests

```sh
make -C 6502/tests
```

Builds the C modules with the host `cc` and checks them against references
computed independently on the host (64-bit integers and libm): isqrt16
exhaustively, isqrt32 and a3_isqrt, the 8.8 sine table and operations, the
xorshift sequence and its full period, fix16's operations (within the engine's
documented precision), the multiplies' documented results and the vectors. It
runs three times: once with the host's inline 64-bit `fmul`/`fdiv`, once with
`-DFIX16_6502_C`, which compiles the C the 6502 runs (`fix16_model.h`'s
16 x 16 products and 48-step division) and checks it bit for bit against the
64-bit definition, and once with `-DFIX16_6502_C -DRC6502_C_MUL` (the
multiplies from `fixmath.c`). A fourth program, `test_rnd8.c`, checks `rnd.c`
built with `-DRC6502_RND8`. With ca65 on PATH it then runs the
`asm` check above. `mul.s` itself is 6502 code: `tests/host_mul.c` stands in
for it with its documented results, and it is exercised on the CPU by the
machine repos' emulator tests (c64_dev: the sdktest project and every game's
walkthrough replay).

## Who uses what

| Machine | From the core | Still its own (why) |
|---|---|---|
| c64_dev (C64, 6502) | everything: fix88, fix16 (+atan, exp, hyp3, tab), fixmath, mul.s, isqrt16, rnd, vec3 | log, input, frame, sound, graphics (C64 hardware) |
| a8dev (Atari 8-bit, 6502) | everything: fix88, fix16 (+atan, exp, hyp3, tab), fixmath, mul.s, isqrt16, rnd, vec3 | log, input, frame, sound, graphics (Atari hardware) |
| lynxdev (Lynx, 65SC02) | everything, on the include path; `rnd.c` with `RC6502_RND8`, compiled where its SDK's own `rnd.c` used to be; Lunar Rider and other games use it | `math.c` is Suzy's hardware multiply/divide |

## Not here (and why)

From c64_dev's SDK these stayed in the machine repo: `log.c`/`log_s.c` (they
write the harness's log port at `$DFF0`, a C64 I/O2 address), `input.c` (CIA1
joystick and keyboard matrix), `frame.c`, `sound.c`, the graphics and sprite
code (VIC-II, SID). A machine-neutral logging and input-mapping layer can come
here once two machines share the same shape (RETROKIT-41).
