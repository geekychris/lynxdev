/*
 * hiscore.h - a high-score table of five with three-letter initials, and an
 * initials editor for any screen (hiscore.c). Drawing the table is the
 * machine's (spectrum_dev: hiscore48.c, cpc_dev: cpchs.c).
 *
 * The machine supplies hiscore_cfg.h on its include path, defining
 * HS_DEFAULT_NAMES, the five initial names hs_init puts in the table, e.g.
 *   #define HS_DEFAULT_NAMES {"ZXD", "SPC", "NXT", "ACE", "BOB"}
 *
 * The editor: hs_edit_begin(), then each frame input_read() and
 * hs_edit_step(); redraw on HS_EDIT_CHANGED, stop on HS_EDIT_DONE (name[] is
 * the three letters, pos the one being edited). Typed letters are taken as
 * they are (latched, so a quick tap during a slow frame isn't lost), or
 * UP/DOWN change the letter and FIRE/START take it (inputmap.h).
 */
#ifndef RCZ80_HISCORE_H
#define RCZ80_HISCORE_H
#include <stdint.h>

#define HS_ENTRIES 5
typedef struct { char name[4]; uint32_t score; } hs_entry;
extern hs_entry hs_table[HS_ENTRIES];
extern void hs_init(uint32_t base);        /* defaults: base*5, base*4, ... */
extern int8_t hs_rank(uint32_t score);     /* place 0..4, or -1 */
extern void hs_insert(int8_t place, const char *name, uint32_t score);

typedef struct { char name[4]; uint8_t pos; } hs_editor;
#define HS_EDIT_CHANGED 1               /* name or pos changed */
#define HS_EDIT_TAKEN   2               /* a letter was taken (a sound) */
#define HS_EDIT_DONE    4
extern void hs_edit_begin(hs_editor *e);
extern uint8_t hs_edit_step(hs_editor *e);

#endif
