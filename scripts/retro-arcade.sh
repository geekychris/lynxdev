#!/usr/bin/env bash
# The Lynx game selector for launchers: ./lynx arcade is a menu in a terminal, so
# when this isn't run from one (Retro Launcher starts it with no terminal), it
# opens a terminal window running the menu. Arguments go to ./lynx arcade.
#   scripts/retro-arcade.sh [--all] [--devbench]
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
if [ -t 0 ] && [ -t 1 ]; then
  exec "$ROOT/lynx" arcade "$@"
fi
cmd="cd $(printf '%q' "$ROOT") && ./lynx arcade"
for a in "$@"; do cmd="$cmd $(printf '%q' "$a")"; done
case "$(uname -s)" in
  Darwin)
    esc=${cmd//\\/\\\\}; esc=${esc//\"/\\\"}
    exec osascript -e "tell application \"Terminal\" to do script \"$esc\"" \
                   -e 'tell application "Terminal" to activate' ;;
  *)
    for t in x-terminal-emulator gnome-terminal konsole xterm; do
      command -v "$t" >/dev/null 2>&1 || continue
      if [ "$t" = gnome-terminal ]; then exec "$t" -- bash -c "$cmd"; fi
      exec "$t" -e bash -c "$cmd"
    done
    echo "no terminal found to run the Lynx arcade menu in: run $ROOT/lynx arcade" >&2
    exit 1 ;;
esac
