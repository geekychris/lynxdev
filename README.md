# retro-cores

Shared code for the retro machine repos (c64_dev, a8dev, lynxdev, spectrum_dev,
cpc_dev, mtx_dev, the Atari ST and Amiga kits). One library per CPU, so a fix
made for one machine reaches every machine with that CPU, while each machine
keeps its own graphics and sound technique.

## The three layers

| Layer | What | Where |
|---|---|---|
| 1. CPU core | Portable C plus hand-tuned assembly for one CPU: fixed point (8.8, 16.16), multiply/divide, integer square roots, sine and arctangent tables, random numbers, 3-D vectors; later high scores, logging, input-to-action mapping and frame pacing where they are not tied to a machine. Nothing here touches a video, sound or I/O chip or assumes a memory map. | `6502/`, `z80/`, `68k/` in this repo |
| 2. Machine capability interface | A small C header, [`include/caps.h`](include/caps.h), that every machine implements: frame wait/vsync, double-buffer flip/show, sprite draw, scroll, tile/char map, sound note/effect. Each hook has a software fallback any machine can build from its frame buffer or character screen; a machine with hardware help implements the same call on the hardware. | `include/caps.h` (the contract) here; the implementations in each machine repo |
| 3. Machine repo | Chip drivers (VIC-II, SID, AY, SN76489, TMS9918, ANTIC/GTIA, POKEY, Suzy/Mikey, Paula, the blitter), memory map, linker configs, loader, disk/tape format, emulator harness, the games. | each machine's own repo |

Game logic is written against layers 1 and 2, so it moves between machines; how a
frame is drawn stays per machine.

### Accelerated backends

`caps.h` is deliberately small, and every call has the same meaning with or
without hardware help. A machine adds an accelerated backend like this:

1. Start from the software fallback (draw sprites into the frame buffer with
   save-under, scroll by copying cells, flip by copying in the blank).
2. Replace the calls your hardware can do, one at a time, behind the same
   signature. Examples:
   - **C64 VIC-II**: `caps_sprite_*` on the 8 hardware sprites (positions written in
     the border), `caps_scroll` with `$D016`/`$D011` fine scroll plus a coarse copy in
     the same frame IRQ, `caps_flip` through `vic_show` (bank + `$D018` in the border).
   - **TMS9918 VDP** (MTX, MSX, ColecoVision): the 32 hardware sprites in the sprite
     attribute table, the name table as the tile map.
   - **Atari Lynx Suzy**: sprite blits with scaling; `caps_flip` swaps the display
     buffers Mikey scans.
   - **Atari 8-bit ANTIC/GTIA**: display-list LMS for `caps_scroll` (with HSCROL/VSCROL),
     GTIA players and missiles for sprites, character modes for the tile map.
   - **Amiga blitter and copper**: blitter-object sprites (BOBs) and fills, copper lists
     for scroll offsets and per-line colours, hardware sprites where they fit.
   - **Atari ST**: the blitter on STE/Mega ST when present, the fallback otherwise.
3. Set the matching `CAPS_HW_*` bits in `caps_query()`, so a game that wants to can
   choose a cheaper technique when a bit is clear.
4. Keep the rule every backend shares: changes to what is on screen land at a frame
   boundary, never mid-frame.

The header is a draft: machines adopt it over time. a8dev (`sdk/src/caps.c`,
ANTIC/GTIA) and lynxdev (`sdk/src/caps.c`, the Suzy blitter) implement every
hook; a program that calls none of them links none of it
(c64_dev already has the equivalents in its SDK: `frame_wait`, `vic_show`,
`gfx_db_flip`, `spr_set`/`spr_update`, `snd_note`/`snd_sfx`).

## Layout

```
README.md          this file
LICENSE            MIT, as the machine repos
include/caps.h     layer 2: the capability interface (draft)
6502/              layer 1 for the 6502 (C64, Atari 8-bit, Lynx, ...): see 6502/README.md
z80/               layer 1 for the Z80 (Spectrum, CPC, MTX, MSX): see z80/README.md
68k/               layer 1 for the 68000 (Atari ST, Amiga): placeholder
```

## Using it from a machine repo (git subtree)

Each machine repo vendors this repository with `git subtree`, so it builds
standalone from its own checkout, with no network fetch at build time and no
submodule to initialise:

```sh
# once: add it (c64_dev keeps it at sdk/vendor/retro-cores)
git subtree add --prefix sdk/vendor/retro-cores https://github.com/geekychris/retro-cores.git main --squash

# later: take the new version
git subtree pull --prefix sdk/vendor/retro-cores https://github.com/geekychris/retro-cores.git main --squash

# a fix made in the machine repo's copy, sent back here
git subtree push --prefix sdk/vendor/retro-cores https://github.com/geekychris/retro-cores.git fix-branch
```

Then point the machine's build at the CPU directory: its `include/` on the
include path, its `src/*.c` and `src/*.s` (or the Z80/68k equivalents) compiled
into the machine's SDK library, and this repo's `include/` for `caps.h`. Only the
CPU directory you use is built; the others are just files.

Rules for changes here:

- Nothing machine-specific: no chip registers, no memory map, no harness log ports.
  If a module needs one, it stays in the machine repo (or takes it through `caps.h`).
- A change that alters results or code layout moves every machine's games: say so in
  the pull request, and re-run each machine's game tests (c64_dev: `./c64 selftest`
  and the walkthrough replays) when you pull it in.
- Host tests for the portable C run with a plain `cc` (`make -C 6502/tests`,
  `make -C z80/tests`; the Z80 one also runs the Z80 assembly in z88dk-ticks when
  z88dk or a machine repo's toolchain image is there, and checks it against the C).
