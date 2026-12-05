import numpy as np
from PIL import Image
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


def test_vectorise_finds_regions_and_draws_shadow_as_filter():
    rec = Record()
    t = outlined_title()
    v = title.vectorise(t, title.shadow_model(t, title.body(t)), rec)
    assert next(e for e in rec.entries if "colour region" in e["decision"])["decision"].startswith("2 ")
    assert "<filter" in v["defs"] and v["score"]["iou"] > 0.9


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
