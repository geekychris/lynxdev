/*
 * test_core.c - host tests for the Z80 core's C (and fixmath.h's C models of
 * the assembly), each against a reference computed independently on the host
 * (64-bit integers, libm). vectors.c then checks the Z80 assembly against the
 * same C, bit for bit, in z88dk-ticks.
 */
#include <math.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>

#include "fix88.h"
#include "fixmath.h"
#include "gridmove.h"
#include "hiscore.h"
#include "hiscore_cfg.h"
#include "inputmap.h"
#include "rnd.h"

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

static uint64_t seed = 0x9E3779B97F4A7C15ULL;
static uint32_t r32(void) { seed ^= seed << 13; seed ^= seed >> 7; seed ^= seed << 17; return (uint32_t)(seed >> 16); }
static int64_t floor_shift(int64_t v, int s) { return v >= 0 ? v >> s : -((-v + ((1LL << s) - 1)) >> s); }

/* input stubs for the editor */
static uint8_t in_press; static char in_letter;
uint8_t input_read(void) { return 0; }
uint8_t input_pressed(void) { return in_press; }
char input_letter(void) { return in_letter; }
char input_letter_pressed(void) { return in_letter; }

static void test_fix88(void)
{
    int32_t a, b;
    int i;
    for (i = 0; i < 256; i++) {
        long want = lround(sin(2.0 * M_PI * i / 256.0) * 256.0);
        CHECK(fix_sin_tab[i] == want, "fix_sin_tab[%d] = %d, want %ld", i, fix_sin_tab[i], want);
        CHECK(fix_cos(i) == fix_sin_tab[(i + 64) & 255], "fix_cos(%d)", i);
    }
    for (a = -32768; a < 32768; a += 97)
        for (b = -32768; b < 32768; b += 89)
            CHECK(fix_mul((fix8)a, (fix8)b) == (int16_t)floor_shift((int64_t)a * b, 8), "fix_mul(%d, %d)", a, b);
    for (i = 0; i < 200000; i++) {
        int16_t x = (int16_t)r32(), y = (int16_t)r32();
        if (!y) continue;
        CHECK(fix_div(x, y) == (fix8)(((int32_t)x * 256) / y), "fix_div(%d, %d)", x, y);
    }
    for (a = -300; a <= 300; a += 3)
        for (b = -300; b <= 300; b += 3) {
            double want, e;
            if (!a && !b) { CHECK(fix_atan2(0, 0) == 0, "fix_atan2(0, 0)"); continue; }
            want = atan2((double)a, (double)b) * 128.0 / M_PI;
            if (want < 0) want += 256.0;
            e = fabs(fix_atan2((int16_t)a, (int16_t)b) - want);
            if (e > 128) e = 256 - e;
            CHECK(e <= 2.0, "fix_atan2(%d, %d) = %d, want %.2f", a, b, fix_atan2((int16_t)a, (int16_t)b), want);
        }
    for (a = 0; a < 65536; a++)
        CHECK(isqrt16((uint16_t)a) == (uint16_t)floor(sqrt((double)a)), "isqrt16(%d)", a);
}

static void test_rnd(void)
{
    uint16_t s = 0xACE1, first, v;
    uint32_t n;
    int i;
    rnd_seed(0xACE1);
    for (i = 0; i < 1000; i++) {
        s ^= (uint16_t)(s << 7); s ^= (uint16_t)(s >> 9); s ^= (uint16_t)(s << 8);
        CHECK(rnd16() == s, "rnd16 step %d", i);
    }
    rnd_seed(0); first = rnd16();
    rnd_seed(1); CHECK(rnd16() == first, "rnd_seed(0) is rnd_seed(1)");
    rnd_seed(1); first = rnd16(); n = 1;
    while ((v = rnd16()) != first && n < 70000) { CHECK(v != 0, "rnd16 gave 0"); n++; }
    CHECK(n == 65535, "period %lu, want 65535", (unsigned long)n);
    CHECK(rnd_range(0) == 0, "rnd_range(0)");
    for (i = 1; i < 2000; i++) CHECK(rnd_range((uint16_t)i) < i, "rnd_range(%d)", i);
}

static void test_fixmath(void)
{
    int i;
    uint32_t v;
    for (i = 0; i < 300000; i++) {
        int16_t a = (int16_t)r32(), b = (int16_t)r32();
        int64_t p = (int64_t)a * b;
        CHECK(mul16(a, b) == p, "mul16");
        CHECK(mulq14(a, b) == (int16_t)floor_shift(p, 14), "mulq14(%d, %d)", a, b);
        CHECK(mulq8(a, b) == (int16_t)floor_shift(p, 8), "mulq8(%d, %d)", a, b);
        CHECK(muls(a, b) == (int16_t)(uint16_t)(uint32_t)p, "muls(%d, %d)", a, b);
        if (b && (a < 0 ? -a : a) <= (b < 0 ? -b : b) && !(a == -32768))
            CHECK(div_q14(a, b) == (int16_t)(((int64_t)a * 16384) / b), "div_q14(%d, %d)", a, b);
    }
    for (i = 0; i < 300000; i++) {
        v = r32() >> (r32() % 32);
        CHECK(isqrt32(v) == (uint16_t)floorl(sqrtl((long double)v)), "isqrt32(%lu)", (unsigned long)v);
    }
    for (v = 0; v < 70000; v++) CHECK(isqrt32(v) == (uint16_t)floor(sqrt((double)v)), "isqrt32(%lu)", (unsigned long)v);
    CHECK(isqrt32(0xFFFFFFFFul) == 65535, "isqrt32(max)");
    for (i = 0; i < 256; i++) {
        long want = lround(sin(2.0 * M_PI * i / 256.0) * 16384.0);
        CHECK(fix_sin14(i) == want, "fix_sin14_tab[%d] = %d, want %ld", i, fix_sin14(i), want);
        CHECK(fix_cos14(i) == fix_sin14_tab[(i + 64) & 255], "fix_cos14(%d)", i);
    }
    /* rot2d: x' = (x cos - y sin) sx, y' = (x sin + y cos) sy, to within one unit of the real value */
    for (i = 0; i < 20000; i++) {
        uint8_t ang = (uint8_t)r32();
        int16_t sx = (int16_t)(r32() % 400), sy = (int16_t)(r32() % 400);
        int8_t in[2], out[2];
        double c = cos(2 * M_PI * ang / 256), s = sin(2 * M_PI * ang / 256), wx, wy;
        in[0] = (int8_t)((int)(r32() % 31) - 15); in[1] = (int8_t)((int)(r32() % 31) - 15);
        rot2d_set(ang, sx, sy);
        rot2d(in, out, 1);
        wx = (in[0] * c - in[1] * s) * sx / 256.0;
        wy = (in[0] * s + in[1] * c) * sy / 256.0;
        if (fabs(wx) < 127 && fabs(wy) < 127)
            CHECK(fabs(out[0] - wx) <= 1.0 && fabs(out[1] - wy) <= 1.0, "rot2d(%d,%d @%u %d %d) = %d,%d want %.2f,%.2f",
                  in[0], in[1], ang, sx, sy, out[0], out[1], wx, wy);
    }
}

static uint8_t all_open(int16_t x, int16_t y) { (void)x; (void)y; return 1; }
static uint8_t only_down(int16_t x, int16_t y) { (void)x; return y == 6; }

static void test_gridmove(void)
{
    grid_body b;
    int i, centres = 0;
    grid_place(&b, 3, 5);
    CHECK(b.pixel_x == 24 && b.pixel_y == 40 && grid_centered(&b), "grid_place");
    /* 1.75 units a call to the right: every tile centre is stopped on */
    for (i = 0; i < 64; i++) {
        grid_move(&b, GRID_RIGHT, 448, 0);
        if (grid_centered(&b)) centres++;
        CHECK(b.tile_x == (b.pixel_x + 4) / 8, "tile_x");
    }
    CHECK(centres == (b.pixel_x - 24) / 8, "centres %d over %d px", centres, b.pixel_x - 24);
    /* wrap */
    grid_place(&b, 27, 5);
    for (i = 0; i < 40; i++) grid_move(&b, GRID_RIGHT, 512, 224);
    CHECK(b.pixel_x < 224, "wrapped right (x %d)", b.pixel_x);
    grid_place(&b, 0, 5);
    for (i = 0; i < 8; i++) grid_move(&b, GRID_LEFT, 512, 224);
    CHECK(b.pixel_x > 0, "wrapped left (x %d)", b.pixel_x);
    CHECK(grid_dist2(0, 0, 3, 4) == 25 && grid_dist2(-100, 0, 27, 0) == 127 * 127, "grid_dist2");
    /* nearest to the target, never reverse, ties up, left, down, right */
    CHECK(grid_choose(5, 5, GRID_RIGHT, 5, 0, all_open) == GRID_UP, "choose up");
    CHECK(grid_choose(5, 5, GRID_RIGHT, 0, 5, all_open) == GRID_UP, "no reverse: tie up/down -> up");
    CHECK(grid_choose(5, 5, GRID_UP, 9, 5, all_open) == GRID_RIGHT, "choose right");
    CHECK(grid_choose(5, 5, GRID_RIGHT, 5, 0, only_down) == GRID_DOWN, "only open");
}

static void test_hiscore(void)
{
    static const char *def[HS_ENTRIES] = HS_DEFAULT_NAMES;
    hs_editor e;
    int i;
    hs_init(100);
    for (i = 0; i < HS_ENTRIES; i++)
        CHECK(!strcmp(hs_table[i].name, def[i]) && hs_table[i].score == 100u * (HS_ENTRIES - i), "hs_init %d", i);
    CHECK(hs_rank(501) == 0 && hs_rank(500) == 1 && hs_rank(350) == 2 && hs_rank(100) == -1, "hs_rank");
    hs_insert(2, "ZZZ", 350);
    CHECK(!strcmp(hs_table[2].name, "ZZZ") && hs_table[2].score == 350 && hs_table[3].score == 300 &&
          hs_table[4].score == 200, "hs_insert");
    hs_insert(-1, "QQQ", 1); hs_insert(HS_ENTRIES, "QQQ", 1);
    CHECK(hs_table[4].score == 200, "hs_insert out of range");
    hs_edit_begin(&e);
    CHECK(!strcmp(e.name, "AAA") && e.pos == 0, "hs_edit_begin");
    in_letter = 0; in_press = IN_DOWN;
    CHECK(hs_edit_step(&e) == HS_EDIT_CHANGED && e.name[0] == 'Z', "down wraps A -> Z");
    in_press = IN_UP;
    CHECK(hs_edit_step(&e) == HS_EDIT_CHANGED && e.name[0] == 'A', "up wraps Z -> A");
    in_press = IN_FIRE;
    CHECK(hs_edit_step(&e) == (HS_EDIT_CHANGED | HS_EDIT_TAKEN) && e.pos == 1, "fire takes");
    in_press = IN_UP; in_letter = 'Q';
    CHECK(hs_edit_step(&e) == (HS_EDIT_CHANGED | HS_EDIT_TAKEN) && e.name[1] == 'Q', "a letter wins");
    in_letter = 'X'; in_press = 0;
    CHECK(hs_edit_step(&e) == (HS_EDIT_CHANGED | HS_EDIT_TAKEN | HS_EDIT_DONE) && !strcmp(e.name, "AQX"), "done");
    CHECK(hs_edit_step(&e) == HS_EDIT_DONE, "stays done");
}

int main(void)
{
    test_fix88();
    test_rnd();
    test_fixmath();
    test_gridmove();
    test_hiscore();
    printf("z80 core host tests: %lu checks, %lu failures\n", checks, failures);
    return failures ? 1 : 0;
}
