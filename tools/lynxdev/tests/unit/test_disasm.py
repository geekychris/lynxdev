"""Disassembler on a synthetic image (no toolchain, no emulator). The round trip
re-assembles the exported source with a tiny assembler for exactly the syntax
export_ca65 writes (the real ca65 round trip is tests/test_disasm_roundtrip.py)."""
import json
import re

import pytest

from lynxdev import cpu6502
from lynxdev.disasm import Annotations, Disassembly, defined

ORG = 0x0200


def build_image():
    img = bytearray()

    def emit(*b):
        img.extend(b)
    emit(0xA9, 0x00)                       # 0200 lda #0           start
    emit(0x8D, 0x90, 0xFC)                 # 0202 sta SUZYBUSEN
    emit(0x20, 0x20, 0x02)                 # 0205 jsr sub (0220)
    emit(0xA2, 0x03)                       # 0208 ldx #3
    emit(0xBD, 0x40, 0x02)                 # 020A lda tab,x        loop (020A)
    emit(0x8D, 0x00, 0x08)                 # 020D sta $0800 (outside the image: data write)
    emit(0xCA)                             # 0210 dex
    emit(0xD0, 0xF7)                       # 0211 bne loop (020A)
    emit(0x4C, 0x30, 0x02)                 # 0213 jmp done (0230)
    emit(*([0xEA] * 10))                   # 0216: unreached filler (data without segments)
    img.extend(b"\x00" * (0x20 - len(img)))
    emit(0x64, 0x12)                       # 0220 stz $12          sub
    emit(0xAD, 0x12, 0x00)                 # 0222 lda a:$0012
    emit(0x1A)                             # 0225 inc a
    emit(0x80, 0x00)                       # 0226 bra +0
    emit(0x60)                             # 0228 rts
    img.extend(b"\x00" * (0x30 - len(img)))
    emit(0x60)                             # 0230 done: rts
    emit(0x03)                             # 0231 undefined opcode
    img.extend(b"\x00" * (0x34 - len(img)))
    img.extend(b"HELLO LYNX\x00")          # 0234 string
    img.extend(b"\x00" * (0x40 - len(img)))
    for w in (0x0200, 0x0220, 0x020A):     # 0240 word table
        emit(w & 0xFF, w >> 8)
    emit(0x01, 0x02, 0x03)                 # 0246 bytes
    return bytes(img)


def make(**kw):
    img = build_image()
    mem = bytearray(0x10000)
    mem[ORG:ORG + len(img)] = img
    return Disassembly(mem, [(ORG, ORG + len(img))], seeds=kw.pop("seeds", [ORG]), **kw)


def test_defined_opcodes():
    assert defined(0xEA) and defined(0x64) and defined(0x80) and defined(0x1A)
    assert not defined(0x03) and not defined(0x02) and not defined(0xFF)


def test_code_data_split_and_labels():
    d = make()
    assert 0x0200 in d.code and 0x0220 in d.code and 0x0230 in d.code
    assert 0x0231 not in d.code                       # undefined opcode is data
    kinds = {it["addr"]: it["kind"] for it in d.items}
    assert kinds[0x0234] == "string" and kinds[0x0240] == "words" and kinds[0x0246] == "bytes"
    assert d.labels[0x0220].startswith("sub_") and d.labels[0x020A].startswith("loc_")
    names = d.labels
    assert names[0x0220] == "sub_0220" and names[0x0230] == "loc_0230"
    d2 = make()
    assert d2.labels == d.labels                      # stable


def test_hw_names_and_xrefs():
    d = make()
    line = next(l for l in d.listing() if l["addr"] == 0x0202)
    assert "SUZYBUSEN" in line["comment"]
    kinds = {(r["from"], r["kind"]) for r in d.xrefs_to(0x0220)}
    assert (0x0205, "call") in kinds and (0x0242, "data") in kinds
    assert (0x0211, "branch") in {(r["from"], r["kind"]) for r in d.xrefs_to(0x020A)}
    assert (0x0213, "jump") in {(r["from"], r["kind"]) for r in d.xrefs_to(0x0230)}
    assert (0x020D, "write") in {(r["from"], r["kind"]) for r in d.xrefs_to(0x0800)}
    assert (0x020A, "read") in {(r["from"], r["kind"]) for r in d.xrefs_to(0x0240)}
    assert (0x0222, "read") in {(r["from"], r["kind"]) for r in d.xrefs_to(0x0012)}


def test_65c02_opcodes_in_listing():
    d = make()
    text = {l["addr"]: l["text"] for l in d.listing() if l["kind"] != "label"}
    assert text[0x0220].startswith("stz") and text[0x0225] == "inc a" and text[0x0226].startswith("bra")
    assert text[0x0222] == "lda a:$0012" or text[0x0222].startswith("lda a:")


def test_works_without_seeds_or_coverage():
    d = make(seeds=[])
    assert d.items and d.stats()["bytes"] > 0       # falls back to the region start as an entry


def test_executed_trace_wins():
    mem = bytearray(0x10000)
    mem[0x300:0x303] = bytes([0xA9, 0x05, 0x60])
    d = Disassembly(mem, [(0x300, 0x303)], executed={0x300})
    assert d.code == {0x300: 2, 0x302: 1}


def test_symbols_are_used_and_filtered():
    d = make(symbols={"_main": 0x200, "__x__": 0x210, "@loc": 0x20A, "lda": 0x220, "L0012": 0x230})
    assert d.labels[0x200] == "_main" and 0x210 not in d.labels
    assert d.labels[0x220].startswith("sub_")       # 'lda' is a mnemonic: not usable as a label


def test_annotations_roundtrip(tmp_path):
    p = tmp_path / "disasm.json"
    a = Annotations(p)
    a.set(0x0220, label="clear_zp", comment="zeroes $12")
    a.set_region(0x0246, 3, "bytes")
    a.save()
    data = json.loads(p.read_text())
    assert data["version"] == 1 and data["labels"]["0220"] == "clear_zp"
    b = Annotations(p)
    assert b.labels == {0x0220: "clear_zp"} and b.comments[0x0220] == "zeroes $12"
    assert b.regions == [{"start": 0x0246, "length": 3, "kind": "bytes"}]
    d = make(annotations=b)
    assert d.labels[0x0220] == "clear_zp"
    assert next(l for l in d.listing() if l["addr"] == 0x0220 and l["kind"] == "code")["comment"] == "zeroes $12"
    with pytest.raises(ValueError):
        a.set(1, label="bad name")
    (tmp_path / "new.json").write_text(json.dumps({"version": 99}))
    with pytest.raises(ValueError):
        Annotations(tmp_path / "new.json")
    b.set(0x0220, label="")
    assert 0x0220 not in b.labels


def test_region_override_forces_data():
    a = Annotations()
    a.set_region(0x0220, 4, "bytes")
    d = make(annotations=a)
    assert 0x0220 not in d.code
    a.set_region(0x0220, 4, "auto")
    assert not a.regions


# ---------------------------------------------------------------- export round trip

def _assemble(source: str, regions):
    """Minimal assembler for what export_ca65 writes."""
    equ, labels = {}, {}
    lines = [re.sub(r";.*$", "", ln).rstrip() for ln in source.splitlines()]
    inv = {}
    for op, (m, mode) in enumerate(cpu6502.OPCODES):
        if defined(op):
            inv.setdefault((m.lower(), mode), op)

    def val(tok, lab):
        tok = tok.strip()
        if tok.startswith("$"):
            return int(tok[1:], 16)
        if tok.isdigit():
            return int(tok)
        if tok in equ:
            return equ[tok]
        return lab[tok]

    def parse(operand):
        o = operand.strip().lower() if operand else ""
        if not o:
            return "imp", None
        if o == "a":
            return "acc", None
        if o.startswith("#"):
            return "imm", operand.strip()[1:]
        m = re.fullmatch(r"\((.+),x\)", operand.strip(), re.I)
        if m:
            return "izx_or_iax", m.group(1)
        m = re.fullmatch(r"\((.+)\),y", operand.strip(), re.I)
        if m:
            return "izy", m.group(1)
        m = re.fullmatch(r"\((.+)\)", operand.strip())
        if m:
            return "ind_or_izp", m.group(1)
        suffix = ""
        t = operand.strip()
        mm = re.fullmatch(r"(.+),([xy])", t, re.I)
        if mm:
            t, suffix = mm.group(1), mm.group(2).lower()
        pre = ""
        if t.startswith(("z:", "a:")):
            pre, t = t[:2], t[2:]
        return ("z" if pre == "z:" else "a" if pre == "a:" else "?") + suffix, t

    def encode(mn, operand, pc, lab, final):
        kind, tok = parse(operand)
        if kind in ("imp", "acc"):
            op = inv[(mn, kind)]
            return bytes([op])
        if kind == "imm":
            return bytes([inv[(mn, "imm")], val(tok, lab) & 0xFF])
        if kind == "izx_or_iax":
            v = val(tok, lab) if final else 0
            if (mn, "izx") in inv and mn != "jmp":
                return bytes([inv[(mn, "izx")], v])
            return bytes([inv[(mn, "iax")], v & 0xFF, v >> 8])
        if kind == "izy":
            return bytes([inv[(mn, "izy")], val(tok, lab) if final else 0])
        if kind == "ind_or_izp":
            v = val(tok, lab) if final else 0
            if mn == "jmp":
                return bytes([inv[(mn, "ind")], v & 0xFF, v >> 8])
            return bytes([inv[(mn, "izp")], v])
        if (mn, "rel") in inv:
            v = val(tok, lab) if final else pc + 2
            d = v - (pc + 2)
            assert -128 <= d <= 127, (mn, operand, d)
            return bytes([inv[(mn, "rel")], d & 0xFF])
        v = val(tok, lab) if final else 0
        suf = kind[1:] if len(kind) > 1 else ""
        if kind[0] == "z":
            return bytes([inv[(mn, "zp" + suf)], v])
        return bytes([inv[(mn, "abs" if not suf else "ab" + suf)], v & 0xFF, v >> 8])

    def run(final):
        seg = None
        data = {}
        pc = 0
        for ln in lines:
            t = ln.strip()
            if not t or t.startswith(".setcpu"):
                continue
            m = re.fullmatch(r'\.segment "R(\d+)"', t)
            if m:
                seg = int(m.group(1))
                pc = regions[seg][0]
                data[seg] = bytearray()
                continue
            m = re.fullmatch(r"(\w+) = (\$[0-9A-Fa-f]+)", t)
            if m:
                equ[m.group(1)] = int(m.group(2)[1:], 16)
                continue
            m = re.fullmatch(r"(\w+):", t)
            if m:
                labels[m.group(1)] = pc
                continue
            if t.startswith(".byte"):
                b = bytearray()
                for part in re.findall(r'"[^"]*"|[^,]+', t[5:]):
                    part = part.strip()
                    if part.startswith('"'):
                        b += part[1:-1].encode("latin-1")
                    else:
                        b.append(val(part, labels) & 0xFF)
                enc = bytes(b)
            elif t.startswith(".word"):
                enc = b"".join((val(w, labels) if final or w.strip().startswith("$") else 0).to_bytes(2, "little")
                               for w in t[5:].split(","))
            else:
                mn, _, operand = t.partition(" ")
                enc = encode(mn, operand, pc, labels, final)
            data[seg] += enc
            pc += len(enc)
        return data

    run(False)
    return run(True)


def test_export_roundtrip_is_byte_identical(tmp_path):
    d = make()
    info = d.export_ca65(tmp_path / "t")
    src = (tmp_path / "t.s").read_text()
    assert ".setcpu" in src and "SUZYBUSEN = $FC90" in src
    assert "lda a:$0012" in src and "stz z:$12" in src
    assert ".byte $03" in src                         # the undefined opcode
    asm = _assemble(src, [(r["start"], r["end"]) for r in info["regions"]])
    a, b = d.regions[0]
    assert bytes(asm[0]) == d.mem[a:b]
    cfg = (tmp_path / "t.cfg").read_text()
    assert "start = $0200" in cfg and "t_r0.bin" in cfg


# ---------------------------------------------------------------- session commands (fake emulator)

def test_session_disasm_commands(tmp_path):
    import shutil
    from pathlib import Path

    from lynxdev.session import Session
    from lynxdev.symbols import Symbols
    fix = Path(__file__).resolve().parents[1] / "fixtures" / "mini.dbg"
    (tmp_path / "build").mkdir()
    shutil.copy(fix, tmp_path / "build" / "mini.dbg")
    prog = tmp_path / "build" / "mini.lnx"
    prog.write_bytes(b"")

    class Emu:
        program = str(prog)
        symbols = Symbols()
        steps = 0

        def read_mem(self, a, n, space="cpu"):
            m = bytearray(0x10000)
            m[0x400:0x40A] = bytes([0xA9, 1, 0x20, 0x08, 0x04, 0x4C, 0x0A, 0x04, 0x60, 0x60])
            return bytes(m[a:a + n])

        def addr(self, e):
            return int(e[1:], 16) if isinstance(e, str) and e.startswith("$") else int(e) if not isinstance(e, str) else 0x400

        def stepi(self, n=1):
            self.steps += 1
            return {"pc": 0x400, "why": "steps"}

        def regs(self):
            return {"PC": 0x400}

    s = Session(Emu(), {})
    cmds = s.commands()
    r = cmds["disasm_list"][0](addr="$0400", count=10)
    assert r["lines"][0]["kind"] == "label" and any(l["text"].startswith("jsr") for l in r["lines"])
    x = cmds["disasm_xrefs"][0]("$0408")
    assert {"from": 0x402, "kind": "call"} in x["xrefs"]
    a = cmds["disasm_annotate"][0]("$0408", label="helper", comment="does x")
    assert (tmp_path / "disasm.json").exists() and a["labels"] == 1
    assert any(l["text"] == "helper:" for l in cmds["disasm_list"][0](addr="$0400")["lines"])
    e = cmds["disasm_export"][0](path=str(tmp_path / "out" / "m"))
    assert Path(e["source"]).exists() and e["bins"]
    assert cmds["disasm_trace"][0](steps=3)["traced_pcs"] == 1
    assert cmds["disasm_info"][0]()["labels"] >= 1


def test_disasm_export_confined_to_project(tmp_path):
    from pathlib import Path

    from lynxdev.session import Session
    from lynxdev.symbols import Symbols
    proj = tmp_path / "proj"
    (proj / "build").mkdir(parents=True)
    outside = tmp_path / "outside"
    outside.mkdir()
    (proj / "link").symlink_to(outside, target_is_directory=True)
    prog = proj / "build" / "m.lnx"
    prog.write_bytes(b"")

    class Emu:
        program = str(prog)
        symbols = Symbols()

        def read_mem(self, a, n, space="cpu"):
            m = bytearray(0x10000)
            m[0x400:0x404] = bytes([0xA9, 1, 0x60, 0x60])
            return bytes(m[a:a + n])

        def addr(self, e):
            return 0x400

        def regs(self):
            return {"PC": 0x400}

    export = Session(Emu(), {}).commands()["disasm_export"][0]
    for bad in (str(outside / "x"), str(tmp_path / "x"), str(proj / ".." / "x"), "/tmp/lynx-disasm-x",
                str(proj / "link" / "x")):
        with pytest.raises(ValueError, match="only inside the project"):
            export(path=bad)
    assert not list(outside.iterdir()) and not (tmp_path / "x.s").exists()
    r = export()
    assert Path(r["source"]).parent == proj / "build" and r["bytes"] > 0
    r = export(path=str(proj / "build" / "o"))
    assert Path(r["source"]).exists()
