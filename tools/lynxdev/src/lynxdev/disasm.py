"""65SC02 disassembler for Lynx programs: whole-image listing with labels, a
code/data split, cross-references, saved annotations and ca65 export whose
output assembles back to the same bytes (docs/DISASSEMBLER.md).

    d = Disassembly.from_program("projects/hello/build/hello.lnx")   # static: from the .lnx + .dbg/.map/.lbl
    d = Disassembly.from_memory(emu)                                 # live RAM of a session
    d.listing()           -> [{"addr", "bytes", "text", "kind", "comment"}...]
    d.xrefs_to(0x400)     -> [{"from": 0x2f0, "kind": "call"}...]
    d.export_ca65("out/hello")   # out/hello.s + out/hello.cfg (+ region bin names)

Code/data split, in order of trust: addresses that were executed (a trace), annotation
overrides, then recursive descent from entry points (symbols in code segments, function
scopes from the .dbg), then a linear sweep of the code segments' unreached bytes. Everything
else is data: ASCII strings, word tables whose entries point into the image, bytes.
Undefined opcodes are never code (they are emitted as .byte).
"""
from __future__ import annotations

import json
import re
from pathlib import Path

from . import cpu6502, hwnames

ANNOTATION_VERSION = 1
CODE_SEGS = {"CODE", "STARTUP", "LOWCODE", "ONCE", "INIT"}
_MNEMONICS = {m.lower() for m, _ in cpu6502.OPCODES} | {"a", "x", "y", "s"}
_BRANCH = {"BPL", "BMI", "BVC", "BVS", "BCC", "BCS", "BNE", "BEQ", "BRA"}
_STOP = {"RTS", "RTI", "BRK"}
_IDENT = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")


def defined(op: int) -> bool:
    m = cpu6502.OPCODES[op][0]
    return m in cpu6502.DOCUMENTED and not (m == "NOP" and op != 0xEA)


class Annotations:
    """<project>/disasm.json: {"version": 1, "labels": {"0400": "name"}, "comments": {"0400": "text"},
    "regions": [{"start": "0800", "length": 16, "kind": "code|bytes|string|words"}]}. Sorted keys,
    meant to be committed."""

    def __init__(self, path=None):
        self.path = Path(path) if path else None
        self.labels: dict[int, str] = {}
        self.comments: dict[int, str] = {}
        self.regions: list[dict] = []
        if self.path and self.path.exists():
            self.load()

    def load(self):
        data = json.loads(self.path.read_text())
        v = data.get("version", 1)
        if v > ANNOTATION_VERSION:
            raise ValueError(f"{self.path}: annotation version {v} is newer than this tool ({ANNOTATION_VERSION})")
        self.labels = {int(k, 16): str(x) for k, x in data.get("labels", {}).items()}
        self.comments = {int(k, 16): str(x) for k, x in data.get("comments", {}).items()}
        self.regions = [{"start": int(r["start"], 16), "length": int(r["length"]), "kind": r["kind"]}
                        for r in data.get("regions", [])]

    def to_json(self) -> dict:
        return {"version": ANNOTATION_VERSION,
                "labels": {f"{k:04X}": v for k, v in sorted(self.labels.items())},
                "comments": {f"{k:04X}": v for k, v in sorted(self.comments.items())},
                "regions": [{"start": f"{r['start']:04X}", "length": r["length"], "kind": r["kind"]}
                            for r in sorted(self.regions, key=lambda r: r["start"])]}

    def save(self, path=None):
        p = Path(path) if path else self.path
        if p is None:
            raise ValueError("no annotation file path")
        p.write_text(json.dumps(self.to_json(), indent=1, sort_keys=True) + "\n")

    def set(self, addr: int, label: str | None = None, comment: str | None = None):
        """label/comment '' removes it."""
        for table, val in ((self.labels, label), (self.comments, comment)):
            if val is None:
                continue
            if val == "":
                table.pop(addr, None)
            else:
                table[addr] = val
        if label and not _IDENT.match(label):
            raise ValueError(f"label {label!r}: letters, digits and _ only (an assembler identifier)")

    def set_region(self, start: int, length: int, kind: str):
        if kind not in ("code", "bytes", "string", "words", "auto"):
            raise ValueError("kind: code, bytes, string, words or auto")
        self.regions = [r for r in self.regions if not (start <= r["start"] < start + length)]
        if kind != "auto":
            self.regions.append({"start": start, "length": length, "kind": kind})


class Disassembly:
    def __init__(self, mem: bytes, regions: list[tuple[int, int]], symbols: dict[str, int] | None = None,
                 segments: list[dict] | None = None, seeds=(), executed=(), annotations: Annotations | None = None):
        self.mem = bytes(mem)
        self.regions = sorted(regions)
        self.symbols = dict(symbols or {})
        self.segments = segments or []
        self.seeds = list(seeds)
        self.executed = set(executed)
        self.ann = annotations or Annotations()
        self._in = bytearray(0x10000)
        for a, b in self.regions:
            for i in range(a, min(b, 0x10000)):
                self._in[i] = 1
        self.code: dict[int, int] = {}          # instruction start -> size
        self.labels: dict[int, str] = {}
        self.xrefs: dict[int, list[dict]] = {}
        self._eq: dict[int, str] = {}
        self.items: list[dict] = []             # in address order: kind code|bytes|string|words
        self.build()

    # ------------------------------------------------------------ constructors

    @classmethod
    def from_program(cls, path, annotations=None) -> "Disassembly":
        from .dbginfo import DebugInfo
        from .symbols import Symbols
        p = Path(path)
        dbg = DebugInfo.load(p)
        if not dbg.segs:
            raise ValueError(f"{p.with_suffix('.dbg')} missing or empty: build the project first")
        data = p.read_bytes()
        mem = bytearray(0x10000)
        regions, segs = [], []
        for s in dbg.segments():
            if s["name"] in ("EXEHDR", "BOOTLDR", "DIRECTORY") or s["ooffs"] < 0 or s["type"] in ("bss", "zp") \
                    or not s["size"] or not s["oname"]:
                continue
            chunk = data[s["ooffs"]:s["ooffs"] + s["size"]]
            if len(chunk) != s["size"]:
                continue
            mem[s["start"]:s["start"] + s["size"]] = chunk
            regions.append((s["start"], s["start"] + s["size"]))
            segs.append(s)
        syms = Symbols.load(p)
        seeds = [f["start"] for f in dbg.functions()]
        return cls(mem, _merge(regions), syms.addr, segs, seeds, (), annotations)

    @classmethod
    def from_memory(cls, emu, annotations=None, executed=()) -> "Disassembly":
        dbg = None
        try:
            from .dbginfo import DebugInfo
            dbg = DebugInfo.load(emu.program) if emu.program else None
        except Exception:
            pass
        segs = [s for s in (dbg.segments() if dbg else [])
                if s["type"] not in ("bss", "zp") and s["size"] and s["name"] not in ("EXEHDR", "BOOTLDR", "DIRECTORY")]
        regions = _merge([(s["start"], s["start"] + s["size"]) for s in segs]) or [(0x0200, 0xB838)]
        mem = bytearray(0x10000)
        for a, b in regions:
            for off in range(a, b, 4096):
                n = min(4096, b - off)
                mem[off:off + n] = emu.read_mem(off, n, space="ram")
        seeds = [f["start"] for f in dbg.functions()] if dbg else []
        return cls(mem, regions, emu.symbols.addr, segs, seeds, executed, annotations)

    # ------------------------------------------------------------ helpers

    def _seg_kind(self, addr: int) -> str | None:
        for s in self.segments:
            if s["start"] <= addr < s["start"] + s["size"]:
                return "code" if s["name"] in CODE_SEGS else "data"
        return None

    def decode(self, a: int):
        """(size, mnemonic, mode, operand_value, target) for the instruction at a, or None if it isn't
        a defined instruction that fits in the image."""
        if not self._in[a]:
            return None
        op = self.mem[a]
        if not defined(op):
            return None
        m, mode = cpu6502.OPCODES[op]
        n = cpu6502.SIZE[mode]
        if a + n > 0x10000 or not all(self._in[a + i] for i in range(n)):
            return None
        lo = self.mem[a + 1] if n > 1 else 0
        word = lo | (self.mem[a + 2] << 8) if n > 2 else lo
        if mode == "rel":
            tgt = (a + 2 + (lo - 256 if lo >= 128 else lo)) & 0xFFFF
            return n, m, mode, lo, tgt
        if mode in ("imp", "acc", "imm"):
            return n, m, mode, lo, None
        return n, m, mode, word, word

    # ------------------------------------------------------------ classification

    def _mark(self, a: int, n: int) -> bool:
        if any((a + i) in self.code and i for i in range(n)):
            return False
        for i in range(1, n):
            if (a + i) in self.code:
                return False
        # must not start inside an earlier instruction
        for back in (1, 2):
            s = self.code.get(a - back)
            if s and s > back:
                return False
        self.code[a] = n
        return True

    def _descend(self, seeds):
        todo = list(seeds)
        while todo:
            a = todo.pop()
            while True:
                if a in self.code:
                    break
                d = self.decode(a)
                if d is None or not self._mark(a, d[0]):
                    break
                n, m, mode, val, tgt = d
                if m in _BRANCH:
                    todo.append(tgt)
                    if m == "BRA":
                        break
                elif m == "JSR":
                    if tgt is not None and self._in[tgt]:
                        todo.append(tgt)
                elif m == "JMP":
                    if mode == "abs" and self._in[tgt]:
                        todo.append(tgt)
                    break
                elif m in _STOP:
                    break
                a += n

    def _sweep(self):
        """Linear sweep of code segments' bytes that recursive descent did not reach."""
        covered = bytearray(0x10000)
        for a, n in self.code.items():
            for i in range(n):
                covered[a + i] = 1
        for a, b in self.regions:
            p = a
            while p < b:
                if covered[p] or self._seg_kind(p) != "code":
                    p += 1
                    continue
                d = self.decode(p)
                if d is None or any(covered[p + i] for i in range(d[0])) or p + d[0] > b:
                    p += 1
                    continue
                if self._mark(p, d[0]):
                    for i in range(d[0]):
                        covered[p + i] = 1
                    p += d[0]
                else:
                    p += 1

    def build(self):
        ann_code = [r for r in self.ann.regions if r["kind"] == "code"]
        forced_data = bytearray(0x10000)
        for r in self.ann.regions:
            if r["kind"] != "code":
                for i in range(r["start"], min(r["start"] + r["length"], 0x10000)):
                    forced_data[i] = 1
        self.forced = {r["start"]: r for r in self.ann.regions if r["kind"] != "code"}
        # forced data bytes are never code
        saved_in = self._in
        self._in = bytearray(x and not f for x, f in zip(saved_in, forced_data))
        seeds = [a for a in sorted(self.executed) if self._in[a]]
        self._descend(seeds)
        extra = list(self.seeds) + [a for r in ann_code for a in (r["start"],)]
        for name, addr in self.symbols.items():
            if self._seg_kind(addr) == "code" and not name.startswith("__") and self._in[addr]:
                extra.append(addr)
        extra += [a for a, _ in self.regions[:1]] if not extra else []
        self._descend([a for a in extra if self._in[a]])
        self._sweep()
        self._in = saved_in
        self._collect_xrefs_and_labels()
        self._layout()

    def _add_xref(self, target: int, frm: int, kind: str):
        self.xrefs.setdefault(target, []).append({"from": frm, "kind": kind})

    def _collect_xrefs_and_labels(self):
        self.xrefs = {}
        for a, n in sorted(self.code.items()):
            d = self.decode(a)
            if d is None:
                continue
            _, m, mode, val, tgt = d
            if tgt is None:
                continue
            if m in _BRANCH:
                kind = "branch"
            elif m == "JSR":
                kind = "call"
            elif m == "JMP":
                kind = "jump"
            else:
                kind = {"R": "read", "W": "write", "M": "write"}.get(cpu6502.access(self.mem[a]), "read")
                if mode == "imm":
                    continue
            self._add_xref(tgt, a, kind)
            if mode in ("izx", "izy", "izp"):
                pass
        # labels: symbols (best name per address), annotations, then generated for targets
        names: dict[int, str] = {}
        for name, addr in sorted(self.symbols.items(), key=lambda kv: (kv[0].startswith("__"), kv[0].startswith("L") and any(c.isdigit() for c in kv[0]), kv[0])):
            if not _IDENT.match(name) or name.lower() in _MNEMONICS or name.startswith("__"):
                continue
            if self._in[addr] or addr < 0x100:
                names.setdefault(addr, name)
        names.update(self.ann.labels)
        self._symnames = dict(names)
        self.labels = {a: n for a, n in names.items() if self._in[a]}
        used = set(names.values())
        self.zp_names = {a: n for a, n in names.items() if a < 0x100}
        # words tables are detected in _layout; generated names come after, in _finish_labels

    def _is_code_start(self, a: int) -> bool:
        return a in self.code

    def _layout(self):
        """Walk the image in order: code items, then data items (strings, word tables, bytes)."""
        starts = sorted(set(self.labels) | {t for t in self.xrefs if self._in[t]})
        items: list[dict] = []
        word_targets: dict[int, int] = {}
        for a, b in self.regions:
            p = a
            while p < b:
                if p in self.code:
                    n = self.code[p]
                    items.append({"kind": "code", "addr": p, "size": n})
                    p += n
                    continue
                # data run until the next code start / label / region forcing boundary
                q = p
                while q < b and q not in self.code and (q == p or q not in self.labels and not self._target_here(q)):
                    q += 1
                    if q in self.forced and q != p:
                        break
                items.extend(self._classify_data(p, q))
                p = q
        self.items = items
        for it in items:
            if it["kind"] == "words":
                for i in range(it["size"] // 2):
                    t = self.mem[it["addr"] + 2 * i] | self.mem[it["addr"] + 2 * i + 1] << 8
                    self._add_xref(t, it["addr"] + 2 * i, "data")
                    word_targets[t] = 1
        # generated labels for every in-image target at an item start
        starts_set = {it["addr"] for it in items}
        used = set(self._symnames.values())
        entries = {a for a in self.seeds if a in self.code}
        for t, refs in sorted({**{e: [] for e in entries}, **self.xrefs}.items()):
            if t in self.labels or not self._in[t] or t not in starts_set:
                continue
            kinds = {r["kind"] for r in refs} | ({"call"} if t in entries else set())
            pre = "sub" if "call" in kinds else "loc" if (kinds & {"jump", "branch"} or t in self.code) else \
                "tab" if "data" in kinds else "data"
            name = f"{pre}_{t:04X}"
            while name in used:
                name += "_"
            self.labels[t] = name
            used.add(name)
        # a target in the middle of an item (not label-able) gets no label: numeric operand
        for t in list(self.xrefs):
            if self._in[t] and t not in starts_set:
                pass

    def _target_here(self, a: int) -> bool:
        return a in self.xrefs and self._in[a] and a in self._split_targets()

    def _split_targets(self):
        if not hasattr(self, "_splits"):
            self._splits = {t for t in self.xrefs if self._in[t]}
        return self._splits

    def _classify_data(self, a: int, b: int) -> list[dict]:
        forced = self.forced.get(a)
        out: list[dict] = []
        p = a
        mem = self.mem
        while p < b:
            end = b
            f = self.forced.get(p)
            if f:
                end = min(b, p + f["length"])
                kind = f["kind"]
            else:
                kind = None
            if kind in (None, "string"):
                q = p
                while q < end and 0x20 <= mem[q] < 0x7F and mem[q] != 0x22:
                    q += 1
                n = q - p
                if n >= 4 or (kind == "string" and n):
                    if q < end and mem[q] == 0:
                        q += 1
                    out.append({"kind": "string", "addr": p, "size": q - p})
                    p = q
                    continue
            if kind in (None, "words"):
                q = p
                while q + 1 < end and self._plausible_ptr(mem[q] | mem[q + 1] << 8):
                    q += 2
                if (q - p) >= 6 or (kind == "words" and q > p):
                    out.append({"kind": "words", "addr": p, "size": q - p})
                    p = q
                    continue
            q = min(end, p + 8)
            if kind is None:
                # stop a bytes run before a string/words start
                for r in range(p + 1, q):
                    if 0x20 <= mem[r] < 0x7F and r + 4 <= end and all(0x20 <= mem[r + k] < 0x7F and mem[r + k] != 0x22 for k in range(4)):
                        q = r
                        break
            out.append({"kind": "bytes", "addr": p, "size": q - p})
            p = q
        return out

    def _plausible_ptr(self, w: int) -> bool:
        return w in self.code or (w in self.labels and self._in[w]) or (w in self._symnames and self._in[w])

    # ------------------------------------------------------------ queries

    def item_at(self, addr: int) -> int:
        """Start of the listing item containing addr (addr itself outside the image)."""
        best = addr
        for it in self.items:
            if it["addr"] <= addr < it["addr"] + it["size"]:
                return it["addr"]
            if it["addr"] > addr:
                break
        return best

    def xrefs_to(self, addr: int) -> list[dict]:
        return sorted(self.xrefs.get(addr, []), key=lambda r: r["from"])

    def name_of(self, addr: int) -> str | None:
        return self.labels.get(addr) or self._symnames.get(addr) or hwnames.name(addr)

    def _operand(self, a: int, export: bool = False) -> tuple[str, str]:
        """(instruction text, comment) for the code at a."""
        n, m, mode, val, tgt = self.decode(a)
        mn = m.lower()
        comment = ""

        def sym(v: int, digits: int, force: str = "") -> str:
            nonlocal comment
            nm = self.labels.get(v) if self._in[v] else None
            if nm is None:
                nm = self._symnames.get(v) if v < 0x100 else None
            if nm is None:
                hw = hwnames.name(v)
                if hw:
                    comment = hw
                    nm = hw if export and v in self._eq else None
            body = nm if nm else "$%0*X" % (digits, v)
            return force + body

        if mode == "imp":
            return mn, ""
        if mode == "acc":
            return mn + " a", ""
        if mode == "imm":
            return f"{mn} #${val:02X}", ""
        if mode == "rel":
            return f"{mn} {sym(tgt, 4)}", comment
        zp = {"zp": "", "zpx": ",x", "zpy": ",y"}
        if mode in zp:
            return f"{mn} z:{sym(val, 2)}{zp[mode]}", comment
        if mode == "izx":
            return f"{mn} ({sym(val, 2)},x)", comment
        if mode == "izy":
            return f"{mn} ({sym(val, 2)}),y", comment
        if mode == "izp":
            return f"{mn} ({sym(val, 2)})", comment
        force = "a:" if val < 0x100 else ""
        if mode == "ind":
            return f"{mn} ({sym(val, 4)})", comment
        if mode == "iax":
            return f"{mn} ({sym(val, 4)},x)", comment
        suffix = {"abs": "", "abx": ",x", "aby": ",y"}[mode]
        return f"{mn} {sym(val, 4, force)}{suffix}", comment

    def _data_text(self, it: dict) -> str:
        a, n = it["addr"], it["size"]
        raw = self.mem[a:a + n]
        if it["kind"] == "string":
            body, term = (raw[:-1], True) if raw and raw[-1] == 0 else (raw, False)
            s = '.byte "' + body.decode("latin-1") + '"' + (", 0" if term else "")
            return s
        if it["kind"] == "words":
            ws = []
            for i in range(0, n, 2):
                w = raw[i] | raw[i + 1] << 8
                ws.append(self.labels.get(w) if self._in[w] and w in self.labels else "$%04X" % w)
            return ".word " + ", ".join(ws)
        return ".byte " + ", ".join(f"${b:02X}" for b in raw)

    def listing(self, start: int = 0, count: int | None = None, until: int | None = None) -> list[dict]:
        out: list[dict] = []
        for it in self.items:
            a = it["addr"]
            if a < start or (until is not None and a >= until):
                continue
            if count is not None and sum(1 for x in out if x["kind"] != "label") >= count:
                break
            if a in self.labels:
                out.append({"addr": a, "kind": "label", "text": self.labels[a] + ":", "bytes": "", "comment": ""})
            raw = self.mem[a:a + it["size"]]
            if it["kind"] == "code":
                text, cm = self._operand(a)
                if self.ann.comments.get(a):
                    cm = self.ann.comments[a]
            else:
                text, cm = self._data_text(it), self.ann.comments.get(a, "")
                if len(raw) > 8:
                    text = text
            out.append({"addr": a, "kind": it["kind"], "size": it["size"], "text": text,
                        "bytes": " ".join(f"{b:02X}" for b in raw[:8]) + (" .." if len(raw) > 8 else ""),
                        "comment": cm})
        return out

    def stats(self) -> dict:
        tot = sum(b - a for a, b in self.regions)
        code = sum(self.code.values())
        return {"regions": [{"start": a, "end": b} for a, b in self.regions], "bytes": tot, "code_bytes": code,
                "data_bytes": tot - code, "labels": len(self.labels), "instructions": len(self.code),
                "xref_targets": len(self.xrefs)}

    # ------------------------------------------------------------ ca65 export

    def export_ca65(self, base) -> dict:
        """Write <base>.s (ca65 source) and <base>.cfg (ld65 config placing each region at its address);
        assembling and linking gives <base>_r<N>.bin per region, byte-identical to the image."""
        base = Path(base)
        base.parent.mkdir(parents=True, exist_ok=True)
        lines = [f"; generated by lynxdev disasm: {self.stats()['bytes']} bytes in {len(self.regions)} region(s)",
                 '.setcpu "65SC02"', ""]
        # equates for the hardware / zero-page names that are used as operands
        eq: dict[int, str] = {}
        for a in sorted(self.code):
            d = self.decode(a)
            if d and d[4] is not None and not self._in[d[4]]:
                nm = self._symnames.get(d[4]) if d[4] < 0x100 else None
                nm = nm or hwnames.name(d[4])
                if nm:
                    eq[d[4]] = nm
        taken = set(self.labels.values())
        for addr, nm in sorted(eq.items()):
            if nm not in taken:
                lines.append(f"{nm} = ${addr:04X}")
                taken.add(nm)
        saved = dict(self._symnames)
        self._eq = {a: n for a, n in eq.items() if n not in self.labels.values()}
        self._symnames = {a: n for a, n in saved.items() if a >= 0x100 or a in self._eq}
        try:
            cfg_mem, cfg_seg, bins = [], [], []
            for r, (a, b) in enumerate(self.regions):
                lines += ["", f'.segment "R{r}"', ""]
                for it in self.items:
                    if not (a <= it["addr"] < b):
                        continue
                    if it["addr"] in self.labels:
                        lines.append(f"{self.labels[it['addr']]}:")
                    if it["kind"] == "code":
                        text, cm = self._operand(it["addr"], export=True)
                        cm = cm or ""
                        lines.append(f"        {text}" + (f"    ; {cm}" if cm else ""))
                    else:
                        lines.append(f"        {self._data_text(it)}")
                bins.append(f"{base.name}_r{r}.bin")
                cfg_mem.append(f'    M{r}: start = ${a:04X}, size = ${b - a:04X}, file = "{bins[-1]}";')
                cfg_seg.append(f"    R{r}: load = M{r}, type = ro;")
            (base.with_suffix(".s")).write_text("\n".join(lines) + "\n")
            (base.with_suffix(".cfg")).write_text("MEMORY {\n" + "\n".join(cfg_mem) + "\n}\nSEGMENTS {\n" +
                                                  "\n".join(cfg_seg) + "\n}\n")
        finally:
            self._symnames = saved
            self._eq = {}
        return {"source": str(base.with_suffix(".s")), "config": str(base.with_suffix(".cfg")), "bins": bins,
                "regions": [{"start": a, "end": b} for a, b in self.regions]}


def _merge(regs: list[tuple[int, int]]) -> list[tuple[int, int]]:
    out: list[tuple[int, int]] = []
    for a, b in sorted(regs):
        if out and a <= out[-1][1]:
            out[-1] = (out[-1][0], max(out[-1][1], b))
        else:
            out.append((a, b))
    return out


def trace(emu, steps: int = 5000) -> set[int]:
    """Sampled execution trace: single-step `steps` instructions and collect the PCs (code starts).
    Slow (one round trip per instruction): use it to seed the split from a run of interest."""
    seen: set[int] = {emu.regs()["PC"]}
    for _ in range(max(1, int(steps))):
        r = emu.stepi(1)
        seen.add(r["pc"])
        if r.get("why") in ("breakpoint", "watchpoint", "cpu_jam"):
            break
    return seen
