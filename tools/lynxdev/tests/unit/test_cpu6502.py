from lynxdev.cpu6502 import OPCODES, SIZE, access, c_tables, disasm_one


def dis(data, addr=0x1000, sym=None):
    mem = {addr + i: b for i, b in enumerate(data)}
    return disasm_one(lambda a: mem.get(a & 0xFFFF, 0), addr, sym)


def test_opcode_table_complete():
    assert len(OPCODES) == 256
    for op, (_m, mode) in enumerate(OPCODES):
        assert mode in SIZE
        size, _b, _t = dis([op, 0, 0])
        assert size == SIZE[mode]


def test_disasm_known_instructions():
    assert dis([0xA9, 0x42])[2] == "LDA #$42"
    assert dis([0x8D, 0x00, 0x20])[2] == "STA $2000"
    assert dis([0x4C, 0x34, 0x12])[2] == "JMP $1234"
    assert dis([0x60])[2] == "RTS"
    assert dis([0x4C, 0x34, 0x12], sym=lambda a: "start" if a == 0x1234 else None)[2] == "JMP start"


def test_branch_target_and_65c02():
    assert dis([0xD0, 0xFE], addr=0x2000)[2] == "BNE $2000"       # branch to self
    assert dis([0xD0, 0xFB], addr=0x0002)[2] == "BNE $FFFF"       # wraps below 0
    assert dis([0x9C, 0x00, 0x30])[2] == "STZ $3000"
    assert dis([0x80, 0x02], addr=0x100)[2] == "BRA $0104"
    assert dis([0xDA])[2] == "PHX"


def test_access_classification():
    assert access(0x8D) == "W"      # STA abs
    assert access(0xAD) == "R"      # LDA abs
    assert access(0xEE) == "M"      # INC abs
    assert access(0x0E) == "M"      # ASL abs
    assert access(0x4C) == "-"      # JMP
    assert access(0x20) == "-"      # JSR
    assert access(0xA9) == "-"      # LDA #imm
    lines = [ln for ln in c_tables().splitlines() if ln.startswith("\t")]
    modes = "".join(ln.strip().strip(";").strip('"') for ln in lines[:4])
    acc = "".join(ln.strip().strip(";").strip('"') for ln in lines[4:])
    assert len(modes) == len(acc) == 256
    assert acc == "".join(access(i) for i in range(256))
    assert modes[0xA9] == "#" and modes[0x8D] == "a" and modes[0xD0] == "r"
