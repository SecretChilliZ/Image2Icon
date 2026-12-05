import numpy as np
from PIL import Image, ImageDraw

from image2icon import contour, fit


def aa_mask(draw_fn, size=200, ss=8):
    """Anti-aliased alpha (0..1) of a shape drawn at `ss`x supersampling."""
    big = Image.new("L", (size * ss, size * ss), 0)
    draw_fn(ImageDraw.Draw(big), ss)
    return np.array(big.resize((size, size), Image.BOX)) / 255


def kinds(segs):
    return sorted(s.kind for s in segs)


def test_square_is_four_lines():
    segs = fit.fit_loop(contour.loops(aa_mask(lambda d, s: d.rectangle([40 * s, 50 * s, 160 * s - 1, 150 * s - 1], fill=255)))[0])
    assert kinds(segs) == ["L"] * 4


def test_circle_is_two_arcs():
    segs = fit.fit_loop(contour.loops(aa_mask(lambda d, s: d.ellipse([30 * s, 30 * s, 170 * s, 170 * s], fill=255)))[0])
    assert kinds(segs) == ["A", "A"]
    assert all(abs(seg.r - 70) < 0.5 for seg in segs)


def test_rounded_rect_is_simple_and_smooth():
    alpha = aa_mask(lambda d, s: d.rounded_rectangle([20 * s, 30 * s, 180 * s, 170 * s], radius=30 * s, fill=255))
    segs = fit.fit_loop(contour.loops(alpha)[0])
    assert len(segs) <= 10 and kinds(segs).count("L") >= 4
    # every join is smooth: no corners in a rounded rectangle
    for a, b in zip(segs, segs[1:] + segs[:1]):
        ta = fit._seg_tangents(a)[1] if a.kind != "C" else fit._unit(a.c2 - a.p1)
        tb = fit._seg_tangents(b)[0] if b.kind != "C" else fit._unit(b.c1 - b.p0)
        assert np.dot(-ta, tb) > np.cos(np.radians(6))


def test_corners_found_on_triangle():
    alpha = aa_mask(lambda d, s: d.polygon([(100 * s, 20 * s), (180 * s, 170 * s), (20 * s, 170 * s)], fill=255))
    pts = fit.resample(contour.loops(alpha)[0])
    assert len(fit.corners(pts)) == 3
