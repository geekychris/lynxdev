"""lynxrnd.h takes the core's rnd.h, not a game's own src/rnd.h (RETROKIT-47)."""
import os
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[4]
CC65_BIN = ROOT / "build" / "cc65" / "bin"


def test_game_rnd_h_does_not_replace_the_cores(tmp_path: Path) -> None:
    path = f"{CC65_BIN}{os.pathsep}{os.environ['PATH']}"
    if not shutil.which("cl65", path=path):
        pytest.skip("no cc65 (run scripts/ci-toolchain.sh)")
    (tmp_path / "Makefile").write_text("NAME := shadow\ninclude $(LYNX_SDK)/project.mk\n")
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "rnd.h").write_text("/* the game's own header of the same name */\n")
    (tmp_path / "src" / "main.c").write_text(
        '#include "lynxrnd.h"\nint main(void) { rnd_seed(1); return rnd8() + rnd_range(6); }\n')
    result = subprocess.run(
        [str(ROOT / "bin" / "lynx-make"), "-C", str(tmp_path)],
        env={**os.environ, "PATH": path, "LYNX_NATIVE": "1"}, capture_output=True, text=True,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    assert (tmp_path / "build" / "shadow.lnx").is_file()
