/*
 * test_rnd8.c - host test of rnd.c built with -DRC6502_RND8 (the Lynx's names
 * and results: a visible rnd_state, rnd8, an 8-bit rnd_range, seed 0 -> $ACE1).
 * The default variant is tested by test_core.c.
 */
#include <stdio.h>

#include "rnd.h"

static unsigned long checks, failures;

#define CHECK(cond, ...) do {                                           \
        checks++;                                                       \
        if (!(cond)) {                                                  \
            if (failures++ < 20) { printf("FAIL %s:%d: ", __FILE__, __LINE__); printf(__VA_ARGS__); printf("\n"); } \
        }                                                               \
    } while (0)

/* xorshift16 (7, 9, 8), written independently of rnd.c */
static uint16_t reference(uint16_t s)
{
    uint32_t x = s;
    x = (x ^ (x << 7)) & 0xFFFFu;
    x ^= x >> 9;
    x = (x ^ (x << 8)) & 0xFFFFu;
    return (uint16_t)x;
}

int main(void)
{
    uint16_t want;
    unsigned long i, period;
    unsigned n;

    /* the start-up state, and the first values from it */
    CHECK(rnd_state == 0xACE1, "start state %04x", rnd_state);
    CHECK(reference(0xACE1) == 0xD30F, "the reference itself: %04x", reference(0xACE1));
    want = 0xACE1;
    for (i = 0; i < 1000; ++i) {
        uint16_t got = rnd16();
        want = reference(want);
        CHECK(got == want && rnd_state == want, "rnd16 #%lu: %04x, want %04x", i, got, want);
    }

    rnd_seed(0);
    CHECK(rnd_state == 0xACE1, "seed 0 gives %04x", rnd_state);
    rnd_seed(0x1234);
    CHECK(rnd_state == 0x1234, "seed 0x1234 gives %04x", rnd_state);

    for (i = 0, want = 0x1234; i < 1000; ++i) {
        want = reference(want);
        CHECK(rnd8() == (uint8_t)want, "rnd8 is the low byte of rnd16 (#%lu)", i);
    }

    for (n = 0; n < 256; ++n) {
        uint8_t got;
        rnd_seed((uint16_t)(n * 251u + 1u));
        want = reference(rnd_state);
        got = rnd_range((uint8_t)n);
        CHECK(got == (uint8_t)(((want & 0xFFu) * n) >> 8), "rnd_range(%u) = %u", n, got);
        CHECK(n ? got < n : got == 0, "rnd_range(%u) = %u is out of range", n, got);
    }

    rnd_seed(1);
    for (period = 1; period <= 70000ul && rnd16() != 1; ++period) ;
    CHECK(period == 65535ul, "period %lu", period);

    printf("rnd8: %lu checks, %lu failures\n", checks, failures);
    return failures != 0;
}
