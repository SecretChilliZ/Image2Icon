import re
import sqlite3
from pathlib import Path

import pytest
from PIL import Image, ImageDraw

from image2icon.cli import main
from image2icon.project import Project, StageError
from image2icon.providers import ProviderUnavailable
from image2icon.providers.base import EnhanceProvider, Tags
from image2icon.stages import enhance, package, prepare, variants


@pytest.fixture
def src(tmp_path) -> Path:
    im = Image.new("RGB", (200, 120), (255, 255, 255))
    ImageDraw.Draw(im).ellipse((60, 20, 140, 100), fill=(20, 20, 20))
    p = tmp_path / "logo.png"
    im.save(p)
    return p


def test_prepare_removes_bg_and_squares(tmp_path, src):
    proj = Project(tmp_path / "p")
    out = prepare.prepare(proj, src, remove_bg=True)
    img = Image.open(out)
    assert img.size == (1024, 1024)
    assert img.getpixel((2, 2))[3] == 0
    assert img.getpixel((512, 512))[3] == 255


def test_variants_require_min_size(tmp_path, src):
    proj = Project(tmp_path / "p")
    prepare.prepare(proj, src, remove_bg=True)
    Image.new("RGBA", (512, 512)).save(proj.path("prepared.png"))
    with pytest.raises(StageError):
        variants.build_variants(proj, mono=True)


def test_mono_variants_and_gate(tmp_path, src):
    proj = Project(tmp_path / "p")
    prepare.prepare(proj, src, remove_bg=True)
    enhance.enhance(proj, None)
    variants.build_variants(proj, mono=True, border=8)
    assert Image.open(proj.path("variant_light.png")).getpixel((512, 512))[:3] == (0, 0, 0)
    assert Image.open(proj.path("variant_dark.png")).getpixel((512, 512))[:3] == (255, 255, 255)
    with pytest.raises(StageError):
        package.build_svg(proj)


def test_enhance_provider_failure_is_non_fatal(tmp_path, src):
    class Broken(EnhanceProvider):
        name = "broken"

        def edit(self, image, prompt, output):
            raise ProviderUnavailable("down")

    proj = Project(tmp_path / "p")
    prepare.prepare(proj, src)
    res = enhance.enhance(proj, Broken(), "make it blue")
    assert not res["edited"] and len(res["warnings"]) == 2
    assert proj.path("enhanced.png").exists()


def test_full_run_packs_all_sizes_and_themes(tmp_path, src, monkeypatch):
    monkeypatch.setenv("IMAGE2ICON_HOME", str(tmp_path / "home"))
    export = tmp_path / "out"
    export.mkdir()
    code = main(["run", str(src), "--project", str(tmp_path / "p"), "--remove-bg", "--yes", "--mono",
                 "--tags", "shape, test", "--export", str(export)])
    assert code == 0
    svg = (export / "logo" / "icon.svg").read_text()
    for size in (512, 256, 128, 64, 32, 16):
        assert f'id="i{size}"' in svg
    assert "prefers-color-scheme:dark" in svg
    assert "<title>logo</title>" in svg and "shape, test" in svg
    assert not re.search(r"<!--|<metadata", svg)
    assert (export / "logo" / "sizes" / "dark_16.png").exists()
    db = sqlite3.connect(tmp_path / "home" / "icons.db")
    assert db.execute("select count(*) from icons").fetchone()[0] == 1


def test_noisy_jpeg_background_is_removed(tmp_path):
    import random

    random.seed(0)
    im = Image.new("RGB", (200, 200))
    px = im.load()
    for x in range(200):
        for y in range(200):
            v = 200 + random.randint(-12, 12)
            px[x, y] = (v, v, v)
    ImageDraw.Draw(im).ellipse((50, 50, 150, 150), fill=(200, 30, 30))
    src = tmp_path / "noisy.jpg"
    im.save(src, quality=80)
    out = prepare.prepare(Project(tmp_path / "p"), src, remove_bg=True)
    assert Image.open(out).getpixel((3, 3))[3] == 0


def test_mono_keeps_interior_holes(tmp_path):
    im = Image.new("RGB", (300, 300), "white")
    d = ImageDraw.Draw(im)
    d.ellipse((30, 30, 270, 270), fill="#222")
    d.ellipse((110, 110, 190, 190), fill="white")
    src = tmp_path / "ring.png"
    im.save(src)
    proj = Project(tmp_path / "p")
    prepare.prepare(proj, src, remove_bg=True)
    enhance.enhance(proj, None)
    variants.build_variants(proj, mono=True)
    light = Image.open(proj.path("variant_light.png"))
    assert light.getpixel((512, 512))[3] == 0
    assert light.getpixel((512, 250))[3] == 255


def test_main_rejects_existing_export(tmp_path, src, monkeypatch):
    monkeypatch.setenv("IMAGE2ICON_HOME", str(tmp_path / "home"))
    args = ["run", str(src), "--project", str(tmp_path / "p"), "--yes", "--export", str(tmp_path)]
    (tmp_path / "logo").mkdir()
    assert main(args) == 2
