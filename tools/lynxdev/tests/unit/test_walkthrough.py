import pytest
from PIL import Image

from lynxdev import walkthrough as wt

SCRIPT = '''
# a tiny walkthrough
caption "Title screen" frames=30
wait 10
press A hold=2 release=1
hold RIGHT
wait 4
release ALL
until "ready" max=20
shot images/walkthrough/01.png scale=2
checkpoint title
expect "ready"
caption off
'''


class FakeEmu:
    def __init__(self, log="booting ready"):
        self.frames = 0
        self.held = []
        self.log = log
        self.runs = []

    def run(self, n):
        self.frames += n
        self.runs.append(n)

    def run_until(self, text, n):
        return text in self.log

    def hold(self, k):
        self.held.append(("hold", k))

    def release(self, k=None):
        self.held.append(("release", k))

    def pad(self, d):
        self.held.append(("pad", d))

    def screenshot(self):
        return Image.new("RGB", (160, 102), (self.frames % 200, 10, 10))

    def screen_hash(self):
        return f"{self.frames:032x}"

    def log_text(self):
        return self.log


def test_parse_ok():
    steps = wt.parse(SCRIPT)
    assert [s.op for s in steps][:4] == ["caption", "wait", "press", "hold"]
    assert steps[0].args == ["Title screen"] and steps[0].opts == {"frames": "30"}
    assert steps[2].opts == {"hold": "2", "release": "1"}


def test_parse_errors_have_line_numbers():
    for text, line in [("wait 3\nbogus 1\n", 2), ("press\n", 1), ("wait x\n", 1), ('caption "unterminated\n', 1),
                       ("shot ../x.png\n", 1), ("shot a.jpg\n", 1), ("checkpoint a md5=zz\n", 1),
                       ("press A hold=-1\n", 1), ("\n\nuntil\n", 3)]:
        with pytest.raises(wt.WalkthroughError) as ei:
            wt.parse(text, "w.inputs")
        assert f"w.inputs:{line}:" in str(ei.value), text


def test_text_with_equals_is_not_an_option():
    s = wt.parse('until "n=60" max=5\n')[0]
    assert s.args == ["n=60"] and s.opts == {"max": "5"}


def test_play_orders_frames_and_checks(tmp_path):
    e = FakeEmu()
    pl = wt.Player(e, tmp_path, every=3, capture=True)
    res = pl.play(wt.parse(SCRIPT))
    assert res["ok"], res
    assert e.frames == 10 + 2 + 1 + 4 and pl.frame == e.frames
    assert e.held[:3] == [("hold", "A"), ("release", "A"), ("hold", "RIGHT")]
    assert res["checkpoints"][0]["frame"] == 17 and res["checkpoints"][0]["md5"] == f"{17:032x}"
    assert (tmp_path / "images/walkthrough/01.png").exists()
    assert res["captions"] == [{"frame": 0, "text": "Title screen", "frames": 30}]
    assert len(pl.frames) > 4


def test_checkpoint_mismatch_and_missing_log(tmp_path):
    e = FakeEmu(log="nothing")
    res = wt.Player(e, tmp_path).play(wt.parse('wait 3\ncheckpoint a md5=' + "0" * 32 + '\nexpect "ready"\nuntil "ready" max=4\n'))
    assert not res["ok"] and len(res["failures"]) == 3
    assert "line 2" in res["failures"][0]


def test_caption_expires_in_gif(tmp_path):
    e = FakeEmu()
    pl = wt.Player(e, tmp_path, every=1, capture=True)
    pl.play(wt.parse('caption "hi" frames=2\nwait 5\n'))
    with_caption = [f.getpixel((2, f.height - 3)) for f in pl.frames]
    assert with_caption[0] != with_caption[-1]       # bar present then gone


def test_gif_is_valid_multiframe(tmp_path):
    frames = [wt.draw_caption(Image.new("RGB", (160, 102), (i * 20, 0, 0)), "caption " * 8, 2) for i in range(4)]
    info = wt.write_gif(frames, tmp_path / "o" / "w.gif", fps=10)
    im = Image.open(info["path"])
    assert im.format == "GIF" and im.n_frames == 4 and im.size == (320, 204)
    with pytest.raises(wt.WalkthroughError):
        wt.write_gif([], tmp_path / "x.gif")


def test_record_checkpoints_roundtrip(tmp_path):
    p = tmp_path / "walkthrough.inputs"
    p.write_text('wait 2\ncheckpoint a  # first\ncheckpoint b md5=' + "1" * 32 + "\n")
    res = wt.Player(FakeEmu(), tmp_path).play(wt.parse_file(p))
    assert wt.record_checkpoints(p, res) == 2
    again = wt.Player(FakeEmu(), tmp_path).play(wt.parse_file(p))
    assert again["ok"] and all(c["expected"] for c in again["checkpoints"])


def test_captions_feed_and_check_files(tmp_path):
    (tmp_path / "walkthrough.inputs").write_text('wait 10\ncaption "one"\npress A\ncaption "two" frames=5\ncheckpoint x\n')
    feed = wt.captions_feed(tmp_path)
    assert feed == [{"frame": 10, "text": "one", "frames": None}, {"frame": 16, "text": "two", "frames": 5}]
    assert "WALKTHROUGH.md missing" in wt.check_files(tmp_path)
    (tmp_path / "WALKTHROUGH.md").write_text("# w\n![x](images/walkthrough/a.png)\n")
    assert any("a.png" in p for p in wt.check_files(tmp_path))
    (tmp_path / "images/walkthrough").mkdir(parents=True)
    (tmp_path / "images/walkthrough/a.png").write_bytes(b"x")
    assert wt.check_files(tmp_path) == []
