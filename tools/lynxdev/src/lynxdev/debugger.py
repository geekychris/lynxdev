"""Source-level debugger on top of the Emulator's breakpoints, watchpoints,
stepping and save states. One Debugger per session (session.py `dbg_*` commands).

  step into / over / out (source line or instruction), run to cursor,
  breakpoints at file:line / function / address with conditions,
  hardware watchpoints (r/w/rw) with old/new values, watch expressions
  (globals, locals, arrays, *ptr, with a format), a best-effort call stack,
  a memory view with symbols, Suzy / Mikey inspectors, and reverse-step /
  reverse-continue from snapshots taken at every resume (deterministic).

Source lines come from the ld65 .dbg (dbginfo.py). Everything degrades to
addresses and symbols when there is no .dbg.
"""
from __future__ import annotations

import re
import shutil
import tempfile
from pathlib import Path

from .dbginfo import DebugInfo
from .emu import repo_root


class DebuggerError(ValueError):
    pass


_FMT_SIZE = {"u8": 1, "s8": 1, "u16": 2, "s16": 2, "u32": 4, "s32": 4, "hex": None, "str": None,
             "bytes": None, "chr": 1}
_STEP_LIMIT = 4000          # instructions a line step may take before giving up


def _fmt_value(raw: bytes, fmt: str):
    if fmt in ("u8", "u16", "u32"):
        return int.from_bytes(raw, "little")
    if fmt in ("s8", "s16", "s32"):
        return int.from_bytes(raw, "little", signed=True)
    if fmt == "hex":
        return "$" + raw[::-1].hex().upper()
    if fmt == "str":
        return raw.split(b"\0")[0].decode("latin-1")
    if fmt == "chr":
        return chr(raw[0]) if 32 <= raw[0] < 127 else f"\\x{raw[0]:02x}"
    return raw.hex(" ")


class Debugger:
    def __init__(self, emu, snapshot_dir=None, history: int = 64):
        self.emu = emu
        self._dbg: DebugInfo | None = None
        self._dbg_for: str | None = None
        self.sbreaks: dict[int, dict] = {}        # id -> {file, line, addrs, emu_ids, condition}
        self.watches: dict[int, dict] = {}        # watch expressions: id -> {expr}
        self._next = 1
        self.history: list[dict] = []
        self.max_history = history
        self._snapdir = Path(snapshot_dir) if snapshot_dir else None
        self._snapn = 0
        self._src_cache: dict[str, list[str] | None] = {}

    # ------------------------------------------------------------ info

    @property
    def info(self) -> DebugInfo:
        prog = self.emu.program
        if self._dbg is None or self._dbg_for != prog:
            self._dbg = DebugInfo.load(prog) if prog else DebugInfo()
            self._dbg_for = prog
            self._src_cache.clear()
        return self._dbg

    def _project_dir(self) -> Path | None:
        prog = self.emu.program
        return Path(prog).resolve().parent.parent if prog else None

    def _source_roots(self) -> list[Path]:
        roots = [self._project_dir(), repo_root(), repo_root() / "sdk"]
        return [r.resolve() for r in roots if r]

    def source_path(self, file: str) -> Path | None:
        """A .dbg file name -> the real file (relative to the project dir, the repo or the SDK).

        Only files that resolve (symlinks followed) inside the project dir, the repo
        or the SDK are returned; anything else (absolute path elsewhere, '..' escape,
        escaping symlink) is refused as if it did not exist."""
        p = Path(file)
        roots = self._source_roots()

        def ok(c: Path) -> Path | None:
            try:
                r = c.resolve()
            except (OSError, RuntimeError):
                return None
            return r if r.is_file() and any(r.is_relative_to(b) for b in roots) else None

        if p.is_absolute():
            return ok(p)
        for base in roots:
            hit = ok(base / p)
            if hit:
                return hit
        pd = self._project_dir()
        return ok(pd / "src" / p.name) if pd else None

    def source_lines(self, file: str) -> list[str] | None:
        if file not in self._src_cache:
            sp = self.source_path(file)
            self._src_cache[file] = sp.read_text(errors="replace").splitlines() if sp else None
        return self._src_cache[file]

    def where(self, addr: int) -> dict:
        info = self.info
        out: dict = {"pc": addr, "symbol": self.emu.symbols.name_of(addr)}
        fl = info.line_at(addr)
        if fl:
            out["file"], out["line"] = fl
            src = self.source_lines(fl[0])
            if src and 0 < fl[1] <= len(src):
                out["text"] = src[fl[1] - 1].strip()
        fn = info.function_at(addr)
        if fn:
            out["function"] = fn["name"]
        return out

    # ------------------------------------------------------------ state

    def state(self) -> dict:
        r = self.emu.regs()
        st = {"regs": r, **self.where(r["PC"]), "stop": self.emu.last_stop,
              "has_debug_info": bool(self.info), "history": len(self.history)}
        st["callstack"] = self.callstack()
        return st

    def sources(self) -> dict:
        return {"files": [{"file": f, "path": str(self.source_path(f) or "")} for f in self.info.files_list()],
                "functions": [{"name": f["name"], "addr": f["start"], "size": f["size"]}
                              for f in self.info.functions()]}

    def source(self, file: str, around: int | None = None, context: int = 12, start: int = 1,
               count: int = 0) -> dict:
        lines = self.source_lines(file)
        if lines is None:
            raise DebuggerError(f"source {file!r} not found")
        if around:
            start, count = max(1, int(around) - int(context)), 2 * int(context) + 1
        count = int(count) or len(lines)
        sel = lines[start - 1:start - 1 + count]
        bps = {}
        for b in self.sbreaks.values():
            if b.get("file") and (b["file"].endswith(file) or file.endswith(b["file"])):
                bps[b["line"]] = b["id"]
        rows = [{"line": start + i, "text": t, "addrs": self.info.addrs(file, start + i),
                 "break": bps.get(start + i)} for i, t in enumerate(sel)]
        return {"file": file, "start": start, "lines": rows, "total": len(lines)}

    # ------------------------------------------------------------ call stack

    def callstack(self, limit: int = 16) -> list[dict]:
        """Best effort: the pc, then each JSR return address found on the hardware stack."""
        r = self.emu.regs()
        frames = [{"index": 0, **self.where(r["PC"])}]
        try:
            bt = self.emu.backtrace(limit)
        except Exception:
            bt = []
        for e in bt:
            if "return" not in e:
                continue
            ret = e["return"]
            f = {"index": len(frames), **self.where((ret - 1) & 0xFFFF), "caller": e.get("caller"),
                 "sp": e.get("sp")}
            f["pc"] = ret
            frames.append(f)
        return frames

    # ------------------------------------------------------------ resume & snapshots

    def _snapshot(self):
        """Save state before a resume so reverse-step can come back here."""
        if self._snapdir is None:
            self._snapdir = Path(tempfile.mkdtemp(prefix="lynxdev-dbg-"))
        self._snapdir.mkdir(parents=True, exist_ok=True)
        self._snapn += 1
        path = self._snapdir / f"s{self._snapn:06d}.lys"
        self.emu.save_state(path)
        self.history.append({"path": str(path), "pc": self.emu.regs()["PC"],
                             "midframe": bool(getattr(self.emu, "last_state_midframe", False))})
        while len(self.history) > self.max_history:
            self._drop(self.history.pop(0))

    @staticmethod
    def _drop(rec: dict):
        for suf in ("", ".lynxh"):
            Path(rec["path"] + suf).unlink(missing_ok=True)

    def _stop_result(self, r: dict, **extra) -> dict:
        out = {"reason": r.get("why") or r.get("reason")}
        for k in ("break", "id", "addr", "access", "insn_pc", "value", "old", "frame", "since_load"):
            if k in r:
                out[k] = r[k]
        out.update(self.state())
        if "old" in r:
            out["watch"] = {"addr": r.get("addr"), "old": r.get("old"), "new": r.get("value"),
                            "access": r.get("access")}
        out.update(extra)
        return out

    def step(self, mode: str = "into", unit: str = "line") -> dict:
        """mode: into | over | out.  unit: line (source line, needs the .dbg) | insn."""
        if mode not in ("into", "over", "out"):
            raise DebuggerError("mode: into, over or out")
        if unit not in ("line", "insn"):
            raise DebuggerError("unit: line or insn")
        self._snapshot()
        if mode == "out":
            return self._step_out()
        emu = self.emu
        start = emu.regs()["PC"]
        start_line = self.info.line_at(start)
        start_fn = self.info.function_at(start)
        # step into passes through code without source (the cc65 runtime)
        need_source = bool(mode == "into" and start_line and self.source_lines(start_line[0]) is not None)
        last: dict = {}
        n = 0
        while n < _STEP_LIMIT:
            n += 1
            last = emu.step_over() if mode == "over" else emu.stepi(1)
            if last.get("why") in ("breakpoint", "watchpoint", "cpu_jam"):
                return self._stop_result(last, steps=n)
            if unit == "insn" or not start_line:
                break
            pc = last["pc"]
            fl = self.info.line_at(pc)
            # stop when a different source line (or function) starts exactly at pc
            if fl and (fl != start_line or self.info.function_at(pc) != start_fn) \
                    and pc in self.info.addrs(*fl) \
                    and (not need_source or self.source_lines(fl[0]) is not None):
                break
        else:
            return self._stop_result(last, reason="step_limit", steps=n)
        return self._stop_result(last, reason="step", steps=n)

    def _step_out(self) -> dict:
        frames = self.callstack()
        if len(frames) < 2 or frames[1].get("sp") is None:
            raise DebuggerError("no caller found on the stack (step out needs a return address "
                                "on the hardware stack)")
        ret = frames[1]["pc"]
        s_after = (frames[1]["sp"] - 0x100) + 1       # S once the RTS has popped the address
        b = self.emu.break_if(f"PC=${ret:04X} AND S>=${s_after:02X}", desc=f"step out to ${ret:04X}", addr=ret)
        try:
            r = self.emu.continue_(500)
        finally:
            self.emu.delete(b["index"])
        reason = "step" if r.get("id") == b["index"] else r.get("why")
        return self._stop_result(r, reason=reason, returned_to=ret)

    def run_to(self, file: str | None = None, line: int | None = None, addr=None,
               max_frames: int = 500) -> dict:
        addrs = self._resolve_location(file, line, addr)
        self._snapshot()
        temps = []
        try:
            for a in addrs:
                temps.append(self.emu.break_at(a)["index"])
            r = self.emu.continue_(max_frames)
        finally:
            for i in temps:
                self.emu.delete(i)
        reason = "run_to" if r.get("why") == "breakpoint" and r.get("id") in temps else r.get("why")
        return self._stop_result(r, reason=reason)

    def cont(self, max_frames: int = 500) -> dict:
        self._snapshot()
        return self._stop_result(self.emu.continue_(max_frames))

    def pause(self) -> dict:
        self.emu.pause()
        return self.state()

    # ------------------------------------------------------------ breakpoints

    def _resolve_location(self, file=None, line=None, addr=None) -> list[int]:
        if addr is not None:
            return [self.emu.addr(addr)]
        if file is None or line is None:
            raise DebuggerError("give file and line, or addr")
        a = self.info.addrs(file, int(line))
        if not a:
            near = self.info.nearest_line(file, int(line))
            if not near:
                raise DebuggerError(f"no code at {file}:{line} (built? does the line have code?)")
            a = near[1]
        return a[:1]            # a line split over several spans (a loop): its first address

    def set_break(self, file: str | None = None, line: int | None = None, addr=None,
                  function: str | None = None, condition: str | None = None) -> dict:
        if function is not None:
            f = self.info.function(function)
            addr = f["start"] if f else function
        addrs = self._resolve_location(file, line, addr)
        bid = self._next
        self._next += 1
        ids = []
        for a in addrs:
            if condition:
                b = self.emu.break_if(f"PC=${a:04X} AND ({condition})", desc=condition, addr=a)
            else:
                b = self.emu.break_at(a)
            ids.append(b["index"])
        rec = {"id": bid, "addrs": addrs, "emu_ids": ids, "condition": condition}
        fl = self.info.line_at(addrs[0])
        if fl:
            rec["file"], rec["line"] = fl
        else:
            rec["symbol"] = self.emu.symbols.name_of(addrs[0])
        self.sbreaks[bid] = rec
        return rec

    def clear_break(self, id: int | None = None) -> dict:
        ids = list(self.sbreaks) if id is None else [int(id)]
        for i in ids:
            b = self.sbreaks.pop(i, None)
            if b is None:
                raise DebuggerError(f"no breakpoint {i}")
            for e in b["emu_ids"]:
                self.emu.delete(e)
        return self.breaks()

    def breaks(self) -> dict:
        ebp = self.emu.breakpoints()
        hits = {b["index"]: b.get("hits", 0) for b in ebp.get("breakpoints", [])}
        return {"breakpoints": [{**b, "hits": sum(hits.get(e, 0) for e in b["emu_ids"])}
                                for b in self.sbreaks.values()],
                "watchpoints": ebp.get("watchpoints", [])}

    # ------------------------------------------------------------ expressions

    _EXPR = re.compile(r"^\s*(\*)?\s*([\w$@.]+(?:[+-]\w+)?)\s*(?:\[\s*(\w+)\s*\])?"
                       r"\s*(?::\s*(\w+)(?:\s*\*\s*(\d+))?)?\s*$")

    def resolve_expr(self, expr: str) -> dict:
        """Expression -> {addr, size, fmt, kind}. Forms: name | name[i] | *name (pointer deref) |
        $addr | symbol+off, each with an optional :fmt (u8 s8 u16 s16 u32 s32 hex str chr bytes*N).
        Locals need the function's .dbg scope (and the cc65 software stack pointer, `c_sp`)."""
        m = self._EXPR.match(expr)
        if not m:
            raise DebuggerError(f"can't parse {expr!r}: name, name[i], *ptr, $addr, optional :fmt "
                                "(u8 s8 u16 s16 u32 hex str chr bytes*N)")
        deref, name, idx, fmt, mult = m.groups()
        a, size, kind = None, None, "global"
        regs = self.emu.regs()
        locs = self.info.locals_at(regs["PC"])
        # .dbg offsets are from the stack pointer at function entry (parameters pushed);
        # the body runs with it moved down over the autos, by the lowest offset
        frame = -min([0] + [v["offs"] for v in locs if v["sc"] == "auto"])
        for loc in locs:
            if loc["name"] != name:
                continue
            if loc["sc"] != "auto":
                raise DebuggerError(f"{name} lives in a register ({loc['sc']}); not supported")
            spaddr = self.emu.symbols.lookup("c_sp")
            if spaddr is None:                     # older cc65 calls it sp
                spaddr = self.emu.symbols.lookup("sp")
            if spaddr is None:
                raise DebuggerError("the software stack pointer `c_sp` is not in the symbols; can't locate locals")
            a = (self.emu.peek16(spaddr) + loc["offs"] + frame) & 0xFFFF
            size, kind = loc["size"], "local"
        if a is None:
            for g in self.info.globals():
                if g["name"] == name:
                    a, size = g["addr"], g["size"]
        if a is None:
            try:
                a = self.emu.addr(name)
            except Exception as ex:
                raise DebuggerError(f"unknown name or address {name!r}") from ex
            kind = "address"
        if deref:
            a, size, kind = self.emu.peek16(a), None, "pointer"
        size = size or 1
        fmt = fmt or ("u8" if size == 1 else f"u{size * 8}" if size in (2, 4) else "bytes")
        if fmt not in _FMT_SIZE:
            raise DebuggerError(f"format {fmt!r}: {', '.join(_FMT_SIZE)}")
        if idx is not None:
            esz = _FMT_SIZE[fmt] or 1
            a = (a + int(idx, 0) * esz) & 0xFFFF
            size = esz
        elif _FMT_SIZE[fmt]:
            size = _FMT_SIZE[fmt]
        elif fmt == "bytes" and mult:
            size = int(mult)
        elif fmt == "str":
            size = 32
        return {"addr": a, "size": size, "fmt": fmt, "kind": kind}

    def eval(self, expr: str) -> dict:
        r = self.resolve_expr(expr)
        raw = self.emu.read_mem(r["addr"], r["size"])
        return {"expr": expr, **r, "symbol": self.emu.symbols.name_of(r["addr"]),
                "value": _fmt_value(raw, r["fmt"]), "hex": raw.hex()}

    def add_watch_expr(self, expr: str) -> dict:
        self.eval(expr)          # validate now
        i = self._next
        self._next += 1
        self.watches[i] = {"id": i, "expr": expr}
        return self.evaluate_watches()

    def remove_watch_expr(self, id: int | None = None) -> dict:
        if id is None:
            self.watches.clear()
        elif self.watches.pop(int(id), None) is None:
            raise DebuggerError(f"no watch expression {id}")
        return self.evaluate_watches()

    def evaluate_watches(self) -> dict:
        out = []
        for w in self.watches.values():
            try:
                out.append({"id": w["id"], **self.eval(w["expr"])})
            except Exception as ex:
                out.append({"id": w["id"], "expr": w["expr"], "error": str(ex)})
        return {"watches": out}

    def watchpoint(self, expr: str, kind: str = "w") -> dict:
        """Stop after an access to the memory behind expr: arms an emulator watchpoint."""
        r = self.resolve_expr(expr)
        w = self.emu.watch(r["addr"], r["size"], kind)
        return {**w, **r, "expr": expr}

    # ------------------------------------------------------------ memory

    def mem(self, addr="pc", length: int = 128, space: str = "cpu", width: int = 16) -> dict:
        a = self.emu.addr(addr)
        length = max(1, min(int(length), 4096, 0x10000 - a))
        data = self.emu.read_mem(a, length, space=space)
        by_addr: dict[int, list[str]] = {}
        for n, v in self.emu.symbols.addr.items():
            if not n.startswith("__"):
                by_addr.setdefault(v, []).append(n)
        rows = []
        for off in range(0, len(data), width):
            chunk = data[off:off + width]
            syms = [{"name": n, "addr": a + off + k} for k in range(len(chunk))
                    for n in by_addr.get(a + off + k, [])]
            rows.append({"addr": a + off, "hex": chunk.hex(" "), "bytes": list(chunk),
                         "ascii": "".join(chr(b) if 32 <= b < 127 else "." for b in chunk),
                         "symbols": syms})
        return {"addr": a, "space": space, "length": len(data), "rows": rows}

    def registers(self) -> dict:
        r = self.emu.regs()
        flags = {n: bool(r["P"] & m) for n, m in
                 (("N", 0x80), ("V", 0x40), ("B", 0x10), ("D", 0x08), ("I", 0x04), ("Z", 0x02), ("C", 0x01))}
        return {**r, "flag_bits": flags, **self.where(r["PC"])}

    def stack(self, words: int = 16) -> dict:
        s = self.emu.regs()["S"]
        data = self.emu.read_mem(0x100 + s + 1, min(int(words) * 2, 0xFF - s)) if s < 0xFF else b""
        return {"s": s, "bytes": [{"addr": 0x100 + s + 1 + i, "byte": b} for i, b in enumerate(data)],
                "callstack": self.callstack()}

    # ------------------------------------------------------------ hardware

    def hardware(self, chip: str = "all") -> dict:
        if chip not in ("all", "suzy", "mikey", "mem"):
            raise DebuggerError("chip: all, suzy, mikey or mem")
        hw = self.emu.hw()
        out: dict = {}
        if chip in ("all", "suzy"):
            sz = dict(hw.get("suzy", {}))
            ctl0 = sz.get("sprctl0", 0)
            sz["decoded"] = {"bpp": (ctl0 >> 6) + 1, "hflip": bool(ctl0 & 0x20), "vflip": bool(ctl0 & 0x10),
                             "type": ctl0 & 7, "busy": bool(sz.get("sprsys", 0) & 1)}
            try:
                sz["sprite_chain"] = self.emu.scb_chain(limit=16)
            except Exception as ex:
                sz["sprite_chain"], sz["sprite_chain_error"] = [], str(ex)
            out["suzy"] = sz
        if chip in ("all", "mikey"):
            mk = dict(hw.get("mikey", {}))
            mk["timers"] = [{"timer": t, "backup": mk.get(f"tim{t}bkup"), "ctla": mk.get(f"tim{t}ctla"),
                             "count": mk.get(f"tim{t}cnt"), "ctlb": mk.get(f"tim{t}ctlb")} for t in range(8)]
            mk["audio"] = [{"channel": c, **{k: mk.get(f"aud{c}{k}") for k in
                                             ("vol", "shftfb", "outval", "l8shft", "tback", "ctl", "count", "misc")}}
                           for c in range(4)]
            out["mikey"] = mk
        if chip in ("all", "mem"):
            out["mem"] = hw.get("mem", {})
        return out

    # ------------------------------------------------------------ reverse

    def reverse_step(self) -> dict:
        """Undo the last resume (step/continue/run-to): restore the snapshot taken before it.
        Registers, memory and screen are the same as then (deterministic)."""
        if not self.history:
            raise DebuggerError("no history: step or continue first (a snapshot is taken at every resume)")
        rec = self.history.pop()
        self.emu.load_state(rec["path"])
        self._drop(rec)
        return {"reason": "reverse", "midframe": rec["midframe"], **self.state()}

    def reverse_continue(self) -> dict:
        """Go back to the latest snapshot taken at a breakpoint, else the oldest one."""
        if not self.history:
            raise DebuggerError("no history")
        bp_addrs = {a for b in self.sbreaks.values() for a in b["addrs"]}
        target = next((i for i in range(len(self.history) - 1, -1, -1)
                       if self.history[i]["pc"] in bp_addrs), 0)
        rec = self.history[target]
        for old in self.history[target + 1:]:
            self._drop(old)
        del self.history[target:]
        self.emu.load_state(rec["path"])
        self._drop(rec)
        return {"reason": "reverse", "midframe": rec["midframe"], **self.state()}

    def close(self):
        if self._snapdir and self._snapdir.exists():
            shutil.rmtree(self._snapdir, ignore_errors=True)
