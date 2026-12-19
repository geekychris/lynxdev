# Disassembler

A whole-memory 65SC02 listing with labels, a code/data split, cross-references, saved annotations and an
export to ca65 source that assembles back to the same bytes. It is the Lynx adaptation of the c64_dev
disassembler (host-side Python, DevBench tab, MCP tools). Code: `tools/lynxdev/src/lynxdev/disasm.py`
(opcode table: `cpu6502.py`, register names: `hwnames.py`).

Open the **Disassembly** tab of `/debugger` in DevBench, or use the session commands / MCP tools:

| Command | |
|---|---|
| `disasm_list(addr=pc, count=200)` | listing from the running program's RAM (the lines before `addr` are the start of the item containing it) |
| `disasm_xrefs(addr)` | `call` (JSR), `jump` (JMP), `branch`, `read`, `write`, `data` (word tables) |
| `disasm_annotate(addr, label?, comment?, kind?, length)` | name / comment an address; `kind` = `code`, `bytes`, `string`, `words`, `auto` (clear) forces `length` bytes |
| `disasm_export(path?)` | ca65 source + ld65 config (default `projects/<p>/build/<p>-disasm.s`, `.cfg`) |
| `disasm_trace(steps=5000)` | single-step and record the executed addresses |
| `disasm_info` | regions, byte counts, label / xref counts |

## Code vs data

The image is the program's loaded segments (from the `.dbg`; BSS, zero page and the boot loader are
not part of it). In order of trust:

1. addresses seen by `disasm_trace` (a sampled execution trace; slow, one round trip per instruction,
   and it moves the program: save a state first);
2. your annotation regions;
3. recursive descent from entry points: C/asm function scopes from the `.dbg`, symbols in code segments
   (`CODE STARTUP LOWCODE ONCE`), following `JSR`/`JMP`/branches;
4. a linear sweep of the code segments' bytes that descent did not reach;
5. the rest is data: ASCII strings (4+ printable bytes, with the 0 terminator), word tables (3+ words that point at
   code or labelled addresses) and bytes. Undefined opcodes are never code (`.byte`).

The emulator has no execution-trace hook (c64_dev's `cover`); descent plus the sweep give the same split
for cc65 programs, and `disasm_trace` covers the dynamic cases (jump tables, self-modifying code).
Without a `.dbg` a program is analysed from its first region only.

Labels: symbols from the `.lbl`/`.map` (assembler-safe ones), your annotations, then generated
`sub_XXXX` (call target), `loc_XXXX` (jump/branch target), `tab_XXXX` (word table), `data_XXXX`.
Suzy and Mikey registers are named (`SUZYBUSEN`, `TIM0BKUP`, `AUD0VOL`, ...), as comments in the listing
and `NAME = $FC90` equates in the export.

## Annotations

`projects/<p>/disasm.json` (next to the Makefile, so it can be committed; `build/` is disposable):

```json
{"version": 1, "labels": {"0220": "clear_zp"}, "comments": {"0220": "zeroes $12"},
 "regions": [{"start": "0246", "length": 3, "kind": "bytes"}]}
```

Sorted keys, versioned: a newer `version` than the tool knows is refused rather than overwritten.

## Export and round trip

`disasm_export` writes `<base>.s` (`.setcpu "65SC02"`, one `.segment "R<n>"` per region) and `<base>.cfg`
(an ld65 config placing each region at its address, output `<base>_r<n>.bin`):

```sh
ca65 -o x.o x.s && ld65 -C x.cfg -o /dev/null x.o      # x_r0.bin == the original region
```

Byte-identical output relies on `a:`/`z:` addressing forcing (`lda a:$0012` stays 3 bytes),
`.byte` for undefined opcodes and data, and absolute `NAME = $addr` equates for registers.
`tests/test_disasm_roundtrip.py` does this for `hello` and `debugtest` with the real ca65/ld65
(skipped without cc65); `tests/unit/test_disasm.py` checks the same with a small assembler.

Out of scope: Rockwell/NMOS undocumented opcodes, the boot ROM, in-browser editing.
