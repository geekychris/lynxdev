/*
 * capstest - every hook of the caps.h backend (sdk/src/caps.c). It walks
 * through numbered states, logging each, and test.py checks the screen and the
 * audio registers at each.
 */
#include <stdint.h>
#include "lynxcaps.h"
#include "lynxsnd.h"
#include "lynxlog.h"

/* 8 x 8 literal sprite data, 4 bpp: every pixel pen 2 (tile), pen 3 (shape) */
#define LINE(p) 6, p, p, p, p, 0
static const uint8_t solid[] = {
    LINE(0x22), LINE(0x22), LINE(0x22), LINE(0x22), LINE(0x22), LINE(0x22), LINE(0x22), LINE(0x22), 0
};
static const uint8_t block[] = {
    8, 8, 4,
    LINE(0x33), LINE(0x33), LINE(0x33), LINE(0x33), LINE(0x33), LINE(0x33), LINE(0x33), LINE(0x33), 0
};

/* draw the next frame and show it */
static void frame(void)
{
    caps_frame_wait();
    caps_sprite_commit();
    caps_flip();
}

/* the same tile in both buffers' maps */
static void both(uint8_t col, uint8_t row, uint8_t tile, uint8_t colour)
{
    caps_tile_put(col, row, tile, colour);
    frame();
    caps_tile_put(col, row, tile, colour);
}

/* announce a state and hold it: the screen on show does not change */
static void step(char name)
{
    uint8_t i;
    lynx_log("capstest: step %c draw=%u\n", name, caps_draw_buffer());
    for (i = 0; i < 20; ++i) caps_frame_wait();
}

int main(void)
{
    const caps_info *q;
    uint8_t i, ones;
    uint16_t before;

    caps_init();
    q = caps_query();
    lynx_log("capstest: caps %04x %ux%u hz=%u spr=%u\n", q->flags, q->width, q->height, q->frame_hz, q->sprites);
    lynx_log("capstest: cells %ux%u map=%ux%u\n", q->tile_w, q->tile_h, q->cols, q->rows);
    caps_tile_define(1, solid);

    /* A: tiles, one recoloured, and puts that must be ignored */
    both(0, 0, 1, 0);
    both(2, 1, 1, 0);
    both(4, 1, 1, 5);
    caps_tile_put(32, 0, 1, 0);
    caps_tile_put(0, 16, 1, 0);
    caps_tile_put(5, 5, 64, 0);
    lynx_log("capstest: tile get=%u %u %u\n", caps_tile_get(2, 1), caps_tile_get(3, 1), caps_tile_get(5, 5));
    frame();
    step('A');

    caps_scroll(1, 0);
    frame();
    step('B');
    caps_scroll(5, 3);
    frame();
    step('C');

    /* D: the far corner of the map */
    both(4, 1, 0, 0);
    both(13, 4, 1, 0);
    caps_tile_fill(31, 15, 5, 5, 1, 0);         /* clipped to one cell */
    frame();
    caps_tile_fill(31, 15, 5, 5, 1, 0);
    caps_scroll(1000, 1000);                    /* clamps to 96, 26 */
    frame();
    step('D');

    /* E, F: the two buffers differ by one tile */
    caps_scroll(0, 0);
    frame();
    caps_tile_put(5, 2, 1, 0);
    frame();
    caps_show(caps_draw_buffer());
    step('E');
    caps_show(caps_draw_buffer() ^ 1);
    step('F');

    /* G: a sprite does not move with the scroll, the tiles do */
    for (i = 0; i < 2; ++i) {
        caps_tile_fill(0, 0, 32, 16, 0, 0);
        caps_tile_put(2, 1, 1, 0);
        frame();
    }
    caps_sprite_shape(3, block);
    caps_sprite_set(0, 3, 20, 30, 0);
    caps_sprite_set(16, 3, 50, 50, 0);          /* no such sprite: ignored */
    caps_scroll(5, 3);
    frame();
    step('G');

    /* H: clipped at the top left and bottom right */
    for (i = 0; i < 2; ++i) {
        caps_tile_fill(0, 0, 32, 16, 0, 0);
        frame();
    }
    caps_scroll(0, 0);
    caps_sprite_set(0, 3, -4, -4, 0);
    caps_sprite_set(15, 3, 156, 98, 7);
    frame();
    step('H');

    /* I: collisions */
    caps_sprite_hits();
    caps_sprite_set(0, 3, 60, 60, 0);
    caps_sprite_set(15, 3, 64, 62, 0);
    frame();
    lynx_log("capstest: hits=%04x\n", caps_sprite_hits());
    caps_sprite_set(15, 3, 100, 62, 0);
    frame();
    lynx_log("capstest: apart=%04x\n", caps_sprite_hits());

    /* J: off screen and hidden */
    caps_sprite_set(0, 3, 200, 60, 0);
    caps_sprite_hide(15);
    frame();
    step('J');

    /* one frame per loop when on time */
    caps_frame_wait();
    before = caps_frame_count();
    ones = 0;
    for (i = 0; i < 50; ++i) {
        caps_sprite_commit();
        caps_flip();
        if (caps_frame_wait() == 1) ++ones;
    }
    lynx_log("capstest: pace ones=%u frames=%u\n", ones, caps_frame_count() - before);

    /* a flip right after a wait that waited: shown at the next blank */
    caps_frame_wait();
    caps_frame_wait();
    before = caps_frame_count();
    caps_flip();
    lynx_log("capstest: flip blanks=%u\n", caps_frame_count() - before);

    /* what a full screen of tiles costs (logged, not asserted) */
    caps_tile_fill(0, 0, 32, 16, 1, 0);
    caps_frame_wait();
    before = caps_frame_count();
    for (i = 0; i < 10; ++i) caps_sprite_commit();
    lynx_log("capstest: full screen commits=10 frames=%u\n", caps_frame_count() - before);

    /* sound */
    /* (the harness stops on a frame: one state of the sound per frame) */
    caps_note(0, 69, 10);
    lynx_log("capstest: note on\n");
    caps_frame_wait();
    caps_note(0, 20, 20);                       /* clamped: note 36, volume 15 */
    lynx_log("capstest: note low\n");
    caps_frame_wait();
    caps_note(0, 0, 10);
    lynx_log("capstest: note off active=%u\n", snd_active());
    caps_frame_wait();

    caps_frame_wait();
    caps_sfx(1, 60, CAPS_FX_NOISE, 3, 16, 0);   /* one volume step a frame */
    caps_sfx(2, 60, CAPS_FX_TONE, 15, 1, 8);    /* one semitone a frame */
    caps_sfx(3, 60, CAPS_FX_BUZZ, 3, 16, 0);
    lynx_log("capstest: sfx start active=%u\n", snd_active());
    caps_frame_wait();
    caps_sound_tick();                          /* already ticked this frame */
    caps_sound_tick();
    lynx_log("capstest: sfx one\n");
    caps_frame_wait();
    for (i = 0; i < 20; ++i) caps_frame_wait();
    caps_note(2, 0, 0);
    lynx_log("capstest: sfx end active=%u\n", snd_active());

    lynx_done();
    for (;;) caps_frame_wait();
}
