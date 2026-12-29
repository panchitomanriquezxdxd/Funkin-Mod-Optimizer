import io
import json
import os
import zipfile

import pytest
from PIL import Image, ImageDraw

from fnfopt import Optimizer, Options, ffmpeg
from fnfopt.textfiles import minify_json, minify_xml


def make_mod(root):
    os.makedirs(root / "images")
    os.makedirs(root / "data" / "test")
    img = Image.new("RGBA", (400, 300), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    for i in range(30):
        draw.ellipse((i * 9, i * 5, i * 9 + 90, i * 5 + 90), fill=(i * 8, 90, 255 - i * 8, 255))
    img.save(root / "images" / "BF.png", compress_level=1)
    (root / "images" / "BF.xml").write_text(
        '<?xml version="1.0" encoding="utf-8"?>\n<TextureAtlas imagePath="BF.png">\n'
        '  <!-- comentario -->\n  <SubTexture name="idle0000" x="0" y="0" width="90" height="90"/>\n'
        '</TextureAtlas>\n', encoding="utf-8")
    (root / "data" / "test" / "test.json").write_text(
        json.dumps({"song": {"song": "a  b \" c", "bpm": 150.5, "notes": [[1, 2]] * 50}}, indent=4))
    (root / "pack.json").write_text('{ "name": "x" }')
    (root / "Thumbs.db").write_bytes(b"x" * 10)
    (root / "images" / "roto.png").write_bytes(b"no soy un png")


def snapshot(root):
    return {p.relative_to(root).as_posix(): p.read_bytes() for p in root.rglob("*") if p.is_file()}


@pytest.mark.parametrize("profile", ["seguro", "equilibrado", "agresivo"])
def test_folder(tmp_path, profile):
    mod = tmp_path / "mod"
    make_mod(mod)
    before = snapshot(mod)
    report = Optimizer(Options(profile=profile)).run(str(mod))
    assert snapshot(mod) == before, "el original no debe cambiar"
    out = tmp_path / "mod_optimizado"
    assert report.output == str(out)
    assert report.after < report.before
    assert "Psych" in report.engine
    assert not (out / "Thumbs.db").exists()
    assert (out / "images" / "roto.png").read_bytes() == b"no soy un png"
    assert any("roto.png" in e for e in report.errors)
    with Image.open(out / "images" / "BF.png") as new, Image.open(mod / "images" / "BF.png") as old:
        assert new.size == old.size
        if profile == "seguro":
            assert new.convert("RGBA").tobytes() == old.convert("RGBA").tobytes()
    a = json.loads((out / "data" / "test" / "test.json").read_text())
    assert a == json.loads((mod / "data" / "test" / "test.json").read_text())


def test_zip_and_no_overwrite(tmp_path):
    mod = tmp_path / "mod"
    make_mod(mod)
    src = tmp_path / "m.zip"
    with zipfile.ZipFile(src, "w") as z:
        for name, data in snapshot(mod).items():
            z.writestr(name, data)
    first = Optimizer().run(str(src)).output
    second = Optimizer().run(str(src)).output
    assert first != second
    with zipfile.ZipFile(first) as z:
        assert "images/BF.png" in z.namelist()


def test_zip_slip_rejected(tmp_path):
    src = tmp_path / "bad.zip"
    with zipfile.ZipFile(src, "w") as z:
        z.writestr("../escape.txt", "x")
    with pytest.raises(ValueError):
        Optimizer().run(str(src))
    assert not (tmp_path / "escape.txt").exists()


def test_output_inside_source_rejected(tmp_path):
    with pytest.raises(ValueError):
        Optimizer().run(str(tmp_path), str(tmp_path / "out"))


def test_minifiers_leave_invalid_input():
    assert minify_json(b"{ // nope\n}") == b"{ // nope\n}"
    assert minify_xml(b"<a> <b> </a>") == b"<a> <b> </a>"
    assert minify_json(b'{ "a": "  x  " }') == b'{"a":"  x  "}'


@pytest.mark.skipif(not ffmpeg.has_encoder("libvorbis"), reason="sin ffmpeg")
def test_audio_and_video(tmp_path):
    mod = tmp_path / "mod"
    os.makedirs(mod)
    ffmpeg.run(["-f", "lavfi", "-i", "anoisesrc=d=3:a=0.2", "-ac", "2", "-c:a", "libvorbis",
                "-q:a", "9", str(mod / "Inst.ogg")])
    ffmpeg.run(["-f", "lavfi", "-i", "testsrc=d=2:s=320x240", "-c:v", "libx264", "-qp", "0",
                "-pix_fmt", "yuv420p", str(mod / "v.mp4")])
    report = Optimizer().run(str(mod))
    assert not report.errors
    for name in ("Inst.ogg", "v.mp4"):
        assert os.path.getsize(os.path.join(report.output, name)) < os.path.getsize(mod / name)
