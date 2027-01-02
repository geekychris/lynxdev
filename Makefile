# CI entry point for retro-cores: `make ci` runs every core's host tests that
# exist and prints a "NOT RUN:" line for each thing it cannot run.
#
#   6502/tests  cc: the core's C (host view, FIX16_6502_C, RC6502_C_MUL builds);
#               plus `asm` (ca65/ld65/cc65) when a cc65 is available: the
#               pinned one scripts/ci-setup.sh builds into .ci-tools/cc65, or one
#               on PATH. RC_REQUIRE_CC65=1 (set in CI) makes a missing cc65 a failure.
#   z80/tests   cc: test_core and the host vectors. The Z80 half (zcc +test and
#               z88dk-ticks) runs only where z88dk is installed; CI has none.
#   68k         placeholder, no code or tests yet.
#
# Build output goes to build/ (gitignored); `make clean` removes it.

OUT ?= $(CURDIR)/build
ifneq ($(wildcard $(CURDIR)/.ci-tools/cc65/bin/ca65),)
CC65_BIN ?= $(CURDIR)/.ci-tools/cc65/bin
else
CC65_BIN ?= $(patsubst %/,%,$(dir $(shell command -v ca65 2>/dev/null)))
endif

all: test
test: ci

ci: test-6502 test-z80 test-68k
	@echo "ci: done"

test-6502:
	@echo "== 6502 host tests"
	@if [ -z "$(CC65_BIN)" ] || [ ! -x "$(CC65_BIN)/ca65" ]; then \
	  if [ "$(RC_REQUIRE_CC65)" = 1 ]; then echo "FAIL: no cc65 (run scripts/ci-setup.sh)"; exit 1; fi; \
	  echo "NOT RUN: 6502 asm check (no cc65; run scripts/ci-setup.sh or put ca65 on PATH)"; \
	  $(MAKE) -s -C 6502/tests OUT="$(OUT)/6502" CC65_BIN=; \
	else \
	  echo "6502: cc65 from $(CC65_BIN)"; \
	  $(MAKE) -s -C 6502/tests OUT="$(OUT)/6502" CC65_BIN="$(CC65_BIN)"; \
	fi

test-z80:
	@echo "== z80 host tests"
	@$(MAKE) -s -C z80/tests OUT="$(OUT)/z80"
	@command -v zcc >/dev/null 2>&1 || echo "NOT RUN: z80 vectors on the Z80 itself (no z88dk: zcc, z88dk-ticks)"

test-68k:
	@echo "NOT RUN: 68k (placeholder, no code or tests yet)"

clean:
	rm -rf $(OUT)

.PHONY: all test ci test-6502 test-z80 test-68k clean
