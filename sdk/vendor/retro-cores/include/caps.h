/*
 * caps.h - the machine capability interface (layer 2 of retro-cores).
 *
 * DRAFT. This documents the hooks a machine repo implements so that game
 * logic can be written once against them; machines adopt it over time. No
 * machine is required to include it yet, and nothing in the CPU cores calls
 * it. Change it by pull request to retro-cores, with the machines that already
 * implement it updated in the same series.
 *
 * Rules
 *   - Plain C89 (cc65, z88dk/sdcc, vbcc/gcc-m68k all compile it). No floats,
 *     no structs passed by value, small integer types from <stdint.h>.
 *   - Every hook has a software fallback that any machine can build from its
 *     frame buffer or character screen. A machine with hardware help (VIC-II
 *     sprites and fine scroll, the TMS9918 VDP's sprites, the Lynx's Suzy, the
 *     Atari's ANTIC display lists and GTIA players, the Amiga's blitter and
 *     copper, the ST's blitter) implements the same call on the hardware
 *     instead. A game never knows which one it got, except through
 *     caps_query().
 *   - Hooks that change what is on screen take effect at a frame boundary
 *     (in the border / vertical blank), never mid-frame: no tearing, no
 *     half-scrolled rows.
 *   - Coordinates are in the machine's screen pixels unless stated; (0, 0) is
 *     the top-left of the visible picture, not of the border.
 *   - The formats of shape and tile data, and the limits on sprite, shape and
 *     tile numbers, are the machine's: see its caps header.
 *   - A machine implements these as functions or as macros over its own SDK
 *     (c64_dev: frame_wait, vic_show, spr_set, snd_note). Names here are the
 *     portable spelling.
 */
#ifndef RETRO_CAPS_H
#define RETRO_CAPS_H
#include <stdint.h>

/* ------------------------------------------------------------ setup */

/* Take over the display (and sound) for the hooks below. Call once, before any
   other hook. */
extern void caps_init(void);

/* ------------------------------------------------------------ capabilities */

/* What the machine accelerates. A game may pick a cheaper technique when a
   bit is clear (fewer moving objects, coarse scroll only), but the calls below
   work either way. */
#define CAPS_HW_SPRITES     0x0001u   /* caps_sprite_* drawn by hardware (no erase/redraw) */
#define CAPS_HW_FINE_SCROLL 0x0002u   /* caps_scroll: pixel offsets without a copy */
#define CAPS_HW_TILEMAP     0x0004u   /* caps_tile_*: a character/tile screen the video chip reads */
#define CAPS_HW_BLITTER     0x0008u   /* block copies/fills off the CPU (Amiga, ST, Lynx Suzy) */
#define CAPS_HW_RASTER      0x0010u   /* per-line changes (copper, display list, raster IRQ) */
#define CAPS_DOUBLE_BUFFER  0x0020u   /* caps_flip swaps two whole screens */
#define CAPS_SPRITE_COLLIDE 0x0040u   /* hardware sprite collision bits */
#define CAPS_SOUND_VOICES   0x0F00u   /* mask: number of sound voices (<< 8) */

typedef struct {
    uint16_t flags;        /* CAPS_* */
    uint16_t width;        /* visible picture, pixels */
    uint16_t height;
    uint8_t  frame_hz;     /* 50 PAL, 60 NTSC, 75 Lynx ... */
    uint8_t  sprites;      /* hardware sprites (0 = software only) */
    uint8_t  tile_w;       /* tile/char cell size in pixels (8 x 8 on most) */
    uint8_t  tile_h;
    uint8_t  cols;         /* tile map size in cells */
    uint8_t  rows;
} caps_info;

extern const caps_info *caps_query(void);

/* ------------------------------------------------------------ frame and vsync */

/* Wait for the next frame boundary (vertical blank / the frame IRQ). Returns
   how many frames passed since the previous call: 1 on time, 2+ when the game
   overran. Reads the frame counter once (a second read can miss a frame).
   Fallback: poll the raster/vertical counter. */
extern uint8_t caps_frame_wait(void);

/* Frames since start-up (wraps). For timers that must not drift. */
extern uint16_t caps_frame_count(void);

/* ------------------------------------------------------------ double buffer */

/* Which buffer the game draws into: 0 or 1. Always the one not shown. */
extern uint8_t caps_draw_buffer(void);

/* Show the buffer just drawn, at a frame boundary, and return once it is shown
   (so the other one is free to draw into). That is the next boundary: called
   right after a caps_frame_wait() that waited, it may wait one frame more (a
   machine that can still switch in the current blank may do so). A loop of
   caps_frame_wait(), draw, caps_flip() runs once a frame when the drawing fits
   in one. Fallback for a single-screen
   machine: copy the back buffer in the blank, or draw straight to the screen
   and make this a no-op (flags without CAPS_DOUBLE_BUFFER). */
extern void caps_flip(void);

/* Show buffer n (0 or 1) without swapping the draw target: title screens,
   pause overlays. Same frame-boundary rule. */
extern void caps_show(uint8_t n);

/* ------------------------------------------------------------ sprites */

/* Sprite n shows shape `shape` at (x, y) (pixels, may be off screen: clipped).
   Hardware: positions/pointers written in the blank (e.g. VIC-II $D000-$D010,
   TMS9918 sprite attribute table, GTIA players). Software fallback: the
   machine keeps a list and draws it with save-under or dirty rectangles in
   caps_sprite_commit(). Shapes are loaded once with caps_sprite_shape(). */
extern void caps_sprite_shape(uint8_t shape, const uint8_t *data);
extern void caps_sprite_set(uint8_t n, uint8_t shape, int16_t x, int16_t y, uint8_t colour);
extern void caps_sprite_hide(uint8_t n);
/* Once a frame, after the game has moved everything: hardware writes the
   queued registers in the blank; software draws the frame's sprites. Portable
   code calls it before every caps_flip(), with no sprites too: a machine that
   draws the whole frame here (the Lynx) shows no tile or scroll change
   without it. */
extern void caps_sprite_commit(void);
/* Bit n set: sprite n touched another sprite since the last call (hardware
   collision, or the fallback's bounding-box test). */
extern uint16_t caps_sprite_hits(void);

/* ------------------------------------------------------------ scroll */

/* Scroll the playfield to pixel offset (x, y) within the tile map. Applied at
   the frame boundary together with any tile rows the step needs, so the
   coarse copy and the fine offset land in the same frame (the rule that fixed
   Lunar Rider's scroll). Hardware: fine scroll registers / display list LMS /
   copper; fallback: shift the character map a cell at a time (coarse). */
extern void caps_scroll(uint16_t x, uint16_t y);

/* ------------------------------------------------------------ tile / char map */

/* The screen as cols x rows cells of tile_w x tile_h pixels. Hardware: the
   video chip's character/name table; fallback: tiles blitted into the frame
   buffer. Tile images are loaded with caps_tile_define. Writes go to the draw
   buffer (or are queued to the next frame boundary when single-buffered).
   With CAPS_DOUBLE_BUFFER each buffer has its own map: caps_tile_get reads the
   draw buffer's, and a lasting change is written in two consecutive frames. */
extern void caps_tile_define(uint8_t tile, const uint8_t *data);
extern void caps_tile_put(uint8_t col, uint8_t row, uint8_t tile, uint8_t colour);
extern uint8_t caps_tile_get(uint8_t col, uint8_t row);
extern void caps_tile_fill(uint8_t col, uint8_t row, uint8_t w, uint8_t h, uint8_t tile, uint8_t colour);

/* ------------------------------------------------------------ sound */

/* A note on voice ch: MIDI note number (0 = off), volume 0..15. The machine
   maps it to its chip (SID, AY-3-8912, SN76489, POKEY, Paula). */
extern void caps_note(uint8_t ch, uint8_t note, uint8_t vol);
/* A short effect: start note, volume that falls `decay` sixteenths a frame,
   pitch sweep in semitone/8 steps a frame, and a timbre hint (CAPS_FX_*)
   the machine approximates. Takes the voice until it ends. */
#define CAPS_FX_TONE  0
#define CAPS_FX_NOISE 1
#define CAPS_FX_BUZZ  2
extern void caps_sfx(uint8_t ch, uint8_t note, uint8_t timbre, uint8_t vol, uint8_t decay, int8_t sweep);
/* Advances effects and music, at most once per frame however often it is
   called (caps_frame_wait may call it for you). */
extern void caps_sound_tick(void);

#endif
