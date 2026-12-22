"""ld65 debug-info (.dbg, from `ld65 --dbgfile`; the SDK builds always write it).

Maps CPU addresses to source lines (C and asm), source lines to addresses,
function scopes, and C symbols (globals and locals with stack offsets).

    d = DebugInfo.load("projects/hello/build/hello.lnx")   # reads hello.dbg beside it
    d.line_at(0x400)          -> ("src/main.c", 10)
    d.addrs("main.c", 12)     -> [0x40a, 0x410]
    d.function_at(0x405)      -> {"name": "main", "start": 0x400, "size": 24}

A missing or unreadable file gives an empty object (every lookup returns None/[]).
"""
from __future__ import annotations

import bisect
import re
from pathlib import Path

_FIELD = re.compile(r'(\w+)=("(?:[^"\\]|\\.)*"|[^,]*)')


def _fields(rest: str) -> dict:
    out = {}
    for k, v in _FIELD.findall(rest):
        out[k] = v[1:-1] if v.startswith('"') else v
    return out


def _int(v, default=0) -> int:
    try:
        return int(str(v), 0)
    except (TypeError, ValueError):
        return default


class DebugInfo:
    def __init__(self):
        self.files: dict[int, str] = {}
        self.segs: dict[int, dict] = {}
        self.spans: dict[int, tuple[int, int]] = {}     # id -> (addr, size)
        self.scopes: dict[int, dict] = {}
        self.syms: dict[int, dict] = {}
        self.csyms: list[dict] = []
        self._addr_lines: list[tuple[int, int, str, int, int]] = []   # (start, size, file, line, type)
        self._starts: list[int] = []
        self._max_span = 0                # longest line span: how far line_at looks back
        self._line_addrs: dict[tuple[str, int], list[int]] = {}
        self._funcs: list[dict] = []
        self._fstarts: list[int] = []
        self.path: Path | None = None

    # ------------------------------------------------------------ loading

    @classmethod
    def load(cls, path) -> "DebugInfo":
        """path: the .dbg, or the program next to it (.lnx/.lyx/.map...)."""
        d = cls()
        if not path:
            return d
        p = Path(path)
        if p.suffix != ".dbg":
            p = p.with_suffix(".dbg")
        try:
            d.parse(p.read_text(errors="replace"))
            d.path = p
        except OSError:
            pass
        return d

    def __bool__(self):
        return bool(self._addr_lines)

    def parse(self, text: str):
        lines = []
        for raw in text.splitlines():
            kind, _, rest = raw.partition("\t")
            if kind not in ("file", "seg", "span", "line", "scope", "sym", "csym"):
                continue
            f = _fields(rest)
            i = _int(f.get("id"), -1)
            if kind == "file":
                self.files[i] = f.get("name", "")
            elif kind == "seg":
                self.segs[i] = {"name": f.get("name", ""), "start": _int(f.get("start")),
                                "size": _int(f.get("size")), "type": f.get("type", ""),
                                "oname": f.get("oname"), "ooffs": _int(f.get("ooffs"), -1)}
            elif kind == "span":
                self.spans[i] = (_int(f.get("seg"), -1), _int(f.get("start")), _int(f.get("size")))
            elif kind == "line":
                lines.append(f)
            elif kind == "scope":
                self.scopes[i] = f
            elif kind == "sym":
                self.syms[i] = f
            elif kind == "csym":
                self.csyms.append(f)
        # resolve spans to absolute addresses
        for sid, (seg, start, size) in list(self.spans.items()):
            base = self.segs.get(seg, {}).get("start", 0)
            self.spans[sid] = (base + start, size)
        rows = []
        for f in lines:
            file = self.files.get(_int(f.get("file"), -1), "?")
            ln = _int(f.get("line"))
            for s in filter(None, f.get("span", "").split("+")):
                a, size = self.spans.get(_int(s, -1), (None, 0))
                if a is None or size <= 0:
                    continue
                rows.append((a, size, file, ln, _int(f.get("type"))))
                self._line_addrs.setdefault((file, ln), []).append(a)
        rows.sort(key=lambda r: (r[0], r[4]))
        self._addr_lines = rows
        self._starts = [r[0] for r in rows]
        self._max_span = max((r[1] for r in rows), default=0)
        for k in self._line_addrs:
            self._line_addrs[k] = sorted(set(self._line_addrs[k]))
        for sc in self.scopes.values():
            if sc.get("sym") is None or not sc.get("name"):
                continue
            rng = self._scope_range(sc)
            if not rng:
                continue
            name = sc["name"]
            self._funcs.append({"name": name[1:] if name.startswith("_") else name, "asm_name": name,
                                "start": rng[0], "size": rng[1], "scope": _int(sc.get("id"))})
        self._funcs.sort(key=lambda f: f["start"])
        self._fstarts = [f["start"] for f in self._funcs]

    def _scope_range(self, sc: dict) -> tuple[int, int] | None:
        """(start, size) of a function scope: its symbol's address and the scope's size=.
        A scope also lists spans in other segments (BSS), so without either of those only
        the spans in the symbol's segment count."""
        sym = self._definition(self.syms.get(_int(sc.get("sym"), -1))) or {}
        if "val" in sym and "size" in sc:
            return _int(sym["val"]), _int(sc["size"])
        ids = [_int(s, -1) for s in filter(None, sc.get("span", "").split("+"))]
        spans = [self.spans[i] for i in ids if i in self.spans]
        base = self.segs.get(_int(sym.get("seg"), -1))
        if base:
            spans = [s for s in spans if base["start"] <= s[0] < base["start"] + base["size"]]
        if not spans:
            return None
        start = min(s[0] for s in spans)
        return start, max(s[0] + s[1] for s in spans) - start

    def _definition(self, sym: dict | None) -> dict | None:
        """An imported symbol (type=imp, no val) -> the symbol that exports it."""
        if sym and "val" not in sym and "exp" in sym:
            return self.syms.get(_int(sym["exp"], -1))
        return sym

    # ------------------------------------------------------------ queries

    def line_at(self, addr: int):
        """(file, line) of the code covering addr, preferring C lines (type 1) over asm."""
        i = bisect.bisect_right(self._starts, addr) - 1
        best = None
        while i >= 0 and self._addr_lines[i][0] + self._max_span > addr:
            a, size, file, ln, typ = self._addr_lines[i]
            if a <= addr < a + size:
                if best is None or (typ == 1 and best[2] != 1):
                    best = (file, ln, typ)
            i -= 1
        return (best[0], best[1]) if best else None

    def addrs(self, file: str, line: int) -> list[int]:
        """Addresses of a source line. `file` may be a suffix ('main.c', 'src/main.c')."""
        out: list[int] = []
        for (f, ln), a in self._line_addrs.items():
            if ln == line and (f == file or f.endswith("/" + file) or f.endswith("\\" + file)):
                out += a
        return sorted(set(out))

    def nearest_line(self, file: str, line: int, window: int = 20):
        """First line >= line (within window) that has code: (line, addrs) or None."""
        for ln in range(line, line + window + 1):
            a = self.addrs(file, ln)
            if a:
                return ln, a
        return None

    def segments(self) -> list[dict]:
        """Linker segments: name, start, size, type (ro/rw/bss/zp), and where they sit in the output file."""
        return [dict(v) for _, v in sorted(self.segs.items())]

    def files_list(self) -> list[str]:
        return sorted({f for f, _ in self._line_addrs})

    def function_at(self, addr: int):
        i = bisect.bisect_right(self._fstarts, addr) - 1
        if i >= 0:
            f = self._funcs[i]
            if f["start"] <= addr < f["start"] + max(f["size"], 1):
                return dict(f)
        return None

    def function(self, name: str):
        for f in self._funcs:
            if f["name"] == name or f["asm_name"] == name:
                return dict(f)
        return None

    def functions(self) -> list[dict]:
        return [dict(f) for f in self._funcs]

    def _size_of(self, c: dict) -> int:
        s = self._definition(self.syms.get(_int(c.get("sym"), -1)))
        return _int(s.get("size"), 1) if s else 1

    def globals(self) -> list[dict]:
        """C globals/statics: name, address, size."""
        out = []
        for c in self.csyms:
            if c.get("sc") in ("ext", "stat") and c.get("sym") is not None:
                s = self._definition(self.syms.get(_int(c["sym"], -1)))
                if s and "val" in s:
                    out.append({"name": c["name"], "addr": _int(s["val"]) & 0xFFFF, "size": self._size_of(c),
                                "sc": c["sc"]})
        return out

    def locals_at(self, addr: int) -> list[dict]:
        """C locals/params of the function at addr: name, stack offset (from cc65's
        software stack pointer), size, storage class (auto = stack, reg = zero page)."""
        f = self.function_at(addr)
        if not f:
            return []
        out = []
        for c in self.csyms:
            if _int(c.get("scope"), -1) == f["scope"] and c.get("sc") in ("auto", "reg"):
                out.append({"name": c["name"], "sc": c["sc"], "offs": _int(c.get("offs")),
                            "size": self._size_of(c), "sym": c.get("sym")})
        return out
