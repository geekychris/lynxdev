/*
 * debugtest - a small program for the DevBench debugger tests.
 *
 *   main -> level1 -> level2 -> asm_bump (asm, bump.s)
 *
 * `counter` is a global the watchpoint tests use; `message` is a string the
 * disassembler classifies as data. The loop runs 5 rounds and then signals
 * lynx_done(), so a test can also just run to completion.
 *
 * Keep the line numbers stable: tests/test_debugger.py refers to them
 * (the markers LINE_xxx below are looked up by text, not by number).
 */
#include "lynxgame.h"

uint16_t counter;
const char message[] = "DEBUGTEST";
uint8_t table[4] = { 1, 2, 3, 4 };

extern void asm_bump(void);

static uint8_t level2(uint8_t n)
{
    uint8_t r;
    r = n + 1;                          /* LINE_L2_BODY */
    asm_bump();                         /* LINE_L2_CALL */
    return r;                           /* LINE_L2_RET */
}

static uint8_t level1(uint8_t n)
{
    uint8_t v;
    v = level2(n);                      /* LINE_L1_CALL */
    v = v + table[n & 3];               /* LINE_L1_AFTER */
    return v;
}

int main(void)
{
    uint8_t i, total = 0;

    gfx_init();
    gfx_clear(COLOR_DARKGREY);
    gfx_text_centre(40, COLOR_WHITE, message);
    gfx_present();
    lynx_log("debugtest: ready\n");

    for (i = 0; i < 5; ++i) {
        total += level1(i);             /* LINE_MAIN_CALL */
        lynx_log("debugtest: round i=%u counter=%u total=%u\n", i, counter, total);
        gfx_present();
    }
    lynx_log("debugtest: done total=%u\n", total);
    lynx_done();
    for (;;)
        gfx_present();
}
