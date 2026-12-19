"""Disassemble the built hello and debugtest images, export ca65 source, assemble
and link it flat with ca65/ld65 and compare with the original bytes. Skipped (with a
reason) when the cc65 tools or the builds are missing. Run by ./lynx selftest."""
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "tools" / "lynxdev" / "src"))

from lynxdev.disasm import Disassembly  # noqa: E402

failures = []


def check(name, ok, detail=""):
    print(f"  {'PASS' if ok else 'FAIL'} {name}{'' if ok or not detail else '  (' + str(detail)[:600] + ')'}")
    if not ok:
        failures.append(name)


def tool(name):
    for cand in (shutil.which(name), ROOT / "build" / "cc65" / "bin" / name):
        if cand and Path(cand).exists():
            return str(cand)
    return None


def main():
    ca65, ld65 = tool("ca65"), tool("ld65")
    if not (ca65 and ld65):
        print("  SKIP ca65/ld65 not found (set LYNX_NATIVE=1 with cc65 on PATH)")
        return
    for proj in ("hello", "debugtest"):
        lnx = ROOT / "projects" / proj / "build" / f"{proj}.lnx"
        if not lnx.exists():
            print(f"  SKIP {proj}: not built")
            continue
        d = Disassembly.from_program(lnx)
        with tempfile.TemporaryDirectory() as td:
            info = d.export_ca65(Path(td) / proj)
            r = subprocess.run([ca65, "-o", f"{proj}.o", f"{proj}.s"], cwd=td, capture_output=True, text=True)
            check(f"{proj}: ca65 accepts the export", r.returncode == 0, r.stderr)
            if r.returncode:
                continue
            r = subprocess.run([ld65, "-C", f"{proj}.cfg", "-o", "unused", f"{proj}.o"], cwd=td,
                               capture_output=True, text=True)
            check(f"{proj}: ld65 links it", r.returncode == 0, r.stderr)
            if r.returncode:
                continue
            same = all((Path(td) / b).read_bytes() == d.mem[reg["start"]:reg["end"]]
                       for b, reg in zip(info["bins"], info["regions"]))
            check(f"{proj}: output is byte-identical to the image ({d.stats()['bytes']} bytes)", same)


main()
if failures:
    sys.exit(1)
