import numpy as np
import pytest
from PIL import Image, ImageDraw
from scipy import ndimage

from image2icon import finish, harness, iconset, title
from image2icon.colour import srgb_to_oklab
from image2icon.types import Record

from test_title import lockup


def painting(s=300, seed=0):
    """Smooth but strongly varying full-bleed colour (paint-like, so JPEG embedding stays faithful): no
    background anywhere along its border."""
    rng = np.random.default_rng(seed)
    a = ndimage.gaussian_filter(rng.random((s, s, 3)), (12, 12, 0))
    return (a - a.min((0, 1))) / np.ptp(a, (0, 1))


def test_sharpen_adds_clarity_without_halos():
    blocks = np.kron(np.random.default_rng(1).random((15, 15, 3)), np.ones((20, 20, 1)))  # hard edges
    img = finish.downscale(blocks, 64)  # softened by the downscale
    out = finish.sharpen(img, 64)
    lum, l2 = srgb_to_oklab(img)[..., 0], srgb_to_oklab(out)[..., 0]
    lo, hi = ndimage.minimum_filter(lum, 3), ndimage.maximum_filter(lum, 3)
    assert (l2 >= lo - 2e-3).all() and (l2 <= hi + 2e-3).all()  # never beyond the neighbourhood: no halos
    assert finish.acutance(out) > 1.03 * finish.acutance(img)  # real art measures +10-28%


def outlined_title():
    """Two-colour letters (light fill, dark outline) with a soft shadow, the regions found from the data."""
    t = lockup()
    b = title.body(t)
    rim = b & ~ndimage.binary_erosion(b, iterations=3)
    t[rim, :3] = [0.12, 0.1, 0.1]
    return t


needs_rsvg = pytest.mark.skipif(not harness.have_rsvg(), reason="rsvg-convert not installed")


@needs_rsvg
def test_vectorise_finds_regions_and_draws_shadow_as_filter():
    rec = Record()
    t = outlined_title()
    v = title.vectorise(t, title.shadow_model(t, title.body(t)), rec)
    assert next(e for e in rec.entries if "colour region" in e["decision"])["decision"].startswith("2 ")
    assert "<filter" in v["defs"] and v["score"]["iou"] > 0.9


@needs_rsvg
def test_icon_set_exports_png_ico_svg(tmp_path):
    Image.fromarray((painting() * 255).astype(np.uint8)).save(tmp_path / "art.png")
    Image.fromarray((np.clip(outlined_title(), 0, 1) * 255).astype(np.uint8), "RGBA").save(tmp_path / "title.png")
    s = iconset.run([tmp_path / "art.png"], tmp_path / "title.png", tmp_path / "out", rec=Record())
    icon = s["icons"][0]
    ico = Image.open(icon["files"]["ico"]["art"])
    assert {(16, 16), (32, 32), (256, 256)} <= set(ico.ico.sizes())
    for v in ("plain", icon["recommended"]):
        doc = open(icon["files"][v]["svg"]).read()
        assert "<image" in doc and (v == "plain" or "<path" in doc)
    if icon["recommended"] != "plain":
        v = icon["recommended"]
        size = max(icon["files"][v]["pngs"])
        r = harness.render(open(icon["files"][v]["svg"]).read(), size, size)[..., :3] / 255
        p = np.asarray(Image.open(icon["files"][v]["pngs"][size])) / 255
        assert np.linalg.norm(srgb_to_oklab(r) - srgb_to_oklab(p), axis=-1).mean() < 0.06  # same picture


def test_title_lines_spec():
    assert iconset._parse_lines("2-3") == ("single", [2, 3])
    assert iconset._parse_lines("1|2-3") == ("split", [[1], [2, 3]])


def wordmark(colour, glow=None):
    """Plain letters on transparency, optionally with a soft coloured glow: titles unlike the test logo."""
    b = np.zeros((120, 400), bool)
    for x in range(20, 380, 70):
        b[30:90, x:x + 45] = True
        b[45:75, x + 15:x + 30] = False
    a = ndimage.gaussian_filter(b.astype(float), 0.7)
    rgb = np.broadcast_to(np.array(colour, float), b.shape + (3,)).copy()
    if glow is not None:
        g = 0.6 * ndimage.gaussian_filter(ndimage.binary_dilation(b, iterations=4).astype(float), 3)
        rgb = (rgb * a[..., None] + np.array(glow) * (g * (1 - a))[..., None]) / np.maximum(a + g * (1 - a), 1e-6)[..., None]
        a = a + g * (1 - a)
    return np.dstack([rgb, a])


@pytest.mark.parametrize("colour,glow", [((0.0, 0.0, 0.0), None), ((1.0, 1.0, 1.0), None), ((0.95, 0.9, 0.8), (0.2, 0.5, 1.0))])
def test_any_kind_of_title_runs(tmp_path, colour, glow):
    """Black, white and glowing wordmarks all make icon sets: letters are found from the data, never from a
    fixed lightness."""
    t = wordmark(colour, glow)
    assert title.body(t).sum() > 0.8 * (t[..., 3] > 0.97).sum() * (0.5 if glow else 1)
    Image.fromarray((painting() * 255).astype(np.uint8)).save(tmp_path / "art.png")
    Image.fromarray((np.clip(t, 0, 1) * 255).astype(np.uint8), "RGBA").save(tmp_path / "title.png")
    s = iconset.run([tmp_path / "art.png"], tmp_path / "title.png", tmp_path / "out", vector=harness.have_rsvg(),
                    rec=Record())
    assert s["icons"][0]["verdict"] is not None


def test_a_stated_title_position_is_followed_and_recommended(tmp_path):
    """A busy lower half on a smooth ground: a title forced to the bottom fails the checks, but a stated position
    is the caller's decision, so it is recommended with the concerns reported."""
    art = np.full((256, 256, 3), 90, np.uint8)
    art[128:] = np.random.default_rng(3).integers(0, 256, (128, 256, 3), np.uint8)
    Image.fromarray(art).save(tmp_path / "art.png")
    t = Image.new("RGB", (400, 140), (0, 255, 0))
    ImageDraw.Draw(t).rectangle((30, 30, 370, 110), fill=(250, 250, 250), outline=(20, 20, 20), width=8)
    t.save(tmp_path / "title.png")
    got = iconset.run([tmp_path / "art.png"], tmp_path / "title.png", tmp_path / "out", title_pos="bottom", vector=False)
    icon = got["icons"][0]
    assert not icon["verdict"]["appropriate"] and icon["recommended"] == "titled" and icon["recomposition"] is None
    assert icon["verdict"]["at"][1] >= 0.3 and any("as asked" in m for m in got["messages"])
