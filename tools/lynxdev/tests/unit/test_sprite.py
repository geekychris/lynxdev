import pytest

from lynxdev import sprite
from lynxdev.sprite import SpriteError


def test_encode_exact_bytes():
    g = [[1, 0], [0, 1]]
    # row = length byte (packed bytes + pad + 1), packed MSB first, pad 0; final 0
    assert sprite.encode(g, 1) == bytes([3, 0x80, 0, 3, 0x40, 0, 0])
    assert sprite.encode([[1, 2], [3, 0]], 2) == bytes([3, 0x60, 0, 3, 0xC0, 0, 0])
    assert sprite.encode([[1, 2], [3, 15]], 4) == bytes([3, 0x12, 0, 3, 0x3F, 0, 0])
    with pytest.raises(SpriteError):
        sprite.encode([[2]], 1)
    with pytest.raises(SpriteError):
        sprite.encode([[1] * 600], 4)


def test_text_art_parsing():
    frames = sprite._parse_text("# c\n.1\n2 A\n\nF\n")
    assert len(frames) == 2
    assert frames[0][0] == [0, 1, 0]            # padded to the widest row
    assert frames[0][1] == [2, 0, 10]
    assert frames[1] == [[15]]
    with pytest.raises(SpriteError):
        sprite._parse_text("1Z")


def test_gbr_rgb_roundtrip():
    assert len(sprite.DEFAULT_GBR) == 16
    for v in range(4096):
        assert sprite.rgb_to_gbr(*sprite.gbr_to_rgb(v)) == v


def test_convert_text_and_png(tmp_path):
    from PIL import Image
    t = tmp_path / "ship.txt"
    t.write_text("1.\n.2\n")
    out = tmp_path / "o" / "ship.c"
    r = sprite.convert(t, out)
    h = out.with_suffix(".h").read_text()
    assert "#define SHIP_W 2" in h and "#define SHIP_H 2" in h and "#define SHIP_BPP 2" in h
    assert "ship_data[" in out.read_text()
    assert r["frames"] == 1

    t2 = tmp_path / "anim.txt"
    t2.write_text("1\n\n1\n")
    sprite.convert(t2, tmp_path / "anim.c")
    assert "#define ANIM_FRAMES 2" in (tmp_path / "anim.h").read_text()
    assert "anim_frames[2]" in (tmp_path / "anim.h").read_text()

    png = tmp_path / "s.png"
    im = Image.new("RGBA", (4, 2), (0, 0, 0, 0))
    im.putpixel((0, 0), (255, 255, 255, 255))
    im.putpixel((2, 1), (255, 255, 255, 255))
    im.save(png)
    r = sprite.convert(png, tmp_path / "p.c", palette="image")
    assert "p_palette[16]" in (tmp_path / "p.h").read_text()
    assert r["w"] == 4 and r["h_px"] == 2
    r = sprite.convert(png, tmp_path / "f.c", frames="2x2")
    assert r["frames"] == 2

    many = Image.new("RGBA", (16, 1), (0, 0, 0, 255))
    for i in range(16):
        many.putpixel((i, 0), (i * 17, 0, 0, 255))
    many.save(tmp_path / "m.png")
    with pytest.raises(SpriteError):
        sprite.convert(tmp_path / "m.png", tmp_path / "m.c", palette="image")
