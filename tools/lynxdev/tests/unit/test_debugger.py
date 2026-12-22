"""Debugger logic against a fake emulator (no emulator process)."""
import shutil
from pathlib import Path

import pytest

from lynxdev.debugger import Debugger, DebuggerError
from lynxdev.symbols import Symbols

FIX = Path(__file__).resolve().parents[1] / "fixtures" / "mini.dbg"


class FakeEmu:
    def __init__(self, tmp):
        shutil.copy(FIX, tmp / "mini.dbg")
        self.program = str(tmp / "mini.lnx")
        self.symbols = Symbols()
        self.symbols.addr.update({"_main": 0x400, "_counter": 0x800, "sp": 0x20})
        self.mem = bytearray(0x10000)
        self.mem[0x800:0x802] = (0x7FFF).to_bytes(2, "little")
        self.mem[0x20:0x22] = (0x9000).to_bytes(2, "little")
        self.mem[0x9000] = 0x85                # local x (offs=-2, the only local: sp+0)
        self.pc = 0x400
        self.s = 0xF0
        self.cmds = []
        self.pcs = []          # scripted pcs for stepi
        self.last_stop = None
        self.states = []
        self.last_state_midframe = False
        self._id = 0
        self.bt = []
        self.cont_result = {"why": "breakpoint", "id": 0, "pc": 0x406}

    def regs(self):
        return {"A": 1, "X": 2, "Y": 3, "S": self.s, "P": 0x82, "PC": self.pc, "FLAGS": "NZ"}

    def addr(self, e):
        if isinstance(e, int):
            return e
        if str(e).startswith("$"):
            return int(e[1:], 16)
        v = self.symbols.lookup(e)
        if v is None:
            raise ValueError(e)
        return v

    def read_mem(self, a, n=1, space="cpu"):
        return bytes(self.mem[a:a + n])

    def peek16(self, a):
        return self.mem[a] | self.mem[a + 1] << 8

    def _res(self, **kw):
        return {"why": "steps", "pc": self.pc, "regs": self.regs(), **kw}

    def stepi(self, n=1):
        self.cmds.append("stepi")
        self.pc = self.pcs.pop(0)
        return self._res()

    def step_over(self):
        self.cmds.append("step_over")
        self.pc = self.pcs.pop(0)
        return self._res()

    def _new(self):
        self._id += 1
        return self._id

    def break_at(self, a):
        i = self._new()
        self.cmds.append(f"break {a:04X}")
        return {"index": i, "addr": a}

    def break_if(self, cond, desc=None, addr=None):
        i = self._new()
        self.cmds.append(f"break_if {cond}")
        return {"index": i, "condition": cond}

    def watch(self, a, length=1, kind="w"):
        self.cmds.append(f"watch {a:04X} {length} {kind}")
        return {"index": self._new(), "addr": a, "length": length, "kind": kind}

    def delete(self, index=None, addr=None):
        self.cmds.append(f"delete {index}")

    def breakpoints(self):
        return {"breakpoints": [], "watchpoints": []}

    def continue_(self, max_frames=500):
        self.cmds.append("continue")
        r = dict(self.cont_result)
        self.pc = r["pc"]
        return r

    def backtrace(self, items=8):
        return self.bt

    def save_state(self, path):
        Path(path).write_bytes(b"x")
        self.states.append((str(path), self.pc))
        return str(path)

    def load_state(self, path):
        self.pc = dict(self.states)[str(Path(path))]
        self.cmds.append("load_state")

    def pause(self):
        pass


@pytest.fixture
def dbg(tmp_path):
    emu = FakeEmu(tmp_path)
    return Debugger(emu, snapshot_dir=tmp_path / "snaps")


def test_where_and_callstack(dbg):
    dbg.emu.pc = 0x402
    dbg.emu.bt = [{"frame": 1, "sp": 0x1F1, "return": 0x40A, "caller": 0x407, "called": 0x400}]
    cs = dbg.callstack()
    assert cs[0]["function"] == "main" and cs[0]["line"] == 10 and cs[0]["file"] == "src/main.c"
    assert cs[1]["pc"] == 0x40A and cs[1]["line"] == 11 or cs[1]["line"] == 12
    assert dbg.state()["function"] == "main"


def test_step_over_uses_step_over_and_stops_on_new_line(dbg):
    dbg.emu.pcs = [0x402, 0x406]       # same line 10, then line 11 starts exactly at 0x406
    r = dbg.step("over")
    assert dbg.emu.cmds.count("step_over") == 2 and "stepi" not in dbg.emu.cmds
    assert r["reason"] == "step" and r["line"] == 11 and r["steps"] == 2


def test_step_into_insn(dbg):
    dbg.emu.pcs = [0x402]
    r = dbg.step("into", unit="insn")
    assert r["steps"] == 1 and dbg.emu.cmds.count("stepi") == 1


def test_step_stops_on_breakpoint(dbg):
    dbg.emu.pcs = [0x402]
    dbg.emu.stepi = lambda n=1: {"why": "breakpoint", "pc": 0x402, "id": 3, "regs": {}}
    assert dbg.step("into")["reason"] == "breakpoint"


def test_step_out_breaks_at_return_address(dbg):
    dbg.emu.bt = [{"frame": 1, "sp": 0x1F1, "return": 0x40B, "caller": 0x408, "called": 0x400}]
    dbg.emu.cont_result = {"why": "breakpoint", "id": 1, "pc": 0x40B}
    r = dbg.step("out")
    cond = [c for c in dbg.emu.cmds if c.startswith("break_if")][0]
    assert "PC=$040B" in cond and "S>=$F2" in cond
    assert r["reason"] == "step" and r["returned_to"] == 0x40B
    assert "delete 1" in dbg.emu.cmds


def test_step_out_without_caller(dbg):
    with pytest.raises(DebuggerError):
        dbg.step("out")


def test_run_to_cursor_resolves_line(dbg):
    dbg.emu.cont_result = {"why": "breakpoint", "id": 1, "pc": 0x40A}
    r = dbg.run_to(file="main.c", line=12)
    assert "break 040A" in dbg.emu.cmds and "continue" in dbg.emu.cmds
    assert r["reason"] == "run_to" and "delete 1" in dbg.emu.cmds
    with pytest.raises(DebuggerError):
        dbg.run_to(file="main.c", line=99)
    with pytest.raises(DebuggerError):
        dbg.run_to()


def test_breakpoints_and_conditions(dbg):
    b = dbg.set_break(file="main.c", line=11)
    assert b["addrs"] == [0x406] and b["line"] == 11
    c = dbg.set_break(function="main", condition="A=5")
    assert "break_if PC=$0400 AND (A=5)" in dbg.emu.cmds
    assert len(dbg.breaks()["breakpoints"]) == 2
    dbg.clear_break(b["id"])
    assert len(dbg.breaks()["breakpoints"]) == 1
    with pytest.raises(DebuggerError):
        dbg.clear_break(99)
    dbg.clear_break()
    assert not dbg.sbreaks and c["id"] != b["id"]


def test_watchpoint_arming(dbg):
    for kind in ("r", "w", "rw"):
        w = dbg.watchpoint("counter", kind)
        assert w["addr"] == 0x800 and w["size"] == 2
    assert dbg.emu.cmds == ["watch 0800 2 r", "watch 0800 2 w", "watch 0800 2 rw"]


def test_watch_expression_formats(dbg):
    assert dbg.eval("counter")["value"] == 0x7FFF
    assert dbg.eval("counter:hex")["value"] == "$7FFF"
    assert dbg.eval("counter:s16")["value"] == 0x7FFF
    dbg.emu.mem[0x800:0x802] = (0xFFFE).to_bytes(2, "little")
    assert dbg.eval("counter:s16")["value"] == -2
    assert dbg.eval("$0800:bytes*2")["value"] == "fe ff"
    dbg.emu.mem[0x900:0x904] = b"Hi\0x"
    assert dbg.eval("$0900:str")["value"] == "Hi"
    assert dbg.eval("$0900[1]:chr")["value"] == "i"
    assert dbg.eval("counter")["symbol"] == "_counter"
    dbg.emu.pc = 0x402
    x = dbg.eval("x")
    assert x["kind"] == "local" and x["addr"] == 0x9000 and x["value"] == 0x85
    with pytest.raises(DebuggerError):
        dbg.eval("no such!")
    with pytest.raises(DebuggerError):
        dbg.eval("nosuchsym")
    with pytest.raises(DebuggerError):
        dbg.eval("counter:float")


def test_local_address_uses_c_sp_and_frame_size(tmp_path):
    emu = FakeEmu(tmp_path)
    # x at offs=-1 (below the entry sp), y at offs=0 (the last parameter): a 1-byte frame
    text = FIX.read_text().replace("sc=auto,offs=-2", "sc=auto,offs=-1")
    (tmp_path / "mini.dbg").write_text(text + 'csym\tid=9,name="y",scope=1,type=0,sc=auto\n')
    del emu.symbols.addr["sp"]
    emu.symbols.addr["c_sp"] = 0            # zero page address 0, as cc65 links it
    emu.mem[0:2] = (0x9000).to_bytes(2, "little")
    d = Debugger(emu, snapshot_dir=tmp_path / "snaps")
    emu.pc = 0x402
    assert d.eval("y")["addr"] == 0x9001
    assert d.eval("x")["addr"] == 0x9000


def test_step_into_skips_sourceless_code(confined):
    d, proj, _, _ = confined
    emu = d.emu
    (proj / "build" / "mini.dbg").write_text(
        'file\tid=0,name="src/main.c"\nfile\tid=1,name="runtime/pusha.s"\n'
        'seg\tid=0,name="CODE",start=0x400,size=0x40\n'
        'span\tid=0,seg=0,start=0,size=4\nspan\tid=1,seg=0,start=4,size=4\n'
        'span\tid=2,seg=0,start=8,size=4\n'
        'line\tid=0,file=0,line=1,type=1,span=0\nline\tid=1,file=1,line=9,span=1\n'
        'line\tid=2,file=0,line=2,type=1,span=2\n')
    emu.pcs = [0x404, 0x408]
    r = d.step("into")
    assert r["regs"]["PC"] == 0x408
    assert r["file"] == "src/main.c" and r["line"] == 2 and r["steps"] == 2


def test_watch_list(dbg):
    dbg.add_watch_expr("counter")
    w = dbg.evaluate_watches()["watches"]
    assert w[0]["value"] == 0x7FFF
    with pytest.raises(DebuggerError):
        dbg.add_watch_expr("zzz")
    assert dbg.remove_watch_expr()["watches"] == []
    with pytest.raises(DebuggerError):
        dbg.remove_watch_expr(77)


def test_mem_symbols(dbg):
    m = dbg.mem("counter", 20)
    assert m["rows"][0]["symbols"][0]["name"] == "_counter"
    assert m["rows"][0]["addr"] == 0x800 and len(m["rows"]) == 2


def test_arg_validation(dbg):
    with pytest.raises(DebuggerError):
        dbg.step("sideways")
    with pytest.raises(DebuggerError):
        dbg.step("into", unit="word")
    with pytest.raises(DebuggerError):
        dbg.hardware("blitter")
    with pytest.raises(DebuggerError):
        dbg.reverse_step()


def test_reverse_step_restores_snapshot(dbg):
    dbg.emu.pcs = [0x402]
    dbg.step("into", unit="insn")
    assert dbg.emu.pc == 0x402 and len(dbg.history) == 1
    r = dbg.reverse_step()
    assert dbg.emu.pc == 0x400 and r["reason"] == "reverse" and not dbg.history


def test_history_ring_is_bounded(dbg):
    dbg.max_history = 3
    for _ in range(6):
        dbg.cont()
    assert len(dbg.history) == 3
    assert len(list(Path(dbg._snapdir).glob("*.lys"))) == 3
    dbg.close()


# ---------------------------------------------------------------- source_path confinement

@pytest.fixture
def confined(tmp_path, monkeypatch):
    repo = tmp_path / "repo"
    (repo / "sdk" / "include").mkdir(parents=True)
    proj = repo / "projects" / "p"
    (proj / "src").mkdir(parents=True)
    (proj / "build").mkdir()
    (proj / "src" / "main.c").write_text("int main(void){}\n")
    (repo / "sdk" / "include" / "x.h").write_text("//h\n")
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "secret.c").write_text("secret\n")
    (proj / "src" / "evil.c").symlink_to(outside / "secret.c")
    monkeypatch.setattr("lynxdev.debugger.repo_root", lambda: repo)
    emu = FakeEmu(proj / "build")
    return Debugger(emu, snapshot_dir=tmp_path / "snaps"), proj, repo, outside


def test_source_path_accepts_inside(confined):
    d, proj, repo, _ = confined
    assert d.source_path("src/main.c") == (proj / "src" / "main.c").resolve()
    assert d.source_path(str(proj / "src" / "main.c")) == (proj / "src" / "main.c").resolve()
    assert d.source_path("include/x.h") == (repo / "sdk" / "include" / "x.h").resolve()
    assert d.source_path(str(repo / "sdk" / "include" / "x.h")) is not None
    assert d.source_path("/elsewhere/main.c") is None


def test_source_path_refuses_outside(confined):
    d, proj, repo, outside = confined
    assert d.source_path(str(outside / "secret.c")) is None
    assert d.source_path("/etc/passwd") is None
    assert d.source_path("../../../outside/secret.c") is None
    assert d.source_path("src/evil.c") is None                  # symlink escaping the project
    assert d.source_path(str(proj / "src" / "evil.c")) is None
    with pytest.raises(DebuggerError, match="not found"):
        d.source("/etc/passwd")
