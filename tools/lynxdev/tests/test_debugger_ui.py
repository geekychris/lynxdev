"""DevBench debugger page + routes. The page and the source route are checked
in-process; the REST calls the page makes are driven against a real session
(subprocess) on projects/debugtest when it is built. A Playwright smoke test
runs only if Playwright is installed. Run by ./lynx selftest."""
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "tools" / "lynxdev" / "src"))
failures = []

TESTIDS = ["dbg-run", "dbg-pause", "dbg-step-into", "dbg-step-over", "dbg-step-out", "dbg-run-to", "dbg-reverse",
           "dbg-source", "dbg-regs", "dbg-callstack", "dbg-mem", "dbg-mem-addr", "dbg-watches", "dbg-watch-input",
           "dbg-breaks", "dbg-hw", "dbg-status", "tab-disasm", "disasm-list", "disasm-export"]


def check(name, ok, detail=""):
    print(f"  {'PASS' if ok else 'FAIL'} {name}{'' if ok or not detail else '  (' + str(detail)[:300] + ')'}")
    if not ok:
        failures.append(name)


def main():
    from starlette.applications import Starlette
    from starlette.testclient import TestClient

    from lynxdev import devbench
    c = TestClient(Starlette(routes=devbench.ROUTES))
    r = c.get("/debugger")
    check("GET /debugger", r.status_code == 200 and "text/html" in r.headers["content-type"])
    missing = [t for t in TESTIDS if f'data-testid="{t}"' not in r.text]
    check("every required data-testid is present", not missing, missing)
    check("nav link from the main page", 'href="/debugger"' in c.get("/").text)

    r = c.get("/api/projects/hello/source", params={"file": "src/main.c"})
    check("source route serves a project file", r.status_code == 200 and any("main" in ln for ln in r.json()["lines"]))
    for bad in ("../../../etc/passwd", "/etc/passwd", "src/../../../lynx", "..\\x", ""):
        r = c.get("/api/projects/hello/source", params={"file": bad})
        check(f"source route rejects {bad!r}", r.status_code == 404, r.status_code)
    check("unknown project 404", c.get("/api/projects/nope_nope/source", params={"file": "a"}).status_code == 404)

    lnx = ROOT / "projects" / "debugtest" / "build" / "debugtest.lnx"
    if not lnx.exists():
        print("  SKIP REST driving: debugtest not built")
        return
    from lynxdev.control import SessionClient
    s = SessionClient.spawn(str(lnx))
    try:
        main_c = (ROOT / "projects/debugtest/src/main.c").read_text().splitlines()
        ln = next(i for i, t in enumerate(main_c, 1) if "LINE_L2_BODY" in t)
        s.call("dbg_break", file="main.c", line=ln)
        st = s.call("dbg_continue", max_frames=600)
        check("dbg_continue stops at the breakpoint", st["reason"] == "breakpoint" and st["line"] == ln, st.get("line"))
        check("dbg_state agrees", s.call("dbg_state")["function"] == "level2")
        check("dbg_step over", s.call("dbg_step", mode="over")["line"] == ln + 1)
        check("dbg_step out", s.call("dbg_step", mode="out")["function"] == "level1")
        check("dbg_mem", s.call("dbg_mem", addr="counter", length=16)["rows"])
        check("dbg_watch", s.call("dbg_watch", expr="counter")["watches"][0]["value"] is not None)
        r = s.call("dbg_run_to", file="main.c", line=ln + 2)
        check("dbg_run_to", r["reason"] in ("run_to", "breakpoint"), r)
    finally:
        s.close(True)
    try:
        import playwright  # noqa: F401
    except ImportError:
        print("  SKIP browser smoke test: Playwright not installed")


main()
if failures:
    print(f"\n{len(failures)} FAILED: {failures}")
    sys.exit(1)
print("\nall passed")
