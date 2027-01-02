/* host_mul.c - the multiplies of mul.s, in C, for host builds of the core.
   mul.s is 6502 assembly; these give the results its header (fixmath.h)
   documents, so the C modules that call them (fix88.c, fix16.c on the
   FIX16_6502_C path, vec3.c) can be compiled and checked with cc. */
#include <stdint.h>
#include "fixmath.h"

uint16_t mul8(uint8_t a, uint8_t b) { return (uint16_t)((unsigned)a * b); }
uint32_t mulu16(uint16_t a, uint16_t b) { return (uint32_t)a * b; }
int32_t mul16(int16_t a, int16_t b) { return (int32_t)a * b; }
/* >> on a negative int32_t is arithmetic (floor) with every host compiler we use */
int16_t mulq14(int16_t a, int16_t b) { return (int16_t)(((int32_t)a * b) >> 14); }
int16_t mulq8(int16_t a, int16_t b) { return (int16_t)(((int32_t)a * b) >> 8); }
