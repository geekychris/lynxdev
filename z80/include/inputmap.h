/*
 * inputmap.h - input-to-action mapping: the action bits every machine's input
 * driver reports, and the calls it provides. The driver (keyboard matrix,
 * joysticks, the interrupt that latches presses) is the machine's own
 * (spectrum_dev, cpc_dev and mtx_dev: sdk/src/input.c); core code such as
 * hiscore.c is written against this.
 */
#ifndef RCZ80_INPUTMAP_H
#define RCZ80_INPUTMAP_H
#include <stdint.h>

#define IN_LEFT   0x01
#define IN_RIGHT  0x02
#define IN_UP     0x04
#define IN_DOWN   0x08
#define IN_FIRE   0x10
#define IN_FIRE2  0x20
#define IN_START  0x40          /* ENTER / RETURN */
#define IN_QUIT   0x80          /* BREAK / ESC */

extern uint8_t input_read(void);            /* IN_* bits held now (and the edges for input_pressed) */
extern uint8_t input_pressed(void);         /* bits that went down since the last read */
extern char input_letter(void);             /* a letter key held now ('A'..'Z'), else 0 */
extern char input_letter_pressed(void);     /* a letter that went down since the last read, else 0 */

#endif
