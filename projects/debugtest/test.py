"""debugtest: builds, runs to completion, counter reaches 5. (The debugger's own
tests are tools/lynxdev/tests/test_debugger.py.)"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools" / "lynxdev" / "src"))
from lynxdev.emu import Emulator  # noqa: E402

with Emulator() as emu:
    emu.load(Path(__file__).resolve().parent / "build" / "debugtest.lnx")
    ok = emu.run_until("debugtest: done total=", 600)
    print(f"  {'PASS' if ok else 'FAIL'} debugtest runs to completion")
    good = ok and "counter=5 " in "\n".join(emu.debug_log)
    print(f"  {'PASS' if good else 'FAIL'} counter reached 5")
    sys.exit(0 if good else 1)
