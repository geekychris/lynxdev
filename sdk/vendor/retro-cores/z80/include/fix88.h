/*
 * fix88.h - 8.8 fixed point for the Z80 core (retro-cores/z80): a 256-entry
 * sine table, multiply, divide, an 8-bit atan2 and a 16-bit integer square
 * root. Angles are 0..255 for a turn (0 = +x, 64 = +y). The same names and
 * meanings as retro-cores/6502's fix88.h.
 *
 *   fix_sin(a), fix_cos(a)  table lookups, 256 = 1.0      (fix88_tab.c)
 *   fix_mul(a, b)           (a * b) >> 8, floor           (fix88.c)
 *   fix_div(a, b)           (a * 256) / b, truncating; b != 0
 *   fix_atan2(dy, dx)       0..255, within 2 units of atan2
 *   isqrt16(v)              floor(sqrt(v))
 *
 * A machine's game header includes this (spectrum_dev: zxgame.h, cpc_dev:
 * cpcgame.h), so games keep including only that header.
 */
#ifndef RCZ80_FIX88_H
#define RCZ80_FIX88_H
#include <stdint.h>

typedef int16_t fix8;                       /* 8.8: 256 = 1.0 */
#define FIX(v)        ((fix8)((v) * 256))
#define FIX_INT(f)    ((int16_t)((f) >> 8))
#define FIX_FRAC(f)   ((uint8_t)(f))
extern const int16_t fix_sin_tab[256];
#define fix_sin(a)    (fix_sin_tab[(uint8_t)(a)])
#define fix_cos(a)    (fix_sin_tab[(uint8_t)((a) + 64)])
extern fix8 fix_mul(fix8 a, fix8 b);
extern fix8 fix_div(fix8 a, fix8 b);          /* b != 0 */
extern uint8_t fix_atan2(int16_t dy, int16_t dx);  /* angle 0..255, 0 = +x, 64 = +y */
extern uint16_t isqrt16(uint16_t v);

#endif
