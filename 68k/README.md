# retro-cores/68k

Placeholder for the 68000 CPU core (Atari ST, Amiga). It will follow the layout
of [`../6502`](../6502/README.md): `include/`, `src/` (C plus 68k assembly where
it pays), and host `tests/`. The 68000 has 16 x 16 multiplies and 32 / 16
divides in hardware, so most of the 6502's assembly has no counterpart here;
the value is the shared semantics (16.16 results bit for bit with amiga3d,
the same xorshift sequence) and the caps.h backends (blitter, copper).
