/*
 * lynxcaps.h - the Lynx backend of retro-cores' caps.h (the portable hooks:
 * caps_init, frame, double buffer, sprites, scroll, tiles, sound), on the Suzy
 * blitter and Mikey audio. Include this and call caps_init().
 *
 * It owns the display (do not mix it with gfx_present) and draws a whole frame
 * at a time: caps_sprite_commit() clears the draw buffer and draws the tile map
 * at the scroll offset, then the sprites over it. Call it once before every
 * caps_flip(), even with no sprites. A flip called right after
 * caps_frame_wait() lands on the next vertical blank. A large, full tile map
 * takes Suzy and the CPU more than one frame.
 *
 * Screen     160 x 102
 * Tiles      8 x 8 pixels, LYNXCAPS_TILES of them: 8 x 8 literal sprite
 *            data, 4 bpp (what ./lynx sprite writes); the pointer is kept. A
 *            tile that was never defined is not drawn (colour 0 shows).
 * Map        32 x 16 cells per buffer; scroll x 0..96, y 0..26 (clamped)
 * Sprites    0..15, over the tiles. Shapes 0..LYNXCAPS_SHAPES-1: data =
 *            { width, height, bpp, literal sprite data }; the pointer is kept.
 * Colour     0 = the art's own pens (pen n -> colour n); 1..15 = every drawn
 *            pen in that colour (tiles and sprites)
 * Collisions bounding boxes, found by caps_sprite_commit()
 * Sound      4 voices; notes are clamped to MIDI 36..107
 */
#ifndef LYNXCAPS_H
#define LYNXCAPS_H
#include "lynxhw.h"
#include "caps.h"

#define LYNXCAPS_SPRITES  16
#define LYNXCAPS_SHAPES   32
#define LYNXCAPS_TILES    64
#define LYNXCAPS_COLS     32
#define LYNXCAPS_ROWS     16
#define LYNXCAPS_MAX_X    96    /* 32 * 8 - 160 */
#define LYNXCAPS_MAX_Y    26    /* 16 * 8 - 102 */

#endif
