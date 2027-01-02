/* xorshift16 random numbers (deterministic; see rnd.h). */
#include "rnd.h"

#ifdef RC6502_RND8

/* lynxdev's module as it was (RETROKIT-47): the same definitions in the same
   order, so its games keep their bytes. */
uint16_t rnd_state = 0xACE1;

void __fastcall__ rnd_seed(uint16_t s) { rnd_state = s ? s : 0xACE1; }

uint16_t rnd16(void)
{
    uint16_t x = rnd_state;
    x ^= x << 7;
    x ^= x >> 9;
    x ^= x << 8;
    rnd_state = x;
    return x;
}

uint8_t rnd8(void) { return (uint8_t)rnd16(); }

uint8_t __fastcall__ rnd_range(uint8_t n)
{
    return (uint8_t)(((uint16_t)rnd8() * n) >> 8);
}

#else

static uint16_t rnd_state = 0xACE1;

void rnd_seed(uint16_t s) { rnd_state = s ? s : 1; }

uint16_t rnd16(void)
{
    uint16_t s = rnd_state;
    s ^= s << 7;
    s ^= s >> 9;
    s ^= s << 8;
    rnd_state = s;
    return s;
}

uint16_t rnd_range(uint16_t n) { return n ? rnd16() % n : 0; }

#endif
