import numpy as np
from PIL import Image, ImageDraw

from image2icon import compose
from image2icon.types import Record

GREEN = (20, 250, 10)


def test_chroma_wordmark_is_one_piece_with_holes_and_no_green():
    """Three separate 'letters' on a green screen with a dark soft shadow: one cutout, counters are holes,
    no green left in the opaque colour."""
    im = Image.new("RGB", (600, 200), GREEN)
    d = ImageDraw.Draw(im)
    for x in (60, 250, 440):
        d.rectangle([x + 6, 56, x + 106, 156], fill=(10, 60, 5))  # shadow: dark green = black over the screen
        d.rectangle([x, 50, x + 100, 150], fill=(200, 150, 60))
        d.rectangle([x + 35, 85, x + 65, 115], fill=GREEN)  # counter
    rgb = np.asarray(im) / 255
    rgba = compose.cutout(rgb, Record())
    a = rgba[..., 3]
    assert rgba.shape[1] > 450  # all three letters, not the largest only
    solid = a > 0.9
    rgb_s = rgba[..., :3][solid]
    assert (rgb_s[:, 1] <= np.maximum(rgb_s[:, 0], rgb_s[:, 2]) + 1e-6).all()  # despilled
    counter = a[40:60, 40:60]  # inside the first letter's counter (the cutout starts at the letter's corner)
    assert counter.max() < 0.05


def noise_art(h, w, seed=0):
    rng = np.random.default_rng(seed)
    return np.clip(np.cumsum(rng.normal(0, 0.05, (h, w, 3)), 1) % 1.0, 0, 1)


def test_art_boxes_framed_diptych_painting_and_sheet():
    dip = np.full((300, 520, 3), [0.15, 0.1, 0.12])
    dip[8:292, 10:255] = noise_art(284, 245, 1)
    dip[8:292, 265:510] = noise_art(284, 245, 2)
    boxes = compose.art_boxes(dip, Record())
    assert len(boxes) == 2 and boxes[0][2] <= 255 and boxes[1][0] >= 265
    assert compose.art_boxes(noise_art(200, 200), Record()) == [(0, 0, 200, 200)]
    sheet = np.ones((200, 400, 3))
    sheet[60:140, 60:140] = 0
    sheet[60:140, 260:340] = 0
    assert compose.art_boxes(sheet, Record()) is None


def test_title_avoids_the_subject():
    s = 256
    yy, xx = np.mgrid[0:s, 0:s] / s
    art = np.dstack([0.3 + 0.2 * yy, 0.2 + 0 * yy, 0.4 - 0.2 * yy])
    rng = np.random.default_rng(3)
    art[30:110, 80:176] = rng.random((80, 96, 3))  # busy subject near the top
    title = np.zeros((40, 120, 4))
    title[..., :3], title[5:35, 5:115, 3] = 0.9, 1.0
    rec = Record()
    _, verdict = compose.place(art, title, rec)
    e = rec.entries[-1]
    assert verdict["appropriate"], verdict
    (x, y), tw = e["at"], e["width"]
    th = tw * 40 / 120
    assert y >= 110 / s or y + th <= 30 / s or x >= 176 / s or x + tw <= 80 / s  # clear of the busy block


def test_unavoidable_subject_gives_composite_and_reason():
    """A busy figure running the full height down the middle: no centred, legible title misses it. A composite
    is still made, judged not appropriate, with a reason."""
    s = 256
    art = np.full((s, s, 3), 0.3)
    art[:, 64:192] = np.random.default_rng(4).random((s, 128, 3))
    title = np.zeros((40, 120, 4))
    title[..., :3], title[5:35, 5:115, 3] = 0.9, 1.0
    rec = Record()
    out, verdict = compose.place(art, title, rec)
    assert out.shape == art.shape and not np.allclose(out, art)
    assert not verdict["appropriate"] and verdict["why"], verdict
    assert verdict["recommend"] == "plain"
    assert not any(tr["pass"] for tr in rec.entries[-1]["trials"])  # flagged only when no candidate passes


def test_smooth_subject_in_a_rare_colour_counts_as_focus():
    """A small flat yellow disc on a textured blue scene has no structure inside, but its colour is rare: its
    uniqueness is far above the scene's, and the focus map gives it a larger share with the cue than without."""
    from image2icon.colour import srgb_to_oklab
    s = 128
    yy, xx = np.mgrid[0:s, 0:s] / s - 0.5
    rng = np.random.default_rng(1)
    art = np.dstack([0.15 + 0.1 * rng.random((s, s)), 0.25 + 0.1 * rng.random((s, s)), 0.5 + 0.1 * rng.random((s, s))])
    disc = np.hypot(xx, yy) < 0.15
    art[disc] = (0.95, 0.75, 0.2)
    u = compose.uniqueness(srgb_to_oklab(art))
    assert u[disc].mean() > 5 * u[~disc].mean()
    share = {c: compose.saliency(art, s, colour=c)[disc].sum() for c in (True, False)}
    assert share[True] > share[False], share
