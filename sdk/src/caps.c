/* lynxcaps.h: caps.h on Suzy sprites, the TGI driver's two buffers and Mikey. */
#include <string.h>
#include <tgi.h>
#include "lynxgfx.h"
#include "lynxspr.h"
#include "lynxsnd.h"
#include "lynxcaps.h"

#define VOICES   4
#define NOTE_LO  36
#define NOTE_HI  107
#define ACROSS   (LYNX_SCREEN_W / 8 + 1)          /* cells a row can show */

static const caps_info info = {
    CAPS_HW_SPRITES | CAPS_HW_BLITTER | CAPS_DOUBLE_BUFFER | (VOICES << 8),
    LYNX_SCREEN_W, LYNX_SCREEN_H, 60, LYNXCAPS_SPRITES, 8, 8, LYNXCAPS_COLS, LYNXCAPS_ROWS
};

/* MIDI 36..107: clock select << 8 | timer reload (SND_PERIOD of the exact pitch) */
static const uint16_t periods[NOTE_HI - NOTE_LO + 1] = {
    0x5EE, 0x5E0, 0x5D4, 0x5C8, 0x5BD, 0x5B2, 0x5A8, 0x59E, 0x595, 0x58D, 0x585, 0x4FC,
    0x4EE, 0x4E0, 0x4D4, 0x4C8, 0x4BD, 0x4B2, 0x4A8, 0x49E, 0x495, 0x48D, 0x485, 0x3FC,
    0x3EE, 0x3E0, 0x3D4, 0x3C8, 0x3BD, 0x3B2, 0x3A8, 0x39E, 0x395, 0x38D, 0x385, 0x2FC,
    0x2EE, 0x2E0, 0x2D4, 0x2C8, 0x2BD, 0x2B2, 0x2A8, 0x29E, 0x295, 0x28D, 0x285, 0x1FC,
    0x1EE, 0x1E0, 0x1D4, 0x1C8, 0x1BD, 0x1B2, 0x1A8, 0x19E, 0x195, 0x18D, 0x185, 0x0FC,
    0x0EE, 0x0E0, 0x0D4, 0x0C8, 0x0BD, 0x0B2, 0x0A8, 0x09E, 0x095, 0x08D, 0x085, 0x07E
};

static uint8_t draw;
static uint16_t waited;                            /* frame_count at the last caps_frame_wait */
static uint8_t scroll_x, scroll_y;

static uint8_t map[2][LYNXCAPS_ROWS][LYNXCAPS_COLS];
static uint8_t map_colour[2][LYNXCAPS_ROWS][LYNXCAPS_COLS];
static const uint8_t *tiles[LYNXCAPS_TILES];
static SCB_REHV_PAL row_scb[ACROSS];
static uint8_t row_scb_colour[ACROSS];             /* the colour each one's pens are set to */
static const uint8_t blank[ACROSS];

static const uint8_t *shapes[LYNXCAPS_SHAPES];
static uint8_t spr_shape[LYNXCAPS_SPRITES], spr_on[LYNXCAPS_SPRITES], spr_colour[LYNXCAPS_SPRITES];
static int16_t spr_x[LYNXCAPS_SPRITES], spr_y[LYNXCAPS_SPRITES];
static SCB_REHV_PAL spr_scb[LYNXCAPS_SPRITES];
static uint16_t hits;

/* effects: volume in sixteenths, pitch in eighths of a semitone */
static uint8_t fx_on[VOICES], fx_timbre[VOICES], fx_vol[VOICES], fx_decay[VOICES];
static uint16_t fx_pitch[VOICES];
static int8_t fx_sweep[VOICES];
static uint16_t ticked;

#pragma static-locals (on)

/* frame_count is two bytes that the vertical-blank interrupt changes: read it
   until two reads agree, so a carry between the bytes cannot tear it */
static uint16_t frames(void)
{
    uint16_t a, b;
    b = frame_count;
    do {
        a = b;
        b = frame_count;
    } while (a != b);
    return a;
}

void caps_init(void)
{
    uint8_t i;

    gfx_init();
    snd_init();
    /* both buffers cleared; show page 0, draw into page 1 */
    tgi_setviewpage(0);
    for (i = 0; i < 2; ++i) {
        tgi_setdrawpage(i);
        gfx_clear(0);
    }
    draw = 1;
    waited = ticked = frames();
    scroll_x = scroll_y = 0;
    hits = 0;
    memset(map, 0, sizeof map);
    memset(map_colour, 0, sizeof map_colour);
    memset(tiles, 0, sizeof tiles);
    memset(shapes, 0, sizeof shapes);
    memset(spr_on, 0, sizeof spr_on);
    memset(fx_on, 0, sizeof fx_on);
    for (i = 0; i < ACROSS; ++i) {
        spr_init(&row_scb[i], spr_pixel_data, 4);
        row_scb[i].sprctl0 = BPP_4 | TYPE_BACKNONCOLL;
        row_scb_colour[i] = 0;                     /* spr_init: identity pens */
    }
}

const caps_info *caps_query(void) { return &info; }

/* ------------------------------------------------------------ frame, buffers */

uint8_t caps_frame_wait(void)
{
    uint16_t now = frames();
    uint8_t n;

    if (now == waited) {
        frame_wait();
        now = frames();
    }
    n = (uint8_t)(now - waited);
    waited = now;
    caps_sound_tick();
    return n;
}

uint16_t caps_frame_count(void) { return frames(); }

uint8_t caps_draw_buffer(void) { return draw; }

void caps_flip(void)
{
    frame_wait();                                  /* the driver's view switch is immediate */
    tgi_setviewpage(draw);
    draw ^= 1;
    tgi_setdrawpage(draw);
}

void caps_show(uint8_t n)
{
    frame_wait();
    tgi_setviewpage(n & 1);
}

/* ------------------------------------------------------------ scroll, tiles */

void caps_scroll(uint16_t x, uint16_t y)
{
    scroll_x = x > LYNXCAPS_MAX_X ? LYNXCAPS_MAX_X : (uint8_t)x;
    scroll_y = y > LYNXCAPS_MAX_Y ? LYNXCAPS_MAX_Y : (uint8_t)y;
}

void caps_tile_define(uint8_t tile, const uint8_t *data)
{
    if (tile < LYNXCAPS_TILES) tiles[tile] = data;
}

void caps_tile_put(uint8_t col, uint8_t row, uint8_t tile, uint8_t colour)
{
    if (col >= LYNXCAPS_COLS || row >= LYNXCAPS_ROWS || tile >= LYNXCAPS_TILES) return;
    map[draw][row][col] = tile;
    map_colour[draw][row][col] = colour & 15;
}

uint8_t caps_tile_get(uint8_t col, uint8_t row)
{
    if (col >= LYNXCAPS_COLS || row >= LYNXCAPS_ROWS) return 0;
    return map[draw][row][col];
}

void caps_tile_fill(uint8_t col, uint8_t row, uint8_t w, uint8_t h, uint8_t tile, uint8_t colour)
{
    if (col >= LYNXCAPS_COLS || row >= LYNXCAPS_ROWS || tile >= LYNXCAPS_TILES) return;
    if (w > LYNXCAPS_COLS - col) w = LYNXCAPS_COLS - col;
    if (h > LYNXCAPS_ROWS - row) h = LYNXCAPS_ROWS - row;
    for (; h; --h, ++row) {
        memset(&map[draw][row][col], tile, w);
        memset(&map_colour[draw][row][col], colour & 15, w);
    }
}

static void set_colour(SCB_REHV_PAL *s, uint8_t colour)
{
    if (colour) spr_color(s, colour);
    else memcpy(s->penpal, spr_pens_identity, 8);
}

/* One chain of sprites per visible row of the map. */
static void draw_tiles(void)
{
    static int16_t at_x[ACROSS];
    uint8_t row, col, i, n, colour, across;
    int16_t x, y;
    const uint8_t *cells, *colours, *data;
    SCB_REHV_PAL *s;

    col = scroll_x >> 3;
    across = LYNXCAPS_COLS - col;
    if (across > ACROSS) across = ACROSS;
    x = -(int16_t)(scroll_x & 7);
    for (i = 0; i < across; ++i, x += 8) at_x[i] = x;
    y = -(int16_t)(scroll_y & 7);
    for (row = scroll_y >> 3; row < LYNXCAPS_ROWS && y < LYNX_SCREEN_H; ++row, y += 8) {
        cells = &map[draw][row][col];
        /* a row of tile 0, never defined: nothing to draw (the usual empty row) */
        if (!tiles[0] && !memcmp(cells, blank, across)) continue;
        colours = &map_colour[draw][row][col];
        n = 0;
        s = row_scb;
        for (i = 0; i < across; ++i) {
            data = tiles[cells[i]];
            if (!data) continue;
            s->data = (unsigned char *)data;
            s->hpos = at_x[i];
            s->vpos = y;
            colour = colours[i];
            if (colour != row_scb_colour[n]) {
                row_scb_colour[n] = colour;
                set_colour(s, colour);
            }
            s->next = (char *)(s + 1);
            ++s;
            ++n;
        }
        if (n) {
            (s - 1)->next = 0;
            spr_draw(row_scb);
        }
    }
}

/* ------------------------------------------------------------ sprites */

void caps_sprite_shape(uint8_t shape, const uint8_t *data)
{
    if (shape < LYNXCAPS_SHAPES) shapes[shape] = data;
}

void caps_sprite_set(uint8_t n, uint8_t shape, int16_t x, int16_t y, uint8_t colour)
{
    if (n >= LYNXCAPS_SPRITES || shape >= LYNXCAPS_SHAPES) return;
    spr_shape[n] = shape;
    spr_x[n] = x;
    spr_y[n] = y;
    spr_colour[n] = colour & 15;
    spr_on[n] = 1;
}

void caps_sprite_hide(uint8_t n)
{
    if (n < LYNXCAPS_SPRITES) spr_on[n] = 0;
}

void caps_sprite_commit(void)
{
    uint8_t i, j, count;
    static uint8_t on[LYNXCAPS_SPRITES], w[LYNXCAPS_SPRITES], h[LYNXCAPS_SPRITES];
    const uint8_t *data;
    SCB_REHV_PAL *s, *head, *tail;

    gfx_clear(0);
    draw_tiles();

    count = 0;
    head = tail = 0;
    for (i = 0; i < LYNXCAPS_SPRITES; ++i) {
        data = shapes[spr_shape[i]];
        if (!spr_on[i] || !data) continue;
        s = &spr_scb[i];
        spr_init(s, data + 3, data[2]);
        spr_pos(s, spr_x[i], spr_y[i]);
        set_colour(s, spr_colour[i]);
        if (tail) spr_link(tail, s);
        else head = s;
        tail = s;
        on[count] = i;
        w[count] = data[0];
        h[count] = data[1];
        ++count;
    }
    if (head) spr_draw(head);

    for (i = 0; i < count; ++i) {
        for (j = i + 1; j < count; ++j) {
            if (spr_x[on[i]] < spr_x[on[j]] + w[j] && spr_x[on[j]] < spr_x[on[i]] + w[i] &&
                spr_y[on[i]] < spr_y[on[j]] + h[j] && spr_y[on[j]] < spr_y[on[i]] + h[i])
                hits |= (1u << on[i]) | (1u << on[j]);
        }
    }
}

uint16_t caps_sprite_hits(void)
{
    uint16_t h = hits;
    hits = 0;
    return h;
}

/* ------------------------------------------------------------ sound */

static uint8_t clamp_note(uint8_t note)
{
    return note < NOTE_LO ? NOTE_LO : note > NOTE_HI ? NOTE_HI : note;
}

/* noise has a rough pitch only: 0 (high) .. 7 (low) */
static uint8_t noise_pitch(uint8_t note)
{
    uint8_t steps = (uint8_t)(note - NOTE_LO) / 9;
    return steps > 7 ? 0 : 7 - steps;
}

void caps_note(uint8_t ch, uint8_t note, uint8_t vol)
{
    if (ch >= VOICES) return;
    fx_on[ch] = 0;
    if (!note) { snd_off(ch); return; }
    if (vol > 15) vol = 15;
    snd_tone_p(ch, periods[clamp_note(note) - NOTE_LO], vol << 3, 0);
}

void caps_sfx(uint8_t ch, uint8_t note, uint8_t timbre, uint8_t vol, uint8_t decay, int8_t sweep)
{
    if (ch >= VOICES) return;
    if (vol > 15) vol = 15;
    note = clamp_note(note);
    fx_timbre[ch] = timbre;
    fx_vol[ch] = vol << 4;
    fx_decay[ch] = decay ? decay : 1;
    fx_pitch[ch] = (uint16_t)note << 3;
    fx_sweep[ch] = sweep;
    fx_on[ch] = 1;
    if (timbre == CAPS_FX_TONE) snd_tone_p(ch, periods[note - NOTE_LO], vol << 3, 0);
    else snd_noise(ch, timbre == CAPS_FX_BUZZ ? 7 : noise_pitch(note), vol << 3, 0);
}

void caps_sound_tick(void)
{
    uint8_t ch, note, level;
    int16_t pitch;
    volatile uint8_t *regs;
    uint16_t frame = frames();

    if (ticked == frame) return;
    ticked = frame;
    for (ch = 0; ch < VOICES; ++ch) {
        if (!fx_on[ch]) continue;
        if (fx_vol[ch] <= fx_decay[ch]) {
            fx_on[ch] = 0;
            snd_off(ch);
            continue;
        }
        fx_vol[ch] -= fx_decay[ch];
        pitch = (int16_t)fx_pitch[ch] + fx_sweep[ch];
        if (pitch < NOTE_LO * 8) pitch = NOTE_LO * 8;
        if (pitch > NOTE_HI * 8) pitch = NOTE_HI * 8;
        fx_pitch[ch] = (uint16_t)pitch;
        note = (uint8_t)(pitch >> 3);
        level = (uint8_t)((fx_vol[ch] >> 4) << 3);
        regs = (volatile uint8_t *)(0xFD20 + ((ch) << 3));
        regs[LYNX_AUD_VOL] = level;
        if (fx_timbre[ch] == CAPS_FX_TONE) snd_freq_p(ch, periods[note - NOTE_LO]);
        else if (fx_timbre[ch] == CAPS_FX_NOISE) regs[LYNX_AUD_BKUP] = (uint8_t)(4 + (noise_pitch(note) << 3));
    }
}
