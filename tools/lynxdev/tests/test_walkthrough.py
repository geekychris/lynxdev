"""Every project/game with a walkthrough.inputs: its files are complete, and replaying it
twice (each replay in its own subprocess: one emulator per process) gives identical checkpoint
hashes, matching the recorded md5= values, and passes the script's expect/until checks.
games/<g> are skipped with a reason when the lynx_games submodule isn't checked out.
Run by ./lynx selftest."""
import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
SRC = str(ROOT / "tools" / "lynxdev" / "src")
sys.path.insert(0, SRC)
failures = []

from lynxdev import walkthrough as wt  # noqa: E402


def check(name, ok, detail=""):
    print(f"  {'PASS' if ok else 'FAIL'} {name}{'' if ok or not detail else '  (' + str(detail)[:500] + ')'}")
    if not ok:
        failures.append(name)


def replay(name):
    import os
    env = dict(os.environ, PYTHONPATH=SRC + os.pathsep + os.environ.get("PYTHONPATH", ""))
    r = subprocess.run([sys.executable, "-m", "lynxdev.cli", "walkthrough", name, "--json"],
                       capture_output=True, text=True, env=env, timeout=900, cwd=ROOT)
    try:
        return json.loads(r.stdout.strip().splitlines()[-1]), r
    except (ValueError, IndexError):
        return None, r


def main():
    # CI sets LYNX_REQUIRE_GAMES=1: a missing submodule or an unbuilt game is a failure, not a SKIP.
    require = os.environ.get("LYNX_REQUIRE_GAMES") == "1"
    dirs = sorted(p.parent for base in ("projects", "games") for p in (ROOT / base).glob("*/walkthrough.inputs"))
    games = sorted(p.parent for p in (ROOT / "games").glob("*/Makefile"))
    if not games:
        if require:
            check("games/ is populated (git submodule update --init games)", False)
        else:
            print("  SKIP games/: the lynx_games submodule is not checked out (git submodule update --init)")
    elif require:
        missing = [g.name for g in games if g not in dirs]
        check("every game in games/ has a walkthrough.inputs", not missing, missing)
    check("projects/hello has a walkthrough", ROOT / "projects" / "hello" in dirs)
    marks = [s for s in wt.parse_file(wt.inputs_path(ROOT / "projects" / "hello")) if s.op == "checkpoint"]
    check("hello: every checkpoint has a recorded md5", bool(marks) and all(s.opts.get("md5") for s in marks),
          [s.args[0] for s in marks if not s.opts.get("md5")])
    for d in dirs:
        name = d.name
        probs = wt.check_files(d)
        check(f"{name}: WALKTHROUGH.md, script and images are complete", not probs, probs)
        if not (d / "build" / f"{name}.lnx").exists():
            if require:
                check(f"{name}: is built (./lynx build {name})", False)
            else:
                print(f"  SKIP {name}: not built (./lynx build {name})")
            continue
        runs = []
        for i in (1, 2):
            res, proc = replay(name)
            check(f"{name}: replay {i} passes (subprocess)", res is not None and res["ok"],
                  (proc.stdout + proc.stderr)[-500:] if res is None else res["result"]["failures"])
            if res:
                runs.append([(c["name"], c["md5"]) for c in res["result"]["checkpoints"]])
        if len(runs) == 2:
            check(f"{name}: both replays give identical checkpoint hashes ({len(runs[0])})", runs[0] == runs[1])


main()
if failures:
    print(f"\n{len(failures)} FAILED: {failures}")
    sys.exit(1)
