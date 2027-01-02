/* isqrt16 on its own, so using it doesn't link the multiply tables. */
#include <stdint.h>
#include "fix88.h"

uint16_t isqrt16(uint16_t v)
{
    uint16_t r = 0, bit = 0x4000;
    while (bit > v) bit >>= 2;
    while (bit) {
        if (v >= r + bit) {
            v -= r + bit;
            r = (r >> 1) + bit;
        }
        else r >>= 1;
        bit >>= 2;
    }
    return r;
}
