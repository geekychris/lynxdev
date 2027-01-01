/*
 * test_core.c - host tests for the 6502 core's C maths, each against a
 * reference computed independently on the host (64-bit integers, libm).
 *
 * Built twice by the Makefile: once as the host sees fix16.h (inline 64-bit
 * fmul/fdiv) and once with -DFIX16_6502_C, which compiles the exact C the
 * 6502 runs (fix16_model.h's 16 x 16 fmul and 48-step fdiv) and checks it bit
 * for bit against the 64-bit definition.
 */
#include <math.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>

#include "fix16.h"
#include "fix88.h"
#include "fixmath.h"
#include "rnd.h"
#include "vec3.h"

#ifndef M_PI
#define M_PI 3.14159265358979323846
#endif

static unsigned long checks, failures;

#define CHECK(cond, ...) do {                                           \
        checks++;                                                       \
        if (!(cond)) {                                                  \
            if (failures++ < 20) { printf("FAIL %s:%d: ", __FILE__, __LINE__); printf(__VA_ARGS__); printf("\n"); } \
        }                                                               \
    } while (0)

/* a test-local generator (not the one under test) */
static uint64_t seed = 0x9E3779B97F4A7C15ULL;
static uint32_t r32(void)
{
    seed ^= seed << 13; seed ^= seed >> 7; seed ^= seed << 17;
    return (uint32_t)(seed >> 16);
}
static int32_t rs32(void) { return (int32_t)r32(); }

/* a spread of 32-bit values: edges, small, large, random of every width */
static int32_t sample32(unsigned i)
{
    static const int32_t edge[] = { 0, 1, -1, 2, -2, 255, 256, -256, 65535, 65536, -65536, 65537,
                                    0x7FFF, 0x8000, -0x8000, 0x10000, 0x7FFFFFFF, -0x7FFFFFFF,
                                    (int32_t)0x80000000u, 1608, 46341, -46341, 411775, 683565276 };
    unsigned n = sizeof edge / sizeof edge[0];
    if (i < n) return edge[i];
    return rs32() >> (r32() % 32);
}

static int64_t floor_shift(int64_t v, int s) { return v >= 0 ? v >> s : -((-v + ((1LL << s) - 1)) >> s); }

/* ------------------------------------------------------------ 8.8 */

static void test_fix88(void)
{
    int i;
    int32_t a, b;
    for (i = 0; i < 256; i++) {
        long want = lround(sin(2.0 * M_PI * i / 256.0) * 256.0);
        CHECK(fix_sin_tab[i] == want, "fix_sin_tab[%d] = %d, want %ld", i, fix_sin_tab[i], want);
        CHECK(fix_cos(i) == fix_sin_tab[(i + 64) & 255], "fix_cos(%d)", i);
    }
    for (a = -32768; a < 32768; a += 97)
        for (b = -32768; b < 32768; b += 89) {
            int16_t want = (int16_t)floor_shift((int64_t)a * b, 8);
            CHECK(fix_mul((fix8)a, (fix8)b) == want, "fix_mul(%d, %d)", a, b);
        }
    for (i = 0; i < 200000; i++) {
        int16_t x = (int16_t)r32(), y = (int16_t)r32();
        if (!y) continue;
        /* C division truncates toward zero, as cc65's long division does */
        CHECK(fix_div(x, y) == (fix8)(((int32_t)x * 256) / y), "fix_div(%d, %d)", x, y);
    }
    for (a = -300; a <= 300; a += 3)
        for (b = -300; b <= 300; b += 3) {
            double want, e;
            if (!a && !b) { CHECK(fix_atan2(0, 0) == 0, "fix_atan2(0, 0)"); continue; }
            want = atan2((double)a, (double)b) * 128.0 / M_PI;
            if (want < 0) want += 256.0;
            /* the table is indexed by the ratio in truncated 1/32 steps: within 2 units */
            e = fix_atan2((int16_t)a, (int16_t)b) - want;
            if (e > 128) e -= 256;
            if (e < -128) e += 256;
            CHECK(fabs(e) < 2.0, "fix_atan2(%d, %d) = %u, want ~%.2f", a, b, fix_atan2((int16_t)a, (int16_t)b), want);
        }
    CHECK(fix_atan2(0, 10) == 0 && fix_atan2(10, 0) == 64 && fix_atan2(0, -10) == 128 && fix_atan2(-10, 0) == 192,
          "fix_atan2 axes");
}

static void test_isqrt(void)
{
    uint32_t v;
    unsigned i;
    for (v = 0; v < 65536; v++) {
        uint32_t r = isqrt16((uint16_t)v);
        CHECK(r * r <= v && (r + 1) * (r + 1) > v, "isqrt16(%u) = %u", (unsigned)v, (unsigned)r);
    }
    for (i = 0; i < 300000; i++) {
        uint64_t x = i < 4 ? (uint64_t)(i == 0 ? 0 : i == 1 ? 1 : i == 2 ? 0xFFFFFFFFu : 0xFFFE0001u) : (uint64_t)(r32() >> (r32() % 32));
        uint64_t r = isqrt32((uint32_t)x), q = a3_isqrt((uint32_t)x);
        CHECK(r * r <= x && (r + 1) * (r + 1) > x, "isqrt32(%llu) = %llu", (unsigned long long)x, (unsigned long long)r);
        CHECK(q == r, "a3_isqrt(%llu) = %llu, isqrt32 %llu", (unsigned long long)x, (unsigned long long)q, (unsigned long long)r);
    }
}

/* ------------------------------------------------------------ random */

static void test_rnd(void)
{
    uint16_t s = 0xACE1, first, v;
    unsigned long n;
    int i;
    /* the state before any seed: the reference sequence from 0xACE1 */
    for (i = 0; i < 1000; i++) {
        s ^= (uint16_t)(s << 7); s ^= (uint16_t)(s >> 9); s ^= (uint16_t)(s << 8);
        v = rnd16();
        CHECK(v == s, "rnd16 step %d = %04X, want %04X", i, v, s);
    }
    rnd_seed(0);
    CHECK(rnd16() == (uint16_t)(1 ^ (1 << 7) ^ ((1 ^ (1 << 7)) >> 9) ^ (uint16_t)((1 ^ (1 << 7) ^ ((1 ^ (1 << 7)) >> 9)) << 8)),
          "rnd_seed(0) behaves as rnd_seed(1)");
    /* full period: 65535 distinct non-zero states */
    rnd_seed(1);
    first = rnd16();
    for (n = 1; n < 70000; n++) if (rnd16() == first) break;
    CHECK(n == 65535, "xorshift16 period %lu, want 65535", n);
    rnd_seed(1234);
    for (i = 0; i < 20000; i++) {
        uint16_t m = (uint16_t)(1 + i % 300);
        CHECK(rnd_range(m) < m, "rnd_range(%u)", m);
    }
    CHECK(rnd_range(0) == 0, "rnd_range(0)");
}

/* ------------------------------------------------------------ 16.16 */

static void test_fix16(void)
{
    unsigned i;
    for (i = 0; i < 2000000; i++) {
        int32_t a = sample32(i % 4096 < 24 ? i % 4096 : 100), b = sample32(i / 4096 < 24 ? i / 4096 : 100);
        fix want_m = (fix)(uint32_t)(((int64_t)a * b) >> 16);
        CHECK(fmul(a, b) == want_m, "fmul(%d, %d) = %d, want %d", a, b, fmul(a, b), want_m);
        if (b && !(a == (int32_t)0x80000000u)) {
            int64_t q = ((int64_t)a * 65536) / b;
            if (q >= INT32_MIN && q <= INT32_MAX)
                CHECK(fdiv(a, b) == (fix)q, "fdiv(%d, %d) = %d, want %lld", a, b, fdiv(a, b), (long long)q);
        }
        CHECK(a3_angle(a) == (int16_t)(((int64_t)a * 683565276LL) >> 32), "a3_angle(%d)", a);
    }
    for (i = 0; i < 256; i++) {
        long want = lround(sin(2.0 * M_PI * i / 256.0) * 65536.0);
        CHECK(labs(a3_sin_tab[i] - want) <= 1, "a3_sin_tab[%u] = %d, want %ld", i, a3_sin_tab[i], want);
    }
    for (i = 0; i < 65536; i += 7) {
        double want = sin(2.0 * M_PI * i / 65536.0) * 65536.0;
        CHECK(fabs(a3_sin((uint16_t)i) - want) <= 12.0, "a3_sin(%u) = %d, want %.1f", i, a3_sin((uint16_t)i), want);
        CHECK(a3_cos((uint16_t)i) == a3_sin((uint16_t)(i + 16384)), "a3_cos(%u)", i);
    }
    for (i = 0; i < 100000; i++) {
        fix a = (fix)(r32() & 0x7FFFFFFF) >> (r32() % 31);
        double want = sqrt(a / 65536.0) * 65536.0;
        fix got = fsqrt(a);
        CHECK(fabs(got - want) <= want * 1e-3 + 256.0, "fsqrt(%d) = %d, want %.1f", a, got, want);
    }
    CHECK(fsqrt(0) == 0 && fsqrt(-5) == 0 && fsqrt(FONE) == FONE && fsqrt(FROMI(4)) == FROMI(2), "fsqrt edges");
    for (i = 0; i < 100000; i++) {
        fix x = rs32() >> (r32() % 31 + 1), y = rs32() >> (r32() % 31 + 1), z = rs32() >> (r32() % 31 + 1);
        double w2 = hypot((double)x, (double)y), w3 = sqrt((double)x * x + (double)y * y + (double)z * z);
        fix g2 = fhypot(x, y), g3 = fhypot3(x, y, z);
        CHECK(fabs(g2 - w2) <= w2 * 1e-3 + 2.0, "fhypot(%d, %d) = %d, want %.1f", x, y, g2, w2);
        CHECK(fabs(g3 - w3) <= w3 * 1e-3 + 2.0, "fhypot3(%d, %d, %d) = %d, want %.1f", x, y, z, g3, w3);
    }
    for (i = 0; i < 100000; i++) {
        fix y = rs32() >> (r32() % 24 + 8), x = rs32() >> (r32() % 24 + 8);
        double want = atan2((double)y, (double)x) * 65536.0;
        fix got = fatan2(y, x);
        if (!x && !y) { CHECK(got == 0, "fatan2(0, 0)"); continue; }
        /* the table interpolates in 1/16 steps: ~1e-3 rad */
        CHECK(fabs(got - want) <= 64.0, "fatan2(%d, %d) = %d, want %.1f", y, x, got, want);
    }
    for (i = 0; i <= 256; i++) {
        fix x = (fix)(((int32_t)i - 128) * 512);          /* -1..1 */
        double want = asin(x / 65536.0) * 65536.0;
        CHECK(fabs(fasin(x) - want) <= 64.0 + (abs((int)i - 128) > 120 ? 2000.0 : 0.0), "fasin(%d) = %d, want %.1f", x, fasin(x), want);
    }
    for (i = 0; i < 20 * 256; i++) {
        fix x = (fix)i * 256;                             /* 0..20 in 1/256 steps */
        double want = exp(-x / 65536.0) * 65536.0;
        /* a 3-term series on x mod ln 2 (the engine's): under 2% relative, worst near ln 2 */
        CHECK(fabs(fexp_neg(x) - want) <= want * 2e-2 + 4.0, "fexp_neg(%d) = %d, want %.1f", x, fexp_neg(x), want);
    }
    CHECK(fexp_neg(0) == FONE && fexp_neg(-FONE) == FONE && fexp_neg(FROMI(21)) == 0, "fexp_neg edges");
    for (i = 0; i < 200000; i++) {
        fix a = rs32() >> (r32() % 16 + 8);
        double want = sin(a / 65536.0) * 65536.0;
        CHECK(fabs(fsin(a) - want) <= 24.0, "fsin(%d) = %d, want %.1f", a, fsin(a), want);
        want = cos(a / 65536.0) * 65536.0;
        CHECK(fabs(fcos(a) - want) <= 24.0, "fcos(%d) = %d, want %.1f", a, fcos(a), want);
    }
}

/* ------------------------------------------------------------ multiplies and vectors */

static void test_mul_and_vec3(void)
{
    unsigned i;
    for (i = 0; i < 200000; i++) {
        int16_t a = (int16_t)r32(), b = (int16_t)r32();
        CHECK(mulq8(a, b) == (int16_t)floor_shift((int64_t)a * b, 8), "mulq8(%d, %d)", a, b);
        CHECK(mulq14(a, b) == (int16_t)floor_shift((int64_t)a * b, 14), "mulq14(%d, %d)", a, b);
        CHECK(mul16(a, b) == (int32_t)a * b, "mul16(%d, %d)", a, b);
        CHECK(mulu16((uint16_t)a, (uint16_t)b) == (uint32_t)(uint16_t)a * (uint16_t)b, "mulu16");
#ifndef RC6502_C_MUL
        CHECK(mul8((uint8_t)a, (uint8_t)b) == (unsigned)(uint8_t)a * (uint8_t)b, "mul8");
#endif
    }
    for (i = 0; i < 200000; i++) {
        vec3 a, b, r, m[3];
        int64_t d;
        v3_set(&a, (int16_t)r32(), (int16_t)r32(), (int16_t)r32());
        v3_set(&b, (int16_t)r32(), (int16_t)r32(), (int16_t)r32());
        d = (int64_t)a.x * b.x + (int64_t)a.y * b.y + (int64_t)a.z * b.z;
        CHECK(v3_dot32(&a, &b) == (int32_t)(uint32_t)d, "v3_dot32");
        CHECK(v3_dot(&a, &b) == (int16_t)((int32_t)(uint32_t)d >> 14), "v3_dot");
        v3_cross(&r, &a, &b);
        CHECK(r.x == (int16_t)((int32_t)(uint32_t)((int64_t)a.y * b.z - (int64_t)a.z * b.y) >> 14) &&
              r.y == (int16_t)((int32_t)(uint32_t)((int64_t)a.z * b.x - (int64_t)a.x * b.z) >> 14) &&
              r.z == (int16_t)((int32_t)(uint32_t)((int64_t)a.x * b.y - (int64_t)a.y * b.x) >> 14), "v3_cross");
        v3_scale(&r, &a, b.x);
        CHECK(r.x == (int16_t)floor_shift((int64_t)a.x * b.x, 14) && r.y == (int16_t)floor_shift((int64_t)a.y * b.x, 14) &&
              r.z == (int16_t)floor_shift((int64_t)a.z * b.x, 14), "v3_scale");
        m[0] = a; m[1] = b; v3_set(&m[2], 16384, 0, 0);
        v3_mat(&r, m, &b);
        CHECK(r.x == v3_dot(&a, &b) && r.y == v3_dot(&b, &b) && r.z == (int16_t)((16384L * b.x) >> 14), "v3_mat");
        /* r may alias an input */
        r = a; v3_cross(&r, &r, &b);
        { vec3 t; v3_cross(&t, &a, &b); CHECK(t.x == r.x && t.y == r.y && t.z == r.z, "v3_cross aliasing"); }
        if (!v3_zero(&a)) {
            double len;
            v3_norm(&r, &a);
            len = sqrt((double)r.x * r.x + (double)r.y * r.y + (double)r.z * r.z);
            CHECK(fabs(len - 16384.0) <= 40.0, "v3_norm(%d, %d, %d) length %.1f", a.x, a.y, a.z, len);
            /* the direction is kept: the cross product with the input is ~0 */
            {
                double cx = (double)a.y * r.z - (double)a.z * r.y, cy = (double)a.z * r.x - (double)a.x * r.z,
                       cz = (double)a.x * r.y - (double)a.y * r.x, la = sqrt((double)a.x * a.x + (double)a.y * a.y + (double)a.z * a.z);
                CHECK(sqrt(cx * cx + cy * cy + cz * cz) / (la * 16384.0) < 4e-3, "v3_norm direction (%d, %d, %d)", a.x, a.y, a.z);
            }
        }
    }
    {
        vec3 z, r;
        v3_set(&z, 0, 0, 0);
        v3_norm(&r, &z);
        CHECK(r.x == 0 && r.y == V3_ONE && r.z == 0, "v3_norm(0) = (0, 1, 0)");
        v3_norm32(&r, 3000000L, 0, -4000000L);
        CHECK(abs(r.x - 9830) <= 8 && r.y == 0 && abs(r.z + 13107) <= 8, "v3_norm32 (%d, %d, %d)", r.x, r.y, r.z);
        v3_set(&z, 1, 0, 0);
        v3_norm(&r, &z);
        CHECK(r.x == V3_ONE && r.y == 0 && r.z == 0, "v3_norm(1, 0, 0) = (%d, %d, %d)", r.x, r.y, r.z);
    }
}

int main(void)
{
    test_fix88();
    test_isqrt();
    test_rnd();
    test_fix16();
    test_mul_and_vec3();
#if defined RC6502_C_MUL
    printf("6502 core host tests (RC6502_C_MUL, fixmath.c's C multiplies): %lu checks, %lu failures\n", checks, failures);
#elif defined FIX16_6502_C
    printf("6502 core host tests (FIX16_6502_C, the 6502's fmul/fdiv): %lu checks, %lu failures\n", checks, failures);
#else
    printf("6502 core host tests (host fix16.h): %lu checks, %lu failures\n", checks, failures);
#endif
    return failures ? 1 : 0;
}
