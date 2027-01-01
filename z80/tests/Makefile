# Host tests for the Z80 core: `make -C z80/tests` (cc; the Z80 half uses z88dk).
#
#   test_core   the C (fix88.c, rnd.c, fixmath.c's C models in fixmath.h, gridmove.c's
#               reference, hiscore.c) against references computed on the host (64-bit, libm)
#   vectors     one checksum per routine over fixed inputs: the host's C models, and the
#               real Z80 sources (the asm) built with zcc +test and run in z88dk-ticks;
#               the two outputs must be identical (ticks runs when z88dk is there: natively,
#               or the toolchain image Z80_IMAGE, e.g. cpc-dev-toolchain:2; Z80_REQUIRE=1
#               makes a missing z88dk a failure instead of a skip)

CC      ?= cc
CFLAGS  ?= -O2 -Wall -Wextra
CORE    := ..
CSRCS   := $(CORE)/src/fix88.c $(CORE)/src/fix88_tab.c $(CORE)/src/rnd.c $(CORE)/src/fixmath_sin14.c \
           $(CORE)/src/rot2d.c $(CORE)/src/gridmove.c $(CORE)/src/hiscore.c
# the Z80 build adds the assembly and the C the Z80 links instead of fixmath.h's inline models
ZSRCS   := $(CSRCS) $(CORE)/src/fixmath.c $(CORE)/src/fixmath.asm $(CORE)/src/fixmath_isqrt.asm \
           $(CORE)/src/fixmath_muls.asm $(CORE)/src/rot2d.asm $(CORE)/src/gridmove_s.asm
INC     := -I. -I$(CORE)/include
OUT     ?= build
HDRS    := $(wildcard $(CORE)/include/*.h) hiscore_cfg.h

Z80_IMAGE ?=
ifneq ($(shell command -v zcc 2>/dev/null),)
ZRUN    :=
else ifneq ($(Z80_IMAGE),)
ZRUN    := docker run --rm -u $(shell id -u):$(shell id -g) -e HOME=/tmp -v $(abspath $(CORE)):/core -w /core/tests $(Z80_IMAGE)
else
ZRUN    := none
endif

all: test

$(OUT)/test_core: test_core.c $(CSRCS) $(HDRS)
	@mkdir -p $(OUT)
	$(CC) $(CFLAGS) $(INC) -o $@ test_core.c host_rot2d.c $(CSRCS) -lm

$(OUT)/vectors_host: vectors.c $(CSRCS) $(HDRS)
	@mkdir -p $(OUT)
	$(CC) $(CFLAGS) -Wno-unused-parameter $(INC) -o $@ vectors.c host_rot2d.c $(CSRCS)

test: $(OUT)/test_core $(OUT)/vectors_host
	$(OUT)/test_core
	$(OUT)/vectors_host > $(OUT)/vectors_host.txt
	@cat $(OUT)/vectors_host.txt
ifeq ($(ZRUN),none)
	@if [ "$(Z80_REQUIRE)" = 1 ]; then echo "FAIL: no z88dk (zcc) and no Z80_IMAGE"; exit 1; fi
	@echo "SKIP the Z80 vectors: no zcc on PATH and no Z80_IMAGE (e.g. make Z80_IMAGE=cpc-dev-toolchain:2)"
else
	@# built in a temporary folder of the toolchain's own (OUT may be a host path the image can't see)
	$(ZRUN) sh -c 'd=$$(mktemp -d) && zcc +test -compiler=sdcc -SO3 -vn $(INC) -o $$d/v.bin $(patsubst $(CORE)/%,../%,$(ZSRCS)) vectors.c && z88dk-ticks -counter 3000000000 $$d/v.bin; r=$$?; rm -rf "$$d"; exit $$r' | grep -v -e '^Ticks:' -e '^$$' > $(OUT)/vectors_z80.txt
	diff $(OUT)/vectors_host.txt $(OUT)/vectors_z80.txt
	@echo "Z80 vectors: $$(grep -vc "^vectors done" $(OUT)/vectors_z80.txt) routines, the same checksums as the host's C models"
endif

clean:
	rm -rf $(OUT)

.PHONY: all test clean
