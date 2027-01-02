"""caps.h on the Lynx (sdk/src/caps.c): screen, sprites, collisions, pacing, audio."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools" / "lynxdev" / "src"))

from lynxdev.emu import Emulator  # noqa: E402

HERE = Path(__file__).resolve().parent
PROG = HERE / "build" / "capstest.lnx"
failures = []


def check(name, ok, detail=""):
    print(f"  {'PASS' if ok else 'FAIL'} {name}{'' if ok or not detail else f'  ({detail})'}")
    if not ok:
        failures.append(name)


def box(x, y, w, h):
    return {(x + dx, y + dy) for dx in range(w) for dy in range(h)}


def bounds(pixels):
    if not pixels:
        return "nothing lit"
    xs, ys = [p[0] for p in pixels], [p[1] for p in pixels]
    return f"{len(pixels)} lit in x {min(xs)}..{max(xs)}, y {min(ys)}..{max(ys)}"


with Emulator() as emu:
    emu.load(PROG)

    def expect(line):
        ok = emu.run_until(line, 900)
        check(line.strip(), ok, [ln for ln in emu.debug_log if ln.startswith("capstest")][-3:])

    def screen(step, name, *boxes):
        check(f"step {step}", emu.run_until(f"capstest: step {step} draw=", 900))
        emu.run(5)
        img = emu.screenshot(HERE / "build" / f"{step}.png")
        px, black = img.load(), emu.palette()[0]
        got = {(x, y) for x in range(img.width) for y in range(img.height) if px[x, y] != black}
        want = set().union(*boxes)
        check(name, got == want, f"{bounds(got)}; want {bounds(want)}")
        return px

    expect("capstest: caps 0429 160x102 hz=60 spr=16\n")
    expect("capstest: cells 8x8 map=32x16\n")
    expect("capstest: tile get=1 0 0\n")
    px = screen("A", "tiles where they were put", box(0, 0, 8, 8), box(16, 8, 8, 8), box(32, 8, 8, 8))
    pal = emu.palette()
    check("colour 0 = the art's pens, else one colour", (px[17, 9], px[33, 9]) == (pal[2], pal[5]),
          (px[17, 9], px[33, 9]))
    screen("B", "scroll by one pixel", box(0, 0, 7, 8), box(15, 8, 8, 8), box(31, 8, 8, 8))
    screen("C", "scroll 5,3", box(0, 0, 3, 5), box(11, 5, 8, 8), box(27, 5, 8, 8))
    screen("D", "the clamped far corner", box(8, 6, 8, 8), box(152, 94, 8, 8))
    both = [box(0, 0, 8, 8), box(16, 8, 8, 8), box(104, 32, 8, 8)]
    screen("E", "caps_show: the other buffer", *both)
    screen("F", "caps_show: back", *both, box(40, 16, 8, 8))
    screen("G", "the scroll moves tiles, not sprites", box(11, 5, 8, 8), box(20, 30, 8, 8))
    px = screen("H", "sprites clipped at the edges", box(0, 0, 4, 4), box(156, 98, 4, 4))
    check("sprite colour", (px[0, 0], px[158, 100]) == (emu.palette()[3], emu.palette()[7]))
    expect("capstest: hits=8001\n")
    expect("capstest: apart=0000\n")
    screen("J", "off screen and hidden", set())
    expect("capstest: pace ones=50 frames=50\n")
    expect("capstest: flip blanks=1\n")
    expect("capstest: full screen commits=10 ")
    emu.run_until("\n", 5)

    def audio(line, check_name, channel, vol, backup=None):
        expect(line)
        regs = emu.hw()["mikey"]
        got = (regs[f"aud{channel}vol"], regs[f"aud{channel}tback"])
        check(check_name, got[0] == vol and (backup is None or got[1] == backup), f"vol/backup {got}")

    audio("capstest: note on\n", "a note", 0, 80, 0x8D)
    audio("capstest: note low\n", "low notes and loud volumes clamp", 0, 120, 0xEE)
    audio("capstest: note off active=0\n", "note 0 is off", 0, 0)
    audio("capstest: sfx start active=14\n", "noise effect starts", 1, 24)
    start = emu.hw()["mikey"]["aud2tback"]
    audio("capstest: sfx one\n", "one step a frame however often ticked", 1, 16)
    check("sweep raises the pitch", emu.hw()["mikey"]["aud2tback"] < start)
    audio("capstest: sfx end active=0\n", "effects decay to silence", 1, 0)
    check("done", emu.run_until("LYNX:DONE", 100))
    print("\n".join(ln for ln in emu.debug_log if "full screen" in ln))
    if failures:
        print("\n".join(emu.debug_log[-15:]))

print(f"{'FAIL' if failures else 'PASS'}: capstest")
sys.exit(1 if failures else 0)
