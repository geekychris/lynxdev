/*
 * rnd.h - deterministic xorshift16 random numbers for the Z80 core
 * (retro-cores/z80, rnd.c): period 65535, the same sequence on every machine
 * and on the host (and as retro-cores/6502's rnd.h), so recorded replays and
 * tests stay reproducible. The state starts at 0xACE1.
 */
#ifndef RCZ80_RND_H
#define RCZ80_RND_H
#include <stdint.h>

extern void rnd_seed(uint16_t s);          /* 0 is replaced by 1 */
extern uint16_t rnd16(void);
extern uint16_t rnd_range(uint16_t n);     /* 0..n-1 (rnd16() % n; 0 for n = 0) */

#endif
