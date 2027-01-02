#!/usr/bin/env bash
# CI: build the patched Handy headless (no SDL) and run the emulator-driven
# tests that need only the native cc65 (not Docker). Run after ci-toolchain.sh,
# ci-sdk-build.sh and ci-games-build.sh. test_walkthrough replays projects/ and games/
# (each emulator check in its own subprocess); LYNX_REQUIRE_GAMES=1 makes an empty or
# unbuilt games/ a failure instead of a SKIP.
source "$(dirname "$0")/lib.sh"
export PATH="$LYNX_ROOT/build/cc65/bin:$PATH" LYNX_NATIVE=1
LYNXH_NO_SDL=1 "$LYNX_ROOT/scripts/build-emulator.sh" >/dev/null
export LYNX_EMULATOR="$LYNXH_BIN"
[ -x "$LYNX_EMULATOR" ] || die "headless emulator not built"
step "projects/coretest (the shared 6502 core on the 65SC02)"
python "$LYNX_ROOT/projects/coretest/test.py"
step "projects/capstest (the caps.h backend)"
python "$LYNX_ROOT/projects/capstest/test.py"
for t in test_emulator test_remote test_template test_debugger test_debugger_ui test_disasm_roundtrip test_walkthrough test_arcade test_docs; do
  step "$t"
  python "$LYNX_ROOT/tools/lynxdev/tests/$t.py"
done
