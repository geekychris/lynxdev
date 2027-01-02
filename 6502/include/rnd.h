/*
 * rnd.h - deterministic xorshift16 random numbers for the 6502 core
 * (retro-cores/6502, rnd.c): period 65535, the same sequence on every machine
 * and on the host, so recorded replays and tests stay reproducible.
 *
 * A machine that builds the core with RC6502_RND8 (on its compiler command
 * line; lynxdev does) gets the same sequence with byte-sized helpers instead:
 * rnd_state is visible (for asm), a zero seed becomes $ACE1, there is rnd8,
 * and rnd_range takes 0..255 and scales with a multiply instead of a modulo.
 */
#ifndef RC6502_RND_H
#define RC6502_RND_H
#include <stdint.h>

#ifdef RC6502_RND8
extern uint16_t rnd_state;                 /* the generator's state, never 0 */
void __fastcall__ rnd_seed(uint16_t s);    /* 0 is replaced by 0xACE1 */
uint8_t rnd8(void);                        /* the low byte of rnd16() */
uint16_t rnd16(void);                      /* xorshift: deterministic */
uint8_t __fastcall__ rnd_range(uint8_t n); /* 0..n-1 (0 for n = 0) */
#else
extern void rnd_seed(uint16_t s);          /* 0 is replaced by 1 */
extern uint16_t rnd16(void);               /* xorshift: deterministic */
extern uint16_t rnd_range(uint16_t n);     /* 0..n-1 */
#endif

#endif
