from pathlib import Path

from lynxdev.dbginfo import DebugInfo

FIX = Path(__file__).resolve().parents[1] / "fixtures" / "mini.dbg"


def test_lines_and_addrs():
    d = DebugInfo.load(FIX)
    assert d
    assert d.line_at(0x400) == ("src/main.c", 10)
    assert d.line_at(0x406) == ("src/main.c", 11)
    assert d.line_at(0x40a) == ("src/main.c", 12)
    assert d.line_at(0x410) == ("src/main.c", 12)      # second span of the same line
    assert d.line_at(0x410 + 7) is not None
    assert d.line_at(0x410) == ("src/main.c", 12)
    assert d.line_at(0x7000) is None
    assert d.addrs("main.c", 12) == [0x40a, 0x410]
    assert d.addrs("src/main.c", 10) == [0x400]
    assert d.addrs("asm.s", 3) == [0x410]
    assert d.nearest_line("main.c", 13, 0) is None
    assert d.nearest_line("main.c", 9)[0] == 10
    assert d.files_list() == ["src/asm.s", "src/main.c"]


def test_functions_and_symbols():
    d = DebugInfo.load(FIX)
    f = d.function_at(0x405)
    assert f["name"] == "main" and f["start"] == 0x400 and f["size"] == 24
    assert d.function_at(0x418) is None
    assert d.function("_main")["start"] == 0x400
    g = d.globals()
    assert g == [{"name": "counter", "addr": 0x800, "size": 2, "sc": "ext"}]
    loc = d.locals_at(0x402)
    assert loc[0]["name"] == "x" and loc[0]["offs"] == -2 and loc[0]["sc"] == "auto"
    assert d.locals_at(0x7000) == []


def test_missing_and_empty(tmp_path):
    assert not DebugInfo.load(tmp_path / "nope.lnx")
    assert not DebugInfo.load(None)
    (tmp_path / "e.dbg").write_text("")
    e = DebugInfo.load(tmp_path / "e.lnx")
    assert e.line_at(0x400) is None and e.addrs("x.c", 1) == [] and e.functions() == []
    (tmp_path / "g.dbg").write_text("garbage\nline\tid=x\n")
    assert DebugInfo.load(tmp_path / "g.dbg").files_list() == []


def test_segments():
    segs = DebugInfo.load(FIX).segments()
    assert segs[0]["name"] == "CODE" and segs[0]["start"] == 0x400 and segs[0]["ooffs"] == 64
    assert segs[1]["name"] == "BSS" and segs[1]["ooffs"] == -1
