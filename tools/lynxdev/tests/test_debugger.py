"""Debugger against the real emulator on projects/debugtest (build it first):
break at level2 -> call stack, step into/over/out, watchpoint, conditional
breakpoint, memory symbols, Suzy/Mikey inspectors, reverse step.
Run by ./lynx selftest and the CI emulator loop."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "tools" / "lynxdev" / "src"))

from lynxdev.debugger import Debugger  # noqa: E402
from lynxdev.emu import Emulator  # noqa: E402

PROJ = ROOT / "projects" / "debugtest"
LNX = PROJ / "build" / "debugtest.lnx"
failures = []


def check(name, ok, detail=""):
    print(f"  {'PASS' if ok else 'FAIL'} {name}{'' if ok or not detail else '  (' + str(detail)[:400] + ')'}")
    if not ok:
        failures.append(name)


def marker(text):
    for i, ln in enumerate((PROJ / "src" / "main.c").read_text().splitlines(), 1):
        if text in ln:
            return i
    raise SystemExit(f"marker {text} not in main.c")


def break_here(d, line):
    """Drop every breakpoint and watchpoint, then run to the next hit of main.c:line."""
    d.clear_break()
    d.emu.delete()
    d.set_break(file="main.c", line=line)
    return d.cont(600)


def reboot(emu, d):
    d.clear_break()
    emu.delete()
    emu.load(str(LNX))


def check_real_dbg(emu, d, l2_ret):
    """The .dbg as the real ld65 writes it: locals, sizes, long spans, step into."""
    reboot(emu, d)
    break_here(d, l2_ret)
    try:
        n, r = d.eval("n"), d.eval("r")
        check("locals n and r at LINE_L2_RET",
              (n["value"], n["kind"], r["value"], r["kind"]) == (0, "local", 1, "local"),
              (n, r))
    except ValueError as e:
        check("locals n and r at LINE_L2_RET", False, e)
    check("imported global has its size", d.eval("frame_count")["size"] == 2, d.eval("frame_count"))
    info = d.info
    missing = [a for (start, size, *_) in info._addr_lines for a in range(start, start + size)
               if info.line_at(a) is None]
    check("every address of every line span has a line", not missing, (len(missing), missing[:5]))
    check("function size is its code size", info.function("lynx_log")["size"] < 256, info.function("lynx_log"))
    reboot(emu, d)
    break_here(d, marker("LINE_L1_CALL"))
    r = d.step("into")
    check("step into skips the runtime", r.get("function") == "level2" and r.get("file", "").endswith("main.c"),
          (r.get("function"), r.get("file"), r.get("line")))


def snapshot(emu):
    return {"regs": emu.regs(), "screen": emu.screen_hash(), "ram": emu.read_mem(0, 0x10000, space="ram"),
            "hw": emu.hw()}


def differing(a, b):
    out = [k for k in a if a[k] != b[k]]
    if "hw" in out:
        out += [f"{c}.{k}" for c in a["hw"] for k in a["hw"][c] if a["hw"][c][k] != b["hw"][c][k]]
    return out


def check_reverse_exact(emu, d, line):
    reboot(emu, d)
    break_here(d, line)
    break_here(d, line)          # a later round: sprite chains have run
    for label, resume in (("step", lambda: d.step("over")), ("cont(3)", lambda: (d.clear_break(), d.cont(3)))):
        before = snapshot(emu)
        resume()
        after = snapshot(emu)
        d.reverse_step()
        back = snapshot(emu)
        check(f"reverse-step after {label} is exact", back == before, differing(before, back))
        resume()
        again = snapshot(emu)
        check(f"repeating {label} after reverse gives the same state", again == after, differing(after, again))
        d.reverse_step()


def main():
    if not LNX.exists():
        print(f"  SKIP debugtest not built ({LNX}); ./lynx build debugtest")
        return
    L2_BODY, L2_CALL, L2_RET = marker("LINE_L2_BODY"), marker("LINE_L2_CALL"), marker("LINE_L2_RET")
    with Emulator() as emu:
        emu.load(str(LNX))
        d = Debugger(emu)
        check("debug info loaded", bool(d.info) and d.info.function("level2") is not None)
        d.set_break(file="main.c", line=L2_BODY)
        r = d.cont(600)
        check("break at level2", r["reason"] == "breakpoint" and r.get("function") == "level2" and r.get("line") == L2_BODY, r)
        names = [f.get("function") for f in r["callstack"]]
        check("call stack main/level1/level2", names[:3] == ["level2", "level1", "main"], names)

        r = d.step("over")
        check("step over -> next line", r["reason"] == "step" and r["line"] == L2_CALL, r.get("line"))
        r = d.step("into")
        check("step into asm_bump", r.get("function") in (None, "asm_bump") and "bump.s" in (r.get("file") or ""), r.get("file"))
        pc_before = emu.regs()["PC"]
        r = d.step("out")
        check("step out returns to level2", r.get("function") == "level2" and r.get("line") in (L2_CALL, L2_RET), r)
        rev = d.reverse_step()
        check("reverse undoes step out", rev["reason"] == "reverse" and rev["regs"]["PC"] == pc_before, rev["regs"])

        d.clear_break()
        d.watchpoint("counter", "w")
        r = d.cont(600)
        check("watch stops with old/new", r["reason"] == "watchpoint" and r.get("watch", {}).get("old") is not None, r.get("watch"))
        emu.delete()

        d.reverse_step()
        s0 = (emu.regs(), emu.screen_hash())
        d.step("into", unit="insn")
        d.reverse_step()
        check("reverse-step: identical regs and screen hash", (emu.regs(), emu.screen_hash()) == s0)

        m = d.mem("counter", 4)
        check("memory view names the symbol", any(s["name"] == "_counter" for row in m["rows"] for s in row["symbols"]))
        hw = d.hardware()
        raw = emu.hw()
        check("inspectors match hw()", hw["suzy"]["sprctl0"] == raw["suzy"]["sprctl0"]
              and hw["mikey"]["timers"][0]["backup"] == raw["mikey"]["tim0bkup"])

        d.set_break(file="main.c", line=marker("LINE_MAIN_CALL"), condition="X>=3")
        d.cont(600)
        i = d.eval("counter")["value"]
        check("conditional breakpoint evaluates", isinstance(i, int))

        check_real_dbg(emu, d, L2_RET)
        check_reverse_exact(emu, d, L2_BODY)

        # path confinement over the session command table
        from lynxdev.session import Session
        cmds = Session(emu, {}).commands()
        for name, fn, kw in (("dbg_source /etc/passwd", cmds["dbg_source"][0], {"file": "/etc/passwd"}),
                             ("disasm_export /tmp", cmds["disasm_export"][0], {"path": "/tmp/lynxdev-x-disasm"})):
            try:
                fn(**kw)
                check(f"{name} is refused", False)
            except ValueError as e:
                check(f"{name} is refused", True, e)
        check("dbg_source in-project still works", cmds["dbg_source"][0](file="main.c")["lines"] is not None)
        d.close()


main()
if failures:
    print(f"\n{len(failures)} FAILED: {failures}")
    sys.exit(1)
print("\nall passed")
