/*
 * fix88.h - 8.8 fixed point for the 6502 core (retro-cores/6502): a 256-entry
 * sine table, multiply, divide, an 8-bit atan2 and a 16-bit integer square
 * root. Angles are 0..255 for a turn (0 = +x, 64 = +y).
 *
 *   fix_sin(a), fix_cos(a)  table lookups, 256 = 1.0      (fix88_tab.c)
 *   fix_mul(a, b)           (a * b) >> 8, floor, via mulq8 (fix88.c, mul.s)
 *   fix_div(a, b)           (a * 256) / b, truncating; b != 0
 *   fix_atan2(dy, dx)       0..255, within 2 units of atan2
 *   isqrt16(v)              floor(sqrt(v))                (isqrt16.c)
 *
 * A machine's game header includes this (c64_dev: c64game.h); the names and
 * the FIX/FIX_INT/FIX_FRAC short forms match a8dev's a8game.h.
 */
#ifndef RC6502_FIX88_H
#define RC6502_FIX88_H
#include <stdint.h>

typedef int16_t fix8;                      /* 8.8: 256 = 1.0 */
#define FIX8(v)      ((fix8)((v) * 256))
#define FIX8_INT(f)  ((int16_t)((f) >> 8))
#define FIX8_FRAC(f) ((uint8_t)(f))
/* short names, unless the game defines its own (e.g. 12.4 in a8dev ports) */
#ifndef FIX
#define FIX(v)       FIX8(v)
#endif
#ifndef FIX_INT
#define FIX_INT(f)   FIX8_INT(f)
#endif
#ifndef FIX_FRAC
#define FIX_FRAC(f)  FIX8_FRAC(f)
#endif
extern const int16_t fix_sin_tab[256];
#define fix_sin(a)   (fix_sin_tab[(uint8_t)(a)])
#define fix_cos(a)   (fix_sin_tab[(uint8_t)((a) + 64)])
extern fix8 fix_mul(fix8 a, fix8 b);
extern fix8 fix_div(fix8 a, fix8 b);       /* b != 0 */
extern uint8_t fix_atan2(int16_t dy, int16_t dx);  /* 0..255, 0 = +x, 64 = +y */
extern uint16_t isqrt16(uint16_t v);

#endif
