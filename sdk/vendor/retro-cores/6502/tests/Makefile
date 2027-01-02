# Host tests for the 6502 core's C maths: `make -C 6502/tests` (cc, no cc65).
# Two builds: the host's view of fix16.h (inline 64-bit fmul/fdiv) and
# FIX16_6502_C (the C the 6502 runs, checked bit for bit against 64 bits).
# mul.s is 6502 assembly: host_mul.c gives its documented results in C.
# A third build, RC6502_C_MUL (with FIX16_6502_C, as a8dev builds the core),
# takes the multiplies from fixmath.c's C instead of host_mul.c.
# A fourth program, core_rnd8, is rnd.c with RC6502_RND8 (test_rnd8.c).
#
# `make asm` (also run by `make test` when ca65 is on PATH, or CC65_BIN names a
# directory with ca65/ld65/cc65) assembles mul.s for the 6502, the 65C02 and
# the Lynx's 65SC02 and checks that the three link to the same bytes, and
# compiles every core C module for the atari, c64 and lynx targets (and rnd.c
# with RC6502_RND8 for the lynx).

CC      ?= cc
CFLAGS  ?= -O2 -Wall -Wextra -Wno-unused-parameter
CORE    := ..
SRCS    := $(CORE)/src/fix88.c $(CORE)/src/fix88_tab.c $(CORE)/src/isqrt16.c $(CORE)/src/fixmath.c \
           $(CORE)/src/rnd.c $(CORE)/src/vec3.c $(CORE)/src/fix16.c $(CORE)/src/fix16_tab.c \
           $(CORE)/src/fix16_atan.c $(CORE)/src/fix16_exp.c $(CORE)/src/fix16_hyp3.c \
           host_mul.c test_core.c
# cc65 keywords the headers use
DEFS    := -D__fastcall__= -D__cdecl__= -I$(CORE)/include
OUT     ?= build
CMUL_SRCS := $(filter-out host_mul.c,$(SRCS))
CC65_BIN ?= $(patsubst %/,%,$(dir $(shell command -v ca65 2>/dev/null)))

all: test

$(OUT)/core_host: $(SRCS) $(wildcard $(CORE)/include/*.h) $(CORE)/src/fix16_model.h
	@mkdir -p $(OUT)
	$(CC) $(CFLAGS) $(DEFS) -o $@ $(SRCS) -lm

$(OUT)/core_6502c: $(SRCS) $(wildcard $(CORE)/include/*.h) $(CORE)/src/fix16_model.h
	@mkdir -p $(OUT)
	$(CC) $(CFLAGS) $(DEFS) -DFIX16_6502_C -o $@ $(SRCS) -lm

$(OUT)/core_cmul: $(CMUL_SRCS) $(wildcard $(CORE)/include/*.h) $(CORE)/src/fix16_model.h
	@mkdir -p $(OUT)
	$(CC) $(CFLAGS) $(DEFS) -DFIX16_6502_C -DRC6502_C_MUL -o $@ $(CMUL_SRCS) -lm

$(OUT)/core_rnd8: test_rnd8.c $(CORE)/src/rnd.c $(CORE)/include/rnd.h
	@mkdir -p $(OUT)
	$(CC) $(CFLAGS) $(DEFS) -DRC6502_RND8 -o $@ test_rnd8.c $(CORE)/src/rnd.c

test: $(OUT)/core_host $(OUT)/core_6502c $(OUT)/core_cmul $(OUT)/core_rnd8
	$(OUT)/core_host
	$(OUT)/core_6502c
	$(OUT)/core_cmul
	$(OUT)/core_rnd8
	@if [ -n "$(CC65_BIN)" ] && [ -x "$(CC65_BIN)/ca65" ]; then $(MAKE) --no-print-directory asm; \
	 else echo "asm: skipped (no ca65 on PATH; set CC65_BIN to a cc65 bin directory)"; fi

# mul.s for each CPU -> raw bytes; all must match (it uses only NMOS opcodes,
# which the 65C02 and 65SC02 run the same way)
ASM_CPUS := 6502 65C02 65SC02
asm:
	@mkdir -p $(OUT)/asm
	@set -e; for cpu in $(ASM_CPUS); do \
	  "$(CC65_BIN)/ca65" --cpu $$cpu -I$(CORE)/include -o $(OUT)/asm/mul-$$cpu.o $(CORE)/src/mul.s; \
	  "$(CC65_BIN)/ca65" --cpu $$cpu -o $(OUT)/asm/stub-$$cpu.o asm_stub.s; \
	  "$(CC65_BIN)/ld65" -C asm.cfg -o $(OUT)/asm/mul-$$cpu.bin $(OUT)/asm/mul-$$cpu.o $(OUT)/asm/stub-$$cpu.o; \
	done; \
	for cpu in $(ASM_CPUS); do cmp $(OUT)/asm/mul-6502.bin $(OUT)/asm/mul-$$cpu.bin; done; \
	echo "asm: mul.s links to the same $$(wc -c < $(OUT)/asm/mul-6502.bin | tr -d ' ') bytes for $(ASM_CPUS)"
	@set -e; n=0; for t in atari c64 lynx; do for f in $(filter %.c,$(SRCS)); do \
	  case $$f in *host_mul.c|*test_core.c) continue;; esac; \
	  "$(CC65_BIN)/cc65" -t $$t -Oirs -I$(CORE)/include -o $(OUT)/asm/$$t-$$(basename $$f .c).s $$f; \
	  "$(CC65_BIN)/ca65" -t $$t -o $(OUT)/asm/$$t-$$(basename $$f .c).o $(OUT)/asm/$$t-$$(basename $$f .c).s; \
	  n=$$((n+1)); done; done; echo "asm: $$n C module builds (atari, c64, lynx) compile and assemble"
	"$(CC65_BIN)/cc65" -t lynx -Oirs -I$(CORE)/include -DRC6502_RND8 -o $(OUT)/asm/lynx-rnd8.s $(CORE)/src/rnd.c
	"$(CC65_BIN)/ca65" -t lynx -o $(OUT)/asm/lynx-rnd8.o $(OUT)/asm/lynx-rnd8.s

clean:
	rm -rf $(OUT)

.PHONY: all test asm clean
