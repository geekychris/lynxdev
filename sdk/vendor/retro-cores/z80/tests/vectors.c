/*
 * vectors.c - the Z80 core's results on a fixed set of inputs, one checksum
 * line per routine. Built twice by the Makefile: with the host cc (the C
 * paths: fix88.c, rnd.c, hiscore.c and fixmath.h's inline models of the asm)
 * and, when the toolchain image or z88dk is there, with zcc +test, linking
 * the real Z80 sources (fixmath.asm, fixmath_isqrt.asm, fixmath_muls.asm,
 * rot2d.asm, gridmove_s.asm) and run in z88dk-ticks. The two outputs must be
 * identical: the assembly gives the C model's results bit for bit.
 */
#include <stdint.h>
#include <stdio.h>
#include <string.h>

#include "fix88.h"
#include "fixmath.h"
#include "gridmove.h"
#include "hiscore.h"
#include "inputmap.h"
#include "rnd.h"

static uint32_t h;
static void mix(uint32_t v) { h = ((h << 5) | (h >> 27)) ^ v; h += 0x9E37u; }
static void out(const char *name) { printf("%s %08lx\n", name, (unsigned long)h); h = 0x12345678u; }

/* a generator of its own (not rnd16, which is under test) */
static uint16_t g = 1;
static uint16_t gen(void) { g ^= g << 13 >> 0; g = (uint16_t)(g * 25173u + 13849u); return g; }
static int16_t sgen(void) { uint16_t r = gen(); return (int16_t)(r >> (gen() & 15)) * ((r & 1) ? -1 : 1); }

/* input stubs for hiscore.c's editor */
static uint8_t in_press; static char in_letter;
uint8_t input_read(void) { return 0; }
uint8_t input_pressed(void) { return in_press; }
char input_letter(void) { return in_letter; }
char input_letter_pressed(void) { return in_letter; }

static uint8_t open_fn(int16_t x, int16_t y) { return (uint8_t)(((x * 7 + y * 3) & 5) != 0); }

int main(void)
{
    uint16_t i;
    int16_t a, b;
    h = 0x12345678u;

    for (i = 0; i < 256; i++) { mix((uint16_t)fix_sin(i)); mix((uint16_t)fix_cos(i)); }
    out("fix_sin");
    for (i = 0; i < 3000; i++) { a = sgen(); b = sgen(); mix((uint16_t)fix_mul(a, b)); }
    out("fix_mul");
    for (i = 0; i < 3000; i++) { a = sgen(); b = sgen(); if (!b) b = 1; mix((uint16_t)fix_div(a, b)); }
    out("fix_div");
    for (i = 0; i < 3000; i++) { a = sgen(); b = sgen(); mix(fix_atan2(a, b)); }
    out("fix_atan2");
    for (i = 0; i < 4000; i++) mix(isqrt16((uint16_t)(i * 17u)));
    mix(isqrt16(65535u));
    out("isqrt16");

    rnd_seed(0); mix(rnd16());
    rnd_seed(0xACE1);
    for (i = 0; i < 2000; i++) mix(rnd16());
    for (i = 0; i < 500; i++) mix(rnd_range(i));
    out("rnd");

    for (i = 0; i < 3000; i++) { a = sgen(); b = sgen(); mix((uint32_t)mul16(a, b)); }
    mix((uint32_t)mul16(-32768, -32768)); mix((uint32_t)mul16(-32768, 32767));
    out("mul16");
    for (i = 0; i < 3000; i++) { a = sgen(); b = sgen(); mix((uint16_t)mulq14(a, b)); }
    out("mulq14");
    for (i = 0; i < 3000; i++) { a = sgen(); b = sgen(); mix((uint16_t)mulq8(a, b)); }
    out("mulq8");
    for (i = 0; i < 3000; i++) { a = sgen() >> 7; b = sgen(); mix((uint16_t)muls(a, b)); }
    out("muls");
    for (i = 0; i < 3000; i++) {
        uint32_t v = ((uint32_t)gen() << 16 | gen()) >> (gen() & 31);
        mix(isqrt32(v)); mix(isqrt32_fast(v));
    }
    mix(isqrt32(0xFFFFFFFFul)); mix(isqrt32_fast(0xFFFFFFFFul)); mix(isqrt32(0)); mix(isqrt32_fast(0));
    out("isqrt32");
    for (i = 0; i < 3000; i++) {
        b = sgen(); if (!b) b = 1;
        a = (int16_t)(sgen() % b);
        mix((uint16_t)div_q14(a, b));
    }
    out("div_q14");
    for (i = 0; i < 256; i++) { mix((uint16_t)fix_sin14(i)); mix((uint16_t)fix_cos14(i)); }
    out("fix_sin14");
    {
        int8_t in[32], o[32];
        uint8_t k;
        for (i = 0; i < 300; i++) {
            for (k = 0; k < 32; k++) in[k] = (int8_t)((int16_t)(gen() % 31) - 15);
            {   /* one call per statement: argument order is unspecified (sdcc goes right to left) */
                uint8_t an = (uint8_t)gen();
                int16_t sx = (int16_t)(gen() % 512);
                int16_t sy = (int16_t)(gen() % 512);
                rot2d_set(an, sx, sy);
            }
            rot2d(in, o, 16);
            for (k = 0; k < 32; k++) mix((uint8_t)o[k]);
        }
    }
    out("rot2d");
    {
        grid_body body;
        int8_t dir = GRID_RIGHT;
        grid_place(&body, 3, 4);
        for (i = 0; i < 3000; i++) {
            if (grid_centered(&body)) {
                int16_t gx = (int16_t)(gen() % 28);
                int16_t gy = (int16_t)(gen() % 31);
                dir = grid_choose(body.tile_x, body.tile_y, dir, gx, gy, open_fn);
            }
            grid_move(&body, (i % 97) == 0 ? GRID_NONE : dir, (int16_t)(64 + gen() % 700), (i & 1) ? 224 : 0);
            mix((uint16_t)body.tile_x); mix((uint16_t)body.tile_y); mix((uint16_t)body.pixel_x);
            mix((uint16_t)body.pixel_y); mix((uint16_t)body.sub_x); mix((uint16_t)body.sub_y);
        }
        for (i = 0; i < 500; i++) {
            int16_t x1 = sgen() % 100, y1 = sgen() % 100, x2 = sgen() % 27, y2 = sgen() % 27;
            mix(grid_dist2(x1, y1, x2, y2));
        }
    }
    out("gridmove");
    {
        hs_editor e;
        uint8_t k;
        hs_init(1000);
        for (i = 0; i < 40; i++) {
            uint32_t s = (uint32_t)gen() * 3u;
            int8_t p = hs_rank(s);
            mix((uint8_t)p);
            hs_edit_begin(&e);
            for (k = 0; k < 8; k++) {
                uint16_t r = gen();
                in_letter = (r & 3) == 0 ? (char)('A' + r % 26) : 0;
                in_press = (uint8_t)(r >> 8) & (IN_UP | IN_DOWN | IN_FIRE | IN_START);
                mix(hs_edit_step(&e)); mix((uint8_t)e.name[0]); mix((uint8_t)e.name[1]); mix((uint8_t)e.name[2]);
                mix(e.pos);
            }
            hs_insert(p, e.name, s);
        }
        for (k = 0; k < HS_ENTRIES; k++) {
            mix((uint8_t)hs_table[k].name[0]); mix((uint8_t)hs_table[k].name[1]);
            mix((uint8_t)hs_table[k].name[2]); mix((uint8_t)hs_table[k].name[3]); mix(hs_table[k].score);
        }
    }
    out("hiscore");
    printf("vectors done\n");  /* (ticks adds a blank line at exit: the Makefile drops it) */
    return 0;
}
