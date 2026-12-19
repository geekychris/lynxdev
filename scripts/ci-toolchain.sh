#!/usr/bin/env bash
# CI: build the pinned cc65 from source into build/cc65 (no Docker, no HOME writes).
source "$(dirname "$0")/lib.sh"
PREFIX_DIR="$LYNX_ROOT/build/cc65"
if [ -x "$PREFIX_DIR/bin/cl65" ]; then ok "cc65 already built in $PREFIX_DIR"; exit 0; fi
SRC="$LYNX_ROOT/build/cc65-src"
step "fetching cc65 $CC65_COMMIT"
git_checkout_pinned https://github.com/cc65/cc65.git "$SRC" "$CC65_COMMIT"
[ "$(git -C "$SRC" rev-parse HEAD)" = "$CC65_COMMIT" ] || die "cc65 checkout is not the pinned commit"
step "building cc65"
make -C "$SRC" -j"$(ncpu)" PREFIX="$PREFIX_DIR" >/dev/null
make -C "$SRC" PREFIX="$PREFIX_DIR" install >/dev/null
[ -x "$PREFIX_DIR/bin/cl65" ] || die "cl65 missing after install"
ok "cc65 installed in $PREFIX_DIR"
