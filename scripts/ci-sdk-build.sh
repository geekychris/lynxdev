#!/usr/bin/env bash
# CI: run the shared 6502 core's host tests, then build projects/hello, sdktest,
# debugtest, coretest and capstest natively with the cc65 from
# ci-toolchain.sh and check the images and label files.
source "$(dirname "$0")/lib.sh"
export PATH="$LYNX_ROOT/build/cc65/bin:$PATH" LYNX_NATIVE=1
step "6502 core host tests (sdk/vendor/retro-cores)"
make -s -C "$LYNX_ROOT/sdk/vendor/retro-cores/6502/tests" OUT="$LYNX_ROOT/build/rc6502" CC65_BIN="$LYNX_ROOT/build/cc65/bin"
for p in hello sdktest debugtest coretest capstest; do
  step "building projects/$p"
  "$LYNX_ROOT/bin/lynx-make" -C "$LYNX_ROOT/projects/$p" >/dev/null
  b="$LYNX_ROOT/projects/$p/build/$p"
  [ -f "$b.lnx" ] || die "$b.lnx not built"
  [ "$(stat -c %s "$b.lnx")" -gt 64 ] || die "$b.lnx is too small"
  [ "$(head -c 4 "$b.lnx")" = "LYNX" ] || die "$b.lnx has no LYNX magic"
  grep -qE '^al [0-9A-Fa-f]+ \._main$' "$b.lbl" || die "$b.lbl has no _main"
  grep -q "^file" "$b.dbg" || die "$b.dbg has no debug info"
  ok "$p.lnx"
done
