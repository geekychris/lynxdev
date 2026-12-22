from pathlib import Path

import pytest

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


def test_line_at_long_span():
    d = DebugInfo()
    d.parse('file\tid=0,name="a.c"\n'
            'seg\tid=0,name="CODE",start=0x400,size=0x200\n'
            'span\tid=0,seg=0,start=0,size=177\n'
            'line\tid=0,file=0,line=7,type=1,span=0\n')
    assert d.line_at(0x400 + 100) == ("a.c", 7)
    assert d.line_at(0x400 + 176) == ("a.c", 7)
    assert d.line_at(0x400 + 177) is None


def _scope_dbg(size_field: str) -> str:
    return ('seg\tid=0,name="CODE",start=0x400,size=0x200\n'
            'seg\tid=1,name="BSS",start=0x2000,size=0x10\n'
            'span\tid=0,seg=1,start=0,size=4\n'
            'span\tid=1,seg=0,start=0,size=99\n'
            f'scope\tid=1,name="_f",type=scope{size_field},sym=0,span=0+1\n'
            'sym\tid=0,name="_f",val=0x400,seg=0,type=lab\n')


@pytest.mark.parametrize("size_field", [",size=99", ""])
def test_function_range_ignores_other_segments(size_field):
    d = DebugInfo()
    d.parse(_scope_dbg(size_field))
    f = d.function("f")
    assert f["start"] == 0x400 and f["size"] == 99


def test_global_through_import_sym():
    d = DebugInfo()
    d.parse('sym\tid=0,name="_frame_count",type=imp,exp=1\n'
            'sym\tid=1,name="_frame_count",size=2,val=0x22B8,seg=0,type=lab\n'
            'csym\tid=0,name="frame_count",scope=0,sc=ext,sym=0\n')
    assert d.globals() == [{"name": "frame_count", "addr": 0x22B8, "size": 2, "sc": "ext"}]
