import pytest

from lynxdev.symbols import Symbols

ROOT = __import__("pathlib").Path(__file__).resolve().parents[4]


@pytest.mark.parametrize("proj", ["hello", "sdktest"])
def test_hello_and_sdktest_images(proj):
    lnx = ROOT / "projects" / proj / "build" / f"{proj}.lnx"
    if not lnx.exists():
        pytest.skip(f"{lnx} not built (run scripts/ci-sdk-build.sh)")
    data = lnx.read_bytes()
    assert data[:4] == b"LYNX" and len(data) > 64
    syms = Symbols.load(lnx)
    main = syms.lookup("main")
    assert main is not None and 0x200 <= main < 0xFFFF
    assert syms.segment_of(main) is not None
    assert syms.name_of(main) in ("_main", "main")
