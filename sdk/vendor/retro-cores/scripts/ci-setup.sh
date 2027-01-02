#!/usr/bin/env bash
# CI setup for retro-cores: a cc65 for the 6502 core's `asm` check (ca65/ld65
# assemble mul.s for 6502/65C02/65SC02; cc65 compiles every core C module for
# atari, c64 and lynx). The C host tests themselves need only cc.
#
# cc65 is built from source at a pinned commit (the same one a8dev's
# scripts/lib.sh pins) into .ci-tools/cc65, without Docker. The commit id is the
# checksum: after the fetch the checked-out HEAD must equal it, or setup fails.
# Writes only inside the checkout (.ci-tools), never $HOME. Idempotent.
#
# Under Jenkins (JENKINS_URL set) or with RC_CC65=build it always builds.
# Elsewhere (a developer's Mac) a cc65 already on PATH, e.g. Homebrew's, is used
# and nothing is built; RC_CC65=build forces the source build there too.
set -euo pipefail

CC65_REPO="https://github.com/cc65/cc65.git"
CC65_COMMIT="eebf54af545f4ae52f8489a2f6d4d5f93e7942d2"

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
PREFIX="$ROOT/.ci-tools/cc65"
SRC="$ROOT/.ci-tools/src/cc65"
STAMP="$PREFIX/.commit"

if [ -z "${JENKINS_URL:-}" ] && [ "${RC_CC65:-auto}" != build ] && command -v ca65 >/dev/null 2>&1; then
  echo "ci-setup: using cc65 on PATH ($(command -v ca65)); not building (set RC_CC65=build to build the pinned one)"
  exit 0
fi

if [ -x "$PREFIX/bin/ca65" ] && [ "$(cat "$STAMP" 2>/dev/null || true)" = "$CC65_COMMIT" ]; then
  echo "ci-setup: cc65 ${CC65_COMMIT:0:10} already built in $PREFIX"
  exit 0
fi

for t in git make cc; do
  command -v "$t" >/dev/null 2>&1 || { echo "ci-setup: the cc65 source build needs $t" >&2; exit 1; }
done

echo "ci-setup: building cc65 ${CC65_COMMIT:0:10} from source"
if [ ! -d "$SRC/.git" ]; then
  mkdir -p "$SRC"
  git -C "$SRC" init -q
  git -C "$SRC" remote add origin "$CC65_REPO"
fi
if [ "$(git -C "$SRC" rev-parse HEAD 2>/dev/null || true)" != "$CC65_COMMIT" ]; then
  git -C "$SRC" fetch -q --depth 1 origin "$CC65_COMMIT"
  git -C "$SRC" checkout -q -f FETCH_HEAD
fi
got="$(git -C "$SRC" rev-parse HEAD)"
[ "$got" = "$CC65_COMMIT" ] || { echo "ci-setup: cc65 checkout is $got, expected $CC65_COMMIT" >&2; exit 1; }

jobs="$(getconf _NPROCESSORS_ONLN 2>/dev/null || echo 2)"
make -C "$SRC" -j"$jobs" CC="${CC:-cc}" PREFIX="$PREFIX" >/dev/null
make -C "$SRC" install PREFIX="$PREFIX" >/dev/null
echo "$CC65_COMMIT" > "$STAMP"
echo "ci-setup: $("$PREFIX/bin/cc65" --version 2>&1 | head -1) in $PREFIX"
