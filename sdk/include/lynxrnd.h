/* lynxrnd.h - a small fast random number generator (16-bit xorshift).
   Deterministic: seed it from frame_count at a key press for variety.

   The shared 6502 core's rnd.h with RC6502_RND8: rnd_state, rnd_seed (0 becomes
   0xACE1), rnd16, rnd8, and an 8-bit rnd_range (0..n-1). */
#ifndef LYNXRND_H
#define LYNXRND_H
#ifndef RC6502_RND8
#error lynxrnd.h needs RC6502_RND8: build with sdk/project.mk
#endif
/* by path: a game's own src/rnd.h (-I src comes first) must not replace the core's */
#include "../vendor/retro-cores/6502/include/rnd.h"
#endif
