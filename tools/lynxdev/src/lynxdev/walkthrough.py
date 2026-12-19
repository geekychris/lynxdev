"""Game walkthroughs: a replayable, captioned input script per game (docs/WALKTHROUGHS.md).

A game directory holds

    walkthrough.inputs      the script (this module's format)
    WALKTHROUGH.md          the written walkthrough, with the screenshots / GIF it produced
    images/walkthrough/     shots and the captioned GIF (written by `./lynx walkthrough G --images`)

walkthrough.inputs, one directive per line (`#` starts a comment; quote text with "..."):

    press KEYS [hold=3] [release=3]      A, UP+B, OPTION1, PAUSE
    hold KEYS | release [KEYS|ALL] | pad DIRS
    wait FRAMES                          run that many frames
    until "log text" [max=600]           run until the guest log shows it (fails if it doesn't)
    caption "text" [frames=90]           show a caption (GIF + DevBench); `caption off` clears it
    shot images/walkthrough/01.png [scale=2]
    checkpoint NAME [md5=HEX]            record the screen hash (md5= is checked when present)
    expect "log text"                    the guest log (since load) must contain this

Everything is driven through frames, so a replay is deterministic: two replays give identical
checkpoint hashes. `record_checkpoints` writes the md5= values back into the file.
"""
from __future__ import annotations

import io
import re
import shlex
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable


class WalkthroughError(ValueError):
    pass


OPS = {"press", "hold", "release", "pad", "wait", "until", "caption", "shot", "checkpoint", "expect"}
OPTIONS = {"press": {"hold", "release"}, "until": {"max"}, "caption": {"frames"}, "shot": {"scale"},
           "checkpoint": {"md5"}}


@dataclass
class Step:
    line: int
    op: str
    args: list[str] = field(default_factory=list)
    opts: dict[str, str] = field(default_factory=dict)


def parse(text: str, name: str = "walkthrough.inputs") -> list[Step]:
    steps: list[Step] = []
    for n, raw in enumerate(text.splitlines(), 1):
        try:
            parts = shlex.split(raw, comments=True)
        except ValueError as ex:
            raise WalkthroughError(f"{name}:{n}: {ex}") from None
        if not parts:
            continue
        op, rest = parts[0].lower(), parts[1:]
        if op not in OPS:
            raise WalkthroughError(f"{name}:{n}: unknown directive {parts[0]!r} (one of {', '.join(sorted(OPS))})")
        args, opts = [], {}
        for r in rest:
            m = re.fullmatch(r"(\w+)=(.*)", r)
            if m and m.group(1) in OPTIONS.get(op, ()):
                opts[m.group(1)] = m.group(2)
            else:
                args.append(r)
        st = Step(n, op, args, opts)
        _validate(st, name)
        steps.append(st)
    return steps


def _int(st: Step, key: str, name: str, default: int | None = None) -> int:
    v = st.opts.get(key)
    if v is None:
        if default is None:
            raise WalkthroughError(f"{name}:{st.line}: {st.op} needs {key}=")
        return default
    try:
        n = int(v)
    except ValueError:
        raise WalkthroughError(f"{name}:{st.line}: {key}={v!r} is not a number") from None
    if n < 0:
        raise WalkthroughError(f"{name}:{st.line}: {key} must not be negative")
    return n


def _validate(st: Step, name: str):
    def need(n_args, usage):
        if len(st.args) != n_args:
            raise WalkthroughError(f"{name}:{st.line}: usage: {usage}")
    if st.op in ("press", "hold", "pad"):
        if st.op == "pad" and not st.args:
            st.args = [""]
        need(1, f"{st.op} KEYS")
    elif st.op == "release":
        if len(st.args) > 1:
            raise WalkthroughError(f"{name}:{st.line}: usage: release [KEYS|ALL]")
    elif st.op == "wait":
        need(1, "wait FRAMES")
        if not st.args[0].isdigit():
            raise WalkthroughError(f"{name}:{st.line}: wait needs a number of frames, got {st.args[0]!r}")
    elif st.op in ("until", "expect"):
        need(1, f'{st.op} "log text"')
    elif st.op == "caption":
        need(1, 'caption "text" [frames=N] | caption off')
    elif st.op == "shot":
        need(1, "shot PATH.png [scale=N]")
        if not st.args[0].endswith(".png"):
            raise WalkthroughError(f"{name}:{st.line}: shot path must end in .png")
        p = Path(st.args[0])
        if p.is_absolute() or ".." in p.parts:
            raise WalkthroughError(f"{name}:{st.line}: shot path must be relative, without ..")
    elif st.op == "checkpoint":
        need(1, "checkpoint NAME [md5=HEX]")
        md5 = st.opts.get("md5")
        if md5 is not None and not re.fullmatch(r"[0-9a-f]{32}", md5):
            raise WalkthroughError(f"{name}:{st.line}: md5= must be 32 hex digits")
    for k in ("hold", "release", "max", "frames", "scale"):
        if k in st.opts:
            _int(st, k, name)


def parse_file(path) -> list[Step]:
    p = Path(path)
    return parse(p.read_text(), str(p.name))


# ------------------------------------------------------------------ captions + GIF

def draw_caption(img, text: str, scale: int = 1):
    """A copy of the PIL image with the caption in a dark bar along the bottom."""
    from PIL import Image, ImageDraw
    img = img.convert("RGB")
    if scale > 1:
        img = img.resize((img.width * scale, img.height * scale), Image.NEAREST)
    if not text:
        return img
    d = ImageDraw.Draw(img, "RGBA")
    cols = max(8, img.width // 6)           # PIL's default font is ~6 px a character
    words, lines, cur = text.split(), [], ""
    for w in words:
        if cur and len(cur) + 1 + len(w) > cols:
            lines.append(cur)
            cur = w
        else:
            cur = f"{cur} {w}".strip()
    lines.append(cur)
    h = 12 * len(lines) + 6
    d.rectangle([0, img.height - h, img.width, img.height], fill=(0, 0, 0, 200))
    for i, ln in enumerate(lines):
        d.text((4, img.height - h + 3 + 12 * i), ln, fill=(255, 255, 255, 255))
    return img


def write_gif(frames: list, path, fps: float = 20.0) -> dict:
    """frames: PIL images. Writes a looping GIF; returns {path, frames, size}."""
    if not frames:
        raise WalkthroughError("no frames to write")
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    pal = [f.convert("RGB").quantize(colors=64, method=2) for f in frames]
    pal[0].save(p, save_all=True, append_images=pal[1:], duration=int(1000 / fps), loop=0, optimize=False)
    return {"path": str(p), "frames": len(frames), "size": list(frames[0].size)}


# ------------------------------------------------------------------ player

class Player:
    """Runs steps on an Emulator-like object (press/hold/release/pad/run/run_until/screenshot/
    screen_hash/log_text)."""

    def __init__(self, emu, base_dir=".", gif_scale: int = 2, every: int = 3, out_dir=None,
                 on_caption: Callable[[dict], None] | None = None, pace: Callable[[int], None] | None = None,
                 capture: bool = False):
        self.emu = emu
        self.base = Path(base_dir)
        self.out = Path(out_dir) if out_dir else self.base
        self.scale, self.every, self.capture = gif_scale, max(1, every), capture
        self.on_caption, self.pace = on_caption, pace
        self.frame = 0
        self.caption = ""
        self.caption_until: int | None = None
        self.frames: list = []
        self.captions: list[dict] = []
        self.checkpoints: list[dict] = []
        self.shots: list[str] = []
        self.failures: list[str] = []

    def _grab(self):
        if self.capture:
            self.frames.append(draw_caption(self.emu.screenshot(), self._current_caption(), self.scale))

    def _current_caption(self) -> str:
        if self.caption_until is not None and self.frame >= self.caption_until:
            self.caption, self.caption_until = "", None
        return self.caption

    def advance(self, n: int):
        left = n
        while left > 0:
            k = min(self.every, left)
            self.emu.run(k)
            self.frame += k
            left -= k
            if self.pace:
                self.pace(k)
            self._grab()

    def _fail(self, st: Step, msg: str):
        self.failures.append(f"line {st.line}: {msg}")

    def play(self, steps: list[Step]) -> dict:
        for st in steps:
            getattr(self, "_" + st.op)(st)
        return self.result()

    # ---- steps
    def _press(self, st):
        h, r = int(st.opts.get("hold", 3)), int(st.opts.get("release", 3))
        # hold/run/release through the emulator so input timing matches `./lynx replay`
        self.emu.hold(st.args[0])
        self.advance(h)
        self.emu.release(st.args[0])
        self.advance(r)

    def _hold(self, st):
        self.emu.hold(st.args[0])

    def _release(self, st):
        a = st.args[0] if st.args else None
        self.emu.release(None if a is None or a.upper() == "ALL" else a)

    def _pad(self, st):
        self.emu.pad(st.args[0])

    def _wait(self, st):
        self.advance(int(st.args[0]))

    def _until(self, st):
        mx = int(st.opts.get("max", 600))
        n = 0
        while n < mx:
            k = min(self.every, mx - n)
            if self.emu.run_until(st.args[0], k):
                break
            self.frame += k
            n += k
            if self.pace:
                self.pace(k)
            self._grab()
        else:
            self._fail(st, f"log never showed {st.args[0]!r} within {mx} frames")

    def _caption(self, st):
        if st.args[0].lower() == "off":
            self.caption, self.caption_until = "", None
            return
        frames = int(st.opts["frames"]) if "frames" in st.opts else None
        self.caption = st.args[0]
        self.caption_until = self.frame + frames if frames else None
        rec = {"frame": self.frame, "text": self.caption, "frames": frames}
        self.captions.append(rec)
        if self.on_caption:
            self.on_caption(rec)
        self._grab()

    def _shot(self, st):
        p = self.out / st.args[0]
        p.parent.mkdir(parents=True, exist_ok=True)
        img = self.emu.screenshot()
        sc = int(st.opts.get("scale", 2))
        draw_caption(img, "", sc).save(p)
        self.shots.append(str(p))

    def _checkpoint(self, st):
        h = self.emu.screen_hash()
        exp = st.opts.get("md5")
        rec = {"name": st.args[0], "frame": self.frame, "md5": h, "expected": exp, "line": st.line,
               "ok": exp is None or exp == h}
        self.checkpoints.append(rec)
        if not rec["ok"]:
            self._fail(st, f"checkpoint {st.args[0]}: screen hash {h} != recorded {exp}")

    def _expect(self, st):
        if st.args[0] not in self.emu.log_text():
            self._fail(st, f"log lacks {st.args[0]!r}")

    def result(self) -> dict:
        return {"ok": not self.failures, "failures": self.failures, "frames": self.frame,
                "checkpoints": self.checkpoints, "captions": self.captions, "shots": self.shots}


# ------------------------------------------------------------------ projects

def inputs_path(project_dir) -> Path:
    return Path(project_dir) / "walkthrough.inputs"


def run_project(project: str, images: bool = False, gif: str | None = None, runs_dir=None) -> dict:
    """Replay a project's walkthrough in a fresh emulator. Files go to build/walkthrough/<name>/
    unless images=True (then to <project>/images/walkthrough, for committing)."""
    from .emu import Emulator, project_dir
    from .session import resolve_program
    d = project_dir(project)
    if d is None:
        raise WalkthroughError(f"no project {project!r}")
    path = inputs_path(d)
    if not path.is_file():
        raise WalkthroughError(f"{project} has no walkthrough.inputs")
    steps = parse_file(path)
    out = d if images else d / "build" / "walkthrough"
    with Emulator() as emu:
        emu.load(resolve_program(project))
        pl = Player(_Adapter(emu), d, out_dir=out, capture=bool(gif) or images)
        res = pl.play(steps)
        if (gif or images) and pl.frames:
            target = Path(gif) if gif else out / "images" / "walkthrough" / "walkthrough.gif"
            res["gif"] = write_gif(pl.frames, target)
    res["project"] = project
    return res


class _Adapter:
    """Emulator -> the Player's interface."""

    def __init__(self, emu):
        self.emu = emu

    def run(self, n):
        return self.emu.run(n)

    def run_until(self, text, max_frames):
        return self.emu.run_until(text, max_frames)

    def hold(self, k):
        self.emu.hold(k)

    def release(self, k=None):
        self.emu.release(k)

    def pad(self, d):
        self.emu.pad(d)

    def screenshot(self):
        return self.emu.screenshot()

    def screen_hash(self):
        return self.emu.screen_hash()

    def log_text(self):
        return "\n".join(self.emu.debug_log)


class RemoteEmu:
    """A SessionClient -> the Player's interface (DevBench's 'Watch walkthrough')."""

    def __init__(self, client):
        self.c = client

    def run(self, n):
        return self.c.call("run", frames=n)

    def run_until(self, text, max_frames):
        return self.c.call("run_until", text=text, max_frames=max_frames)["found"]

    def hold(self, k):
        self.c.call("hold", keys=k)

    def release(self, k=None):
        self.c.call("release", **({"keys": k} if k else {}))

    def pad(self, d):
        self.c.call("pad", dirs=d)

    def screenshot(self):
        import base64

        from PIL import Image
        return Image.open(io.BytesIO(base64.b64decode(self.c.call("screenshot")["png_b64"])))

    def screen_hash(self):
        return self.c.call("screen_hash")["md5"]

    def log_text(self):
        return self.c.call("log", all=True)["text"]


def record_checkpoints(path, result: dict) -> int:
    """Write the md5= of each checkpoint in `result` into the inputs file; returns how many changed."""
    p = Path(path)
    lines = p.read_text().splitlines()
    by_line = {c["line"]: c["md5"] for c in result["checkpoints"]}
    changed = 0
    for i, ln in enumerate(lines, 1):
        if i in by_line:
            new = re.sub(r"\s+md5=[0-9a-f]{32}", "", ln.split("#")[0].rstrip()) + f" md5={by_line[i]}"
            if new != ln:
                lines[i - 1] = new
                changed += 1
    p.write_text("\n".join(lines) + "\n")
    return changed


def captions_feed(project_dir) -> list[dict]:
    """The script's captions with their frame positions (static: no emulator needed)."""
    out, frame, approx = [], 0, False
    for st in parse_file(inputs_path(project_dir)):
        if st.op == "wait":
            frame += int(st.args[0])
        elif st.op == "press":
            frame += int(st.opts.get("hold", 3)) + int(st.opts.get("release", 3))
        elif st.op == "until":
            approx = True        # the real position depends on when the log line appears
        elif st.op == "caption" and st.args[0].lower() != "off":
            out.append({"frame": frame, "text": st.args[0],
                        "frames": int(st.opts["frames"]) if "frames" in st.opts else None,
                        **({"approx": True} if approx else {})})
    return out


def check_files(project_dir) -> list[str]:
    """Static problems: missing WALKTHROUGH.md, unparsable script, images the markdown links to."""
    d = Path(project_dir)
    problems = []
    md = d / "WALKTHROUGH.md"
    if not md.is_file():
        problems.append("WALKTHROUGH.md missing")
    else:
        for target in re.findall(r"!\[[^\]]*\]\(([^)\s]+)\)", md.read_text()):
            if not target.startswith(("http://", "https://")) and not (d / target).is_file():
                problems.append(f"WALKTHROUGH.md links {target}, which doesn't exist")
    try:
        steps = parse_file(inputs_path(d))
        if not any(s.op == "checkpoint" for s in steps):
            problems.append("walkthrough.inputs has no checkpoint")
        if not any(s.op == "caption" for s in steps):
            problems.append("walkthrough.inputs has no caption")
    except (OSError, WalkthroughError) as ex:
        problems.append(str(ex))
    return problems
