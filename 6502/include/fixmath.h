/*
 * fixmath.h - integer helpers: fast multiplies (6502 asm, quarter-square
 * tables: 8x8 ~30 cycles, 16x16 ~200; cc65's own long multiply is ~1500+,
 * so use these instead of (int32_t)a * b in hot code) and square roots.
 *
 * A machine that builds the core with RC6502_C_MUL (on its compiler command
 * line) gets mulu16/mul16/mulq14/mulq8 in C from fixmath.c instead, leaves out
 * mul.s and its MULTAB segment, and has no mul8 (a8dev does this).
 */
#ifndef RC6502_FIXMATH_H
#define RC6502_FIXMATH_H
#include <stdint.h>

#ifndef RC6502_C_MUL
extern uint16_t __fastcall__ mul8(uint8_t a, uint8_t b);  /* a * b (mul.s only) */
#endif
extern uint32_t mulu16(uint16_t a, uint16_t b);    /* a * b */
extern int32_t mul16(int16_t a, int16_t b);        /* a * b */
extern int16_t mulq14(int16_t a, int16_t b);       /* (a * b) >> 14 (floor) */
extern int16_t mulq8(int16_t a, int16_t b);        /* (a * b) >> 8 (floor) */
extern uint16_t isqrt32(uint32_t v);               /* floor(sqrt(v)) */

#endif
