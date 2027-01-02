"""Run coretest (the shared 6502 core on the 65SC02; `./lynx test coretest` and CI)."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools" / "lynxdev" / "src"))

from lynxdev.emu import Emulator  # noqa: E402

PROG = Path(__file__).resolve().parent / "build" / "coretest.lnx"

with Emulator() as emu:
    emu.load(PROG)
    done = emu.run_until("LYNX:DONE", 30000)
    log = [line for line in emu.debug_log if line.startswith(("coretest:", "LYNX:"))]
    print("\n".join(log))

ok = bool(done) and "coretest: rnd n=5" in log and not any(line.startswith("LYNX:FAIL") for line in log)
print(f"{'PASS' if ok else 'FAIL'}: coretest")
sys.exit(0 if ok else 1)
