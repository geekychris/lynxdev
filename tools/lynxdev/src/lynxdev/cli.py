"""lynxdev command line (usually reached through ./lynx).

  lynxdev run <program> [--rotate R] [--zoom Z]         window session (free-running)
  lynxdev serve [program] [--window] [--mode paused|running]   session process
  lynxdev test <program> [--frames N]                   headless: pass on LYNX:DONE, fail on LYNX:FAIL
  lynxdev log <program> [--frames N] [--press KEYS@FRAME ...]
  lynxdev shot <program> -o out.png [--until TEXT] [--frames N] [--press KEYS@FRAME] [--scale 2]
  lynxdev video <program> -o out.gif|.mp4 [--until TEXT] [--frames N]
  lynxdev record <program> -o r.json [--press ...]; lynxdev replay r.json --runs 2
  lynxdev ctl [--port N] <cmd> [key=value ...]          remote-control a session (ctl help)
  lynxdev sessions                                      running sessions
  lynxdev symbols <program> [pattern]
  lynxdev sprite <in.png|in.txt> -o out.c [--name N] [--bpp B] [--frames WxH] [--palette default|image|list]
  lynxdev arcade [--list] [--play GAME] [--all] [--devbench]   the games menu
  lynxdev devbench [--port N] [--open]                  web UI + REST + MCP over HTTP (:3690)

<program> is a project name (newest build output) or a .lnx/.lys file.
Buttons: UP DOWN LEFT RIGHT A B OPTION1 OPTION2 PAUSE, combined with + (UP+A).
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .emu import Emulator, EmulatorError, save_video

CONTROLS = ("Arrows = d-pad, Z or Left Alt = A (outer), X, Left Ctrl or Cmd = B (inner), 1 = OPTION1, "
            "2 = OPTION2, P or Return = PAUSE, Esc quits (emulator/README.md)")
LAYERS = ["screen"]
from .session import resolve_program


def _timed(a) -> list[tuple[int, str, object]]:
    """--press/--hold/--release KEYS@FRAME and --script file -> sorted
    [(frame since load, action, arg)]."""
    out = []
    for kind in ("press", "hold", "release"):
        for spec in getattr(a, kind, None) or []:
            arg, _, frame = spec.rpartition("@")
            if not arg or not frame.isdigit():
                raise SystemExit(f"--{kind} wants VALUE@FRAME, got {spec!r}")
            out.append((int(frame), kind, arg))
    if getattr(a, "script", None):
        for st in json.loads(Path(a.script).read_text()):
            out.append((int(st.get("at", 0)), "step", st))
    return sorted(out, key=lambda x: x[0])


def _apply(emu: Emulator, kind: str, arg, at: int):
    if kind == "press":
        emu.press(arg)
    elif kind == "hold":
        emu.hold(arg)
    elif kind == "release":
        emu.release(None if arg in ("", "ALL", "all") else arg)
    else:
        emu.sequence([{k: v for k, v in arg.items() if k != "at"}])


def _drive(emu: Emulator, frames: int, actions, until: str | None = None) -> bool:
    """Run to `frames` frames since load (or until the log shows `until`),
    doing the timed actions at their frames. Returns whether `until` was seen."""
    for at, kind, arg in actions:
        if until:
            n = at - emu.position()["since_load"]
            if n > 0 and emu.run_until(until, n):
                return True
        emu.run_to(at)
        _apply(emu, kind, arg, at)
    rest = frames - emu.position()["since_load"]
    if until:
        return emu.run_until(until, max(rest, 0))
    if rest > 0:
        emu.run_to(frames)
    return True


def _finish(emu: Emulator, a):
    if getattr(a, "record", None):
        rec = emu.save_replay(a.record)
        print(f"replay saved: {a.record} ({len(rec['events'])} input events)", file=sys.stderr)


def cmd_test(a) -> int:
    prog = resolve_program(a.program)
    with Emulator(rotate=a.rotate or "none") as emu:
        emu.load(prog)
        if emu.run_until("LYNX:", a.frames):
            emu.run(2)                    # let it finish the line ("LYNX:DONE")
        text = emu.log(0)
    print(text, end="" if text.endswith("\n") else "\n")
    if "LYNX:FAIL" in text:
        print(f"FAIL: {Path(prog).name}")
        return 1
    if "LYNX:DONE" in text:
        print(f"PASS: {Path(prog).name}")
        return 0
    print(f"FAIL: {Path(prog).name}: no LYNX:DONE within {a.frames} frames "
          "(add a test.py, or call lynx_done() when your checks pass)")
    return 1


def cmd_log(a) -> int:
    prog = resolve_program(a.program)
    with Emulator(rotate=a.rotate or "none") as emu:
        emu.load(prog)
        _drive(emu, a.frames, _timed(a))
        sys.stdout.write(emu.log(0))
        _finish(emu, a)
    return 0


def cmd_shot(a) -> int:
    prog = resolve_program(a.program)
    with Emulator(rotate=a.rotate or "none") as emu:
        emu.load(prog)
        found = _drive(emu, a.frames, _timed(a), a.until)
        if a.until and not found:
            print(f"warning: {a.until!r} not seen within {a.frames} frames", file=sys.stderr)
        emu.run(a.settle)
        img = emu.screenshot(a.output, scale=a.scale, layer=a.layer)
        _finish(emu, a)
    print(f"{a.output} ({img.width}x{img.height})")
    return 0 if found else 1


def cmd_video(a) -> int:
    """Film a run. --press/--hold/--release/--script frames count from
    the load, as for log/shot; the recording starts at --until's match (or
    --start, or the load) and covers --frames frames, input applied at its
    frames during the recording too."""
    prog = resolve_program(a.program)
    actions = _timed(a)
    with Emulator(rotate=a.rotate or "none") as emu:
        emu.load(prog)
        if a.until:
            pending = [x for x in actions]
            # inputs before the --until match are applied on the way
            found = False
            while pending and not found:
                at, kind, arg = pending[0]
                n = at - emu.position()["since_load"]
                if n > 0 and emu.run_until(a.until, n):
                    found = True
                    break
                _apply(emu, kind, arg, at)
                pending.pop(0)
            if not found and not emu.run_until(a.until, 5000):
                print(f"warning: {a.until!r} not seen", file=sys.stderr)
            actions = pending
        elif a.start:
            _drive(emu, a.start, [x for x in actions if x[0] < a.start])
        start = emu.position()["since_load"]
        # while filming, a press is a hold and a release 3 frames later (press()
        # itself runs frames, which would skip pictures)
        exp = []
        for at, kind, arg in actions:
            if at < start:
                continue
            if kind == "press":
                exp += [(at, "hold", arg), (at + 3, "release", arg)]
            else:
                exp.append((at, kind, arg))
        actions = sorted(exp, key=lambda x: x[0])
        shots = []
        every = max(1, a.every)
        for f in range(0, max(1, a.frames), every):
            target = start + f
            while actions and actions[0][0] <= target:
                at, kind, arg = actions.pop(0)
                emu.run_to(at)
                _apply(emu, kind, arg, at)
            emu.run_to(target)
            shots.append(emu.screenshot(scale=a.scale))
        fps = emu.hz / every
        save_video(shots, a.output, fps)
    print(f"{a.output} ({len(shots)} frames, {fps:g} fps, {shots[0].width}x{shots[0].height})")
    return 0


def cmd_record(a) -> int:
    """Record a scripted run from the load (agent input) as a v2 recording."""
    prog = resolve_program(a.program)
    with Emulator(rotate=a.rotate or "none") as emu:
        emu.load(prog)
        # from the reset: a snapshot taken while a tape is loading misses the tape state
        emu.record_input("start", from_reset=True)
        _drive(emu, a.frames, _timed(a))
        r = emu.record_input("save", a.output)
    print(f"{r['path']}: {r['events']} input changes, {r['frames']} frames, {r['hashes']} frame hashes")
    return 0


def cmd_walkthrough(a) -> int:
    from . import walkthrough as wt
    from .emu import project_dir
    d = project_dir(a.program)
    if d is None:
        print(f"FAIL: no project {a.program!r}")
        return 1
    if a.check_files:
        problems = wt.check_files(d)
        for pr in problems:
            print(f"  FAIL {pr}")
        print(f"{'FAIL' if problems else 'PASS'}: walkthrough files of {a.program}")
        return 1 if problems else 0
    try:
        results = [wt.run_project(a.program, images=a.images and i == 0, gif=a.gif if i == 0 else None)
                   for i in range(max(1, a.runs))]
    except (wt.WalkthroughError, FileNotFoundError, EmulatorError) as ex:
        print(f"FAIL: {ex}")
        return 1
    hashes = [[c["md5"] for c in r["checkpoints"]] for r in results]
    same = all(h == hashes[0] for h in hashes)
    ok = same and all(r["ok"] for r in results)
    if a.record and ok:
        n = wt.record_checkpoints(wt.inputs_path(d), results[0])
        print(f"recorded {n} checkpoint hash(es) in {wt.inputs_path(d)}")
    if a.json:
        print(json.dumps({"ok": ok, "identical": same, "runs": len(results), "result": results[0]}))
        return 0 if ok else 1
    for i, r in enumerate(results, 1):
        for c in r["checkpoints"]:
            print(f"  {'PASS' if c['ok'] else 'FAIL'} run {i} checkpoint {c['name']} frame {c['frame']} {c['md5'][:8]}")
        for f in r["failures"]:
            print(f"  FAIL run {i} {f}")
    if len(results) > 1:
        print(f"  {'PASS' if same else 'FAIL'} {len(results)} replays give identical checkpoint hashes")
    if results[0].get("gif"):
        print(f"  gif: {results[0]['gif']['path']} ({results[0]['gif']['frames']} frames)")
    print(f"{'PASS' if ok else 'FAIL'}: walkthrough of {a.program}, {results[0]['frames']} frames, "
          f"{len(results[0]['captions'])} captions")
    return 0 if ok else 1


def cmd_replay(a) -> int:
    rec = json.loads(Path(a.file).read_text())
    if rec.get("version") == 2:
        digests = []
        ok = True
        for i in range(a.runs):
            with Emulator(rotate=rec.get("rotate") or "none") as emu:
                r = emu.replay(a.file, verify=True)
                if a.output and i == 0:
                    emu.screenshot(a.output)
            seq = [h for _, h in r["hashes"]]
            digests.append(seq)
            print(f"  {'PASS' if r['ok'] else 'FAIL'} run {i + 1}: {r.get('compared', 0)} frame hashes compared, "
                  f"{r.get('mismatches', 0)} mismatches"
                  + (f" (first at frame {r['first_mismatch']})" if r.get("first_mismatch") is not None else ""))
            ok = ok and r["ok"]
        if a.runs > 1:
            same = all(d == digests[0] for d in digests)
            print(f"  {'PASS' if same else 'FAIL'} {a.runs} replays give identical hash sequences ({len(digests[0])} frames)")
            ok = ok and same
        print(f"{'PASS' if ok else 'FAIL'}: replay of {Path(rec['program']).name}, {len(rec['events'])} input changes")
        return 0 if ok else 1
    with Emulator(rotate=rec.get("rotate") or "none") as emu:
        r = emu.replay(rec, verify=True)
        if a.output:
            emu.screenshot(a.output)
    for c in r["checkpoints"]:
        print(f"  {'PASS' if c['ok'] else 'FAIL'} {c['label']} at frame {c['f']} t={c['t']}"
              + ("" if c["ok"] else f"  (expected {c['expected'][:8]}, got {c['got'][:8]})"))
    print(f"{'PASS' if r['ok'] else 'FAIL'}: replay of {Path(rec['program']).name}, {r['events']} input events")
    return 0 if r["ok"] else 1


def cmd_ctl(a) -> int:
    from .control import ProtocolError, SessionClient, list_sessions
    port = a.port
    if port is None:
        ss = list_sessions()
        if not ss:
            print("no running session (./lynx run <project>, or ./lynx serve)", file=sys.stderr)
            return 1
        port = ss[-1]["control_port"]
    args = {}
    for kv in a.args:
        k, _, v = kv.partition("=")
        try:
            args[k] = json.loads(v)
        except json.JSONDecodeError:
            args[k] = v
    c = SessionClient(port)
    try:
        res = c.call(a.command, **args)
    except ProtocolError as ex:
        print(f"error: {ex}", file=sys.stderr)
        return 1
    if isinstance(res, dict) and "png_b64" in res:
        res = {k: v for k, v in res.items() if k != "png_b64"}
    if isinstance(res, dict) and len(res) <= 2 and any(k in res for k in ("listing", "dump", "text", "output")):
        for k in ("listing", "dump", "text", "output"):
            if k in res:
                print(res[k])
    else:
        print(json.dumps(res, indent=1))
    return 0


def cmd_sessions(a) -> int:
    from .control import list_sessions
    ss = list_sessions()
    if not ss:
        print("no sessions")
    for s in ss:
        print(f"pid {s['pid']:>6}  control :{s['control_port']}  emu :{s.get('emu_port', '-')}  "
              f"{s.get('rotate', 'none'):<6} {'window' if s['window'] else 'headless'} {s['mode']:<8} {s.get('program') or ''}")
    return 0


def cmd_symbols(a) -> int:
    from .symbols import Symbols
    prog = resolve_program(a.program)
    s = Symbols.load(Path(prog).with_suffix(".map"))
    for d in s.search(a.pattern or "", 10000):
        print(f"{d['hex']}  {d['name']}")
    return 0


def cmd_sprite(a) -> int:
    from .sprite import SpriteError, convert
    try:
        r = convert(a.input, a.output, a.name, a.bpp, a.palette, a.frames)
    except (SpriteError, OSError) as ex:
        print(f"sprite: {ex}", file=sys.stderr)
        return 1
    print(f"{r['c']} + {r['h']}: {r['w']}x{r['h_px']}, {r['bpp']} bpp, {r['frames']} frame(s), {r['bytes']} bytes")
    return 0


def main(argv=None) -> int:
    argv = sys.argv[1:] if argv is None else list(argv)
    if argv[:1] == ["arcade"]:
        from .arcade import main as arcade
        return arcade(argv[1:])
    ap = argparse.ArgumentParser(prog="lynxdev", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("serve")
    p.add_argument("program", nargs="?")
    p.add_argument("--window", action="store_true")
    p.add_argument("--rotate", choices=["none", "left", "right"])
    p.add_argument("--mode", choices=["paused", "running"])
    p.add_argument("--port", type=int, default=0)
    p.add_argument("--zoom", type=int)
    p.add_argument("--quiet", action="store_true")

    p = sub.add_parser("run")
    p.add_argument("program", nargs="?")
    p.add_argument("--rotate", choices=["none", "left", "right"])
    p.add_argument("--port", type=int, default=0)
    p.add_argument("--zoom", type=int)

    for name in ("test", "log", "shot"):
        p = sub.add_parser(name)
        p.add_argument("program")
        p.add_argument("--rotate", choices=["none", "left", "right"])
        p.add_argument("--frames", type=int, default=3000 if name == "test" else 500)
        if name != "test":
            p.add_argument("--press", action="append", metavar="KEYS@FRAME",
                           help="press+release at a frame since load (e.g. A@200, PAUSE@100, UP+B@300)")
            p.add_argument("--hold", action="append", metavar="KEYS@FRAME")
            p.add_argument("--release", action="append", metavar="KEYS@FRAME", help="ALL@FRAME releases everything")
            p.add_argument("--script", help="JSON list of sequence steps with \"at\" frames")
            p.add_argument("--record", metavar="REPLAY.json", help="save the input log as a replay")
        if name == "shot":
            p.add_argument("-o", "--output", default="shot.png")
            p.add_argument("--until")
            p.add_argument("--settle", type=int, default=2, help="frames to run after --until matches")
            p.add_argument("--scale", type=int, default=1)
            p.add_argument("--layer", default="screen", choices=LAYERS)

    p = sub.add_parser("video")
    p.add_argument("program")
    p.add_argument("--start", type=int, default=0, help="start recording at this frame since load")
    p.add_argument("--press", action="append", metavar="KEYS@FRAME", help="press+release (frames since load)")
    p.add_argument("--hold", action="append", metavar="KEYS@FRAME")
    p.add_argument("--release", action="append", metavar="KEYS@FRAME", help="ALL@FRAME releases everything")
    p.add_argument("--script", help="JSON list of sequence steps with \"at\" frames")
    p.add_argument("-o", "--output", default="video.gif", help=".gif, .mp4 (ffmpeg) or a directory")
    p.add_argument("--rotate", choices=["none", "left", "right"])
    p.add_argument("--until", help="start recording when the log shows this")
    p.add_argument("--frames", type=int, default=150)
    p.add_argument("--every", type=int, default=1)
    p.add_argument("--scale", type=int, default=1)
    p.add_argument("--layer", default="screen", choices=LAYERS)

    p = sub.add_parser("replay")
    p.add_argument("file")
    p.add_argument("-o", "--output", help="screenshot at the end")
    p.add_argument("--runs", type=int, default=1, help="replay N times and require identical hash sequences")

    p = sub.add_parser("walkthrough", help="replay a game's walkthrough.inputs (captions, shots, checkpoints, GIF)")
    p.add_argument("program", help="project or game name")
    p.add_argument("--runs", type=int, default=1, help="replay N times; checkpoint hashes must be identical")
    p.add_argument("--images", action="store_true", help="write shots + walkthrough.gif into <project>/images/walkthrough/")
    p.add_argument("--gif", help="write the captioned GIF here")
    p.add_argument("--record", action="store_true", help="write the checkpoint hashes (md5=) into walkthrough.inputs")
    p.add_argument("--json", action="store_true", help="print the result as one JSON object")
    p.add_argument("--check-files", action="store_true", help="only check WALKTHROUGH.md / the script (no emulator)")

    p = sub.add_parser("record")
    p.add_argument("program")
    p.add_argument("-o", "--output", default="recording.json")
    p.add_argument("--rotate", choices=["none", "left", "right"])
    p.add_argument("--frames", type=int, default=500)
    p.add_argument("--press", action="append", metavar="KEYS@FRAME")
    p.add_argument("--hold", action="append", metavar="KEYS@FRAME")
    p.add_argument("--release", action="append", metavar="KEYS@FRAME")
    p.add_argument("--script")

    p = sub.add_parser("ctl")
    p.add_argument("--port", type=int)
    p.add_argument("command")
    p.add_argument("args", nargs="*")

    sub.add_parser("sessions")

    p = sub.add_parser("symbols")
    p.add_argument("program")
    p.add_argument("pattern", nargs="?")

    p = sub.add_parser("sprite", help="PNG or text art -> Suzy sprite data (C source + header)")
    p.add_argument("input")
    p.add_argument("-o", "--output", required=True, help="the .c to write (the .h goes beside it)")
    p.add_argument("--name")
    p.add_argument("--bpp", type=int, choices=[1, 2, 3, 4])
    p.add_argument("--palette", default="default", help="default | image | 16 comma-separated 0xGBR values")
    p.add_argument("--frames", help="slice a PNG sheet into WxH frames")

    p = sub.add_parser("devbench")
    p.add_argument("--port", type=int, default=3690)
    p.add_argument("--host", default="127.0.0.1")
    p.add_argument("--open", action="store_true")

    a = ap.parse_args(argv)
    if a.cmd == "serve":
        from .session import serve
        serve(resolve_program(a.program), a.rotate, a.window, a.mode, a.port, a.zoom, a.quiet)
        return 0
    if a.cmd == "run":
        from .session import serve
        prog = resolve_program(a.program)
        print("window session; ./lynx ctl <cmd> drives it, Claude can emu_attach(). Ctrl-C or close the window to stop.")
        print(CONTROLS)
        serve(prog, a.rotate, True, "running", a.port, a.zoom)
        return 0
    if a.cmd == "devbench":
        from .devbench import main as devbench
        devbench(a.port, a.host, a.open)
        return 0
    return {"test": cmd_test, "log": cmd_log, "shot": cmd_shot, "ctl": cmd_ctl,
            "video": cmd_video, "replay": cmd_replay, "walkthrough": cmd_walkthrough, "record": cmd_record,
            "sessions": cmd_sessions, "symbols": cmd_symbols, "sprite": cmd_sprite}[a.cmd](a)


if __name__ == "__main__":
    sys.exit(main())
