# Game walkthroughs

Each game (and `projects/hello`) can ship a **walkthrough**: a written `WALKTHROUGH.md`, a replayable input
script with captions, screenshots and a captioned GIF, a **Watch walkthrough** button in DevBench's `/arcade`
page and a replay test. Same design as c64_dev's walkthroughs (WALKTHROUGH.md + `walkthrough.inputs` + a replay
test, every emulator check in its own subprocess). Code: `tools/lynxdev/src/lynxdev/walkthrough.py`.

```
<game>/WALKTHROUGH.md          the written walkthrough (links the images)
<game>/walkthrough.inputs      the script below
<game>/images/walkthrough/     01-title.png ... and walkthrough.gif (./lynx walkthrough <game> --images)
<game>/test_walkthrough.py     replay test (games: in lynx_games; see below)
```

## walkthrough.inputs

One directive per line, `#` comments, text in double quotes:

| | |
|---|---|
| `press KEYS [hold=3] [release=3]` | `A`, `UP+B`, `OPTION1`, `PAUSE` (frames held / released) |
| `hold KEYS`, `release [KEYS\|ALL]`, `pad DIRS` | |
| `wait FRAMES` | run N frames |
| `until "log text" [max=600]` | run until the guest log shows it (a failure if it doesn't within `max`) |
| `caption "text" [frames=90]`, `caption off` | caption in the GIF and in DevBench; without `frames` it stays until the next one |
| `shot images/walkthrough/01.png [scale=2]` | screenshot (relative path, no `..`) |
| `checkpoint NAME [md5=HEX]` | screen hash here; `md5=` is checked when present |
| `expect "log text"` | the guest log since load must contain it |

A bad line is reported as `walkthrough.inputs:LINE: ...`. Every frame is advanced explicitly, so a replay is
deterministic: two replays give identical checkpoint hashes.

## Commands

```sh
./lynx walkthrough <game>                # replay once: log checks + checkpoints
./lynx walkthrough <game> --runs 2       # twice; hashes must be identical
./lynx walkthrough <game> --images       # write shots + walkthrough.gif into <game>/images/walkthrough/
./lynx walkthrough <game> --gif out.gif  # the GIF anywhere (Pillow: 2x, captions in a bar at the bottom)
./lynx walkthrough <game> --record       # fill in md5= on every checkpoint line
./lynx walkthrough <game> --check-files  # WALKTHROUGH.md / script / linked images (no emulator)
```

Without `--images` everything is written to `<game>/build/walkthrough/` (selftest requires tests not to touch
tracked files). Record hashes once the game is final; re-record when art or timing changes.

**DevBench**: `/arcade` shows **Watch walkthrough** (and a link to the markdown) on games that have a script. It
starts a fresh paused session and plays the script in real time (`POST /api/arcade/walkthrough {"game"}`);
the page it opens shows the live caption (`GET /api/arcade/walkthrough/{game}/captions`). Also
`GET /api/arcade/walkthrough/{game}/md` and `/gif`. The arcade list gains `has_walkthrough` and `walkthrough_md`
per game (existing keys unchanged).

**MCP**: `walkthrough_list`, `walkthrough_captions(game)`, `walkthrough_run(game, runs, images)` (see [mcp.md](mcp.md)).

## Tests

`tools/lynxdev/tests/test_walkthrough.py` finds every `projects/*/` and `games/*/` with a `walkthrough.inputs`,
checks its files and replays it twice, **each replay in its own subprocess** (`lynxdev.cli walkthrough --json`),
and requires identical checkpoint hashes (and the recorded `md5=`s). It skips games when the `games/` submodule
isn't checked out, and a game that isn't built, unless `LYNX_REQUIRE_GAMES=1` (set by `cloudstack.build.yaml`, i.e. Jenkins
pr-check): then an empty `games/`, a game without `walkthrough.inputs` or an unbuilt game fails. CI initialises the submodule and
builds every game with `scripts/ci-games-build.sh`. `tools/lynxdev/tests/unit/test_walkthrough.py` covers the parser, caption drawing and GIF
writing without an emulator.

### Adding one to a game (lynx_games repo)

1. Play the game with `./lynx run <game>` or `emu_boot`, note the log lines that mark progress, and write `walkthrough.inputs`.
2. `./lynx walkthrough <game> --images --record`, write `WALKTHROUGH.md` around the screenshots (link them with `![..](images/walkthrough/..)`).
3. A thin per-game test so the game's own `./lynx test` can run it:

```python
# games/<game>/test_walkthrough.py
import subprocess, sys
from pathlib import Path
d = Path(__file__).resolve().parent
root = next(p for p in d.parents if (p / "lynx").exists() and (p / "sdk").exists())
r = subprocess.run([str(root / "lynx"), "walkthrough", d.name, "--runs", "2"])   # emulator in a subprocess
sys.exit(r.returncode)
```

PRs for games go to geekychris/lynx_games; then bump the `games/` submodule here (CLAUDE.md, "Porting into lynx_games").
