import pytest

from lynxdev.symbols import Symbols

LBL = """al 002090 ._main
al 002100 .helper
al 002104 .@loop
al 002110 .L0012
al 000100 .__STACKSIZE__
"""
MAP = """Modules list:
-------------

Segment list:
-------------
Name                   Start     End    Size  Align
----------------------------------------------------
CODE                  000200  0021FF  002000  00001
DATA                  002200  0022FF  000100  00001

Exports list by name:
---------------------
_main                     002090 RLA    _helper                   002100 RLA
__BEGIN__                 000001 REA    _data_val                 002210 RLA

Exports list by value:
----------------------
"""


@pytest.fixture
def syms(tmp_path):
    (tmp_path / "p.lbl").write_text(LBL)
    (tmp_path / "p.map").write_text(MAP)
    return Symbols.load(tmp_path / "p.lnx")


def test_load_lbl_and_map(syms):
    assert syms.lookup("main") == 0x2090 == syms.lookup("_main")
    assert "__STACKSIZE__" not in syms.addr
    assert syms.info["@loop"]["scope"] == "local"
    assert syms.info["_data_val"]["scope"] == "public"
    assert syms.addr["_data_val"] == 0x2210
    code = next(s for s in syms.segments if s["name"] == "CODE")
    assert (code["start"], code["end"], code["size"]) == (0x200, 0x21FF, 0x2000)
    assert len(syms.segments) == 2


def test_resolve_expressions(syms):
    assert syms.resolve(0x1234) == 0x1234
    assert syms.resolve("$1234") == 0x1234
    assert syms.resolve("0x1234") == 0x1234
    assert syms.resolve("1234h") == 0x1234
    assert syms.resolve("100") == 100
    assert syms.resolve("main+4") == 0x2094
    assert syms.resolve("main-0x10") == 0x2080
    assert syms.resolve("pc+2", {"PC": 0x500}) == 0x502
    with pytest.raises(ValueError):
        syms.resolve("nosuchsymbol")
    with pytest.raises(ValueError):
        syms.resolve("$10000")


def test_name_of_and_search(syms):
    assert syms.name_of(0x2090) == "_main"
    assert syms.name_of(0x2093) == "_main+0x3"
    assert syms.name_of(0x2105) == "_helper+0x5"       # named beats @loop at 0x2104
    assert syms.name_of(0x2112) == "_helper+0x12"      # and beats L0012
    assert syms.name_of(0x0050) is None                # nothing within 0x1000 below
    found = syms.search("^_")
    assert [d["name"] for d in found] == ["_main", "_helper", "_data_val"]
    assert len(syms.search("", limit=2)) == 2
    assert syms.segment_of(0x2090) == "CODE"
    assert syms.segment_of(0x2250) == "DATA"
    assert syms.segment_of(0x9000) is None
