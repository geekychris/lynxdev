#!/usr/bin/env bash
# CI: initialise the games/ submodule (lynx_games) and build every game natively with
# the cc65 from ci-toolchain.sh. Hard failure when the submodule can't be fetched:
# the pr-check acceptance is "every game has a passing replay", so an empty games/
# must never pass silently. Run after ci-toolchain.sh.
source "$(dirname "$0")/lib.sh"
export PATH="$LYNX_ROOT/build/cc65/bin:$PATH" LYNX_NATIVE=1
cd "$LYNX_ROOT"
# Always run it so a stale checkout at the wrong commit is moved to the pinned one.
step "git submodule update --init games"
git submodule update --init games || die "could not initialise the games/ submodule (lynx_games)"
ls games/*/Makefile >/dev/null 2>&1 || die "games/ has no game with a Makefile after the submodule update"
n=0
for mk in games/*/Makefile; do
  g="$(basename "$(dirname "$mk")")"
  step "building games/$g"
  "$LYNX_ROOT/bin/lynx-make" -C "$LYNX_ROOT/games/$g" >/dev/null || die "games/$g failed to build"
  b="$LYNX_ROOT/games/$g/build/$g"
  [ -f "$b.lnx" ] || die "$b.lnx not built"
  [ "$(head -c 4 "$b.lnx")" = "LYNX" ] || die "$b.lnx has no LYNX magic"
  ok "$g.lnx"
  n=$((n + 1))
done
ok "$n games built"
