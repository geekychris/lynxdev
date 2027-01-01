/*
 * rnd.h - deterministic xorshift16 random numbers for the 6502 core
 * (retro-cores/6502, rnd.c): period 65535, the same sequence on every machine
 * and on the host, so recorded replays and tests stay reproducible.
 */
#ifndef RC6502_RND_H
#define RC6502_RND_H
#include <stdint.h>

extern void rnd_seed(uint16_t s);          /* 0 is replaced by 1 */
extern uint16_t rnd16(void);               /* xorshift: deterministic */
extern uint16_t rnd_range(uint16_t n);     /* 0..n-1 */

#endif
