"""./lynx arcade: --list finds every game (dynamically, from games/ and with
--all projects/) and a game launches headless from the arcade's build+play
path. Run by ./lynx selftest."""
import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
LYNX = str(ROOT / "lynx")
failures = []


def check(name, ok, detail=""):
    print(f"  {'PASS' if ok else 'FAIL'} {name}{'' if ok or not detail else '  (' + str(detail)[:400] + ')'}")
    if not ok:
        failures.append(name)


r = subprocess.run([LYNX, "arcade", "--list", "--json", "--all"], capture_output=True, text=True)
check("arcade --list --json runs", r.returncode == 0, r.stderr)
data = json.loads(r.stdout) if r.returncode == 0 else {"games": []}
names = {g["name"] for g in data["games"]}
PLATFORM = {"hello", "sdktest", "debugtest", "coretest", "capstest"}
expected = {p.parent.name for p in (ROOT / "games").glob("*/Makefile")} | PLATFORM
check("lists every game in games/ and projects/", names == expected, f"{sorted(names)} vs {sorted(expected)}")
check("every entry has a title and a description", all(g["title"] and g["description"] for g in data["games"]),
      [g["name"] for g in data["games"] if not (g["title"] and g["description"])])
check("submodule flag matches games/", data.get("submodule") == bool(expected - PLATFORM))

r = subprocess.run([LYNX, "arcade", "--list"], capture_output=True, text=True)
lines = [ln for ln in r.stdout.splitlines() if ln.strip()[:1].isdigit()]
check("arcade --list (games only) prints one numbered line per game", len(lines) == len(expected) - len(PLATFORM),
      r.stdout)
if len(expected) == len(PLATFORM):
    check("arcade --list says when games/ isn't checked out", "isn't checked out" in r.stdout, r.stdout)

target = sorted(expected - PLATFORM)[:1] or ["hello"]
shot = ROOT / "build" / "arcade-test.png"
r = subprocess.run([LYNX, "arcade", "--play", target[0], "--headless", "--frames", "240", "-o", str(shot)],
                   capture_output=True, text=True, timeout=600)
res = json.loads(r.stdout.strip().splitlines()[-1]) if r.returncode == 0 and r.stdout.strip() else {}
check(f"arcade --play {target[0]} --headless builds and runs it", r.returncode == 0 and res.get("frames") == 240,
      r.stdout[-400:] + r.stderr[-400:])
check("the game drew something and logged", res.get("colors", 0) >= 2 and res.get("log_lines", 0) >= 1, res)
r = subprocess.run([LYNX, "arcade", "--play", "no_such_game"], capture_output=True, text=True)
check("unknown game is an error", r.returncode != 0)

# walkthrough additions: entries gain keys, old keys unchanged; routes 404 without a walkthrough
sys.path.insert(0, str(ROOT / "tools" / "lynxdev" / "src"))
from starlette.applications import Starlette  # noqa: E402
from starlette.testclient import TestClient  # noqa: E402

from lynxdev import devbench  # noqa: E402

tc = TestClient(Starlette(routes=devbench.ROUTES))
lst = tc.get("/api/arcade", params={"all": 1}).json()
old_keys = {"name", "dir", "title", "description", "controls", "built", "has_test", "picture", "error"}
check("arcade entries keep their old keys", all(old_keys <= set(g) for g in lst["games"]))
check("arcade entries gain walkthrough keys", all({"has_walkthrough", "walkthrough_md"} <= set(g) for g in lst["games"]))
hello = next(g for g in lst["games"] if g["name"] == "hello")
check("hello has a walkthrough and a markdown link", hello["has_walkthrough"] and hello["walkthrough_md"])
r = tc.get("/api/arcade/walkthrough/hello/md")
check("walkthrough md route serves WALKTHROUGH.md", r.status_code == 200 and "walkthrough" in r.text.lower())
check("walkthrough captions route", tc.get("/api/arcade/walkthrough/hello/captions").json()["captions"])
gif = tc.get("/api/arcade/walkthrough/hello/gif")
check("gif route: 200 with image/gif once generated, else 404",
      (gif.status_code == 200 and gif.headers.get("content-type", "").startswith("image/gif")) or gif.status_code == 404,
      (gif.status_code, gif.headers.get("content-type")))
if os.environ.get("LYNX_REQUIRE_GAMES") == "1":
    nowt = [g["name"] for g in lst["games"] if g["name"] not in PLATFORM and not g["has_walkthrough"]]
    check("every game has a walkthrough (CI)", not nowt, nowt)
check("no walkthrough -> 404 (md)", tc.get("/api/arcade/walkthrough/sdktest/md").status_code == 404)
check("no walkthrough -> 404 (captions)", tc.get("/api/arcade/walkthrough/sdktest/captions").status_code == 404)
check("no walkthrough -> 404 (POST)", tc.post("/api/arcade/walkthrough", json={"game": "sdktest"}).status_code == 404)
check("unknown game -> 404 (POST)", tc.post("/api/arcade/walkthrough", json={"game": "nope_nope"}).status_code == 404)
print(f"{'FAIL' if failures else 'PASS'}: arcade")
sys.exit(1 if failures else 0)
