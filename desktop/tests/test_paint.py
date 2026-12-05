import numpy as np

from image2icon import paint
from image2icon.types import Record


def grid(n=120):
    ys, xs = np.mgrid[0:n, 0:n] + 0.5
    return xs, ys, np.ones((n, n), bool)


def test_flat():
    xs, ys, mask = grid()
    rgb = np.broadcast_to([0.2, 0.4, 0.8], xs.shape + (3,)).copy()
    assert paint.fit_paint(rgb, mask, Record()).kind == "flat"


def test_horizontal_linear_recovered_and_snapped():
    xs, ys, mask = grid()
    t = (xs / 120)[..., None]
    rgb = (1 - t) * np.array([0.9, 0.2, 0.1]) + t * np.array([0.1, 0.3, 0.9])
    p = paint.fit_paint(rgb, mask, Record())
    assert p.kind == "linear" and p.rms < 0.01
    d = p.p2 - p.p1
    assert abs(d[1]) < 1e-6 * abs(d[0])  # snapped to exactly horizontal


def test_linear_plus_radial():
    xs, ys, mask = grid()
    t = (ys / 120)[..., None]
    base = (1 - t) * np.array([0.1, 0.6, 0.3]) + t * np.array([0.2, 0.3, 0.9])
    f = paint._falloff(np.hypot(xs - 40, ys - 50) / 45)[..., None] * 0.8
    rgb = base * (1 - f) + np.array([1.0, 0.4, 0.2]) * f
    p = paint.fit_paint(rgb, mask, Record())
    assert p.kind == "linear+radial" and p.rms < 0.03
    assert np.hypot(*(p.centre - [40, 50])) < 12


def test_thin_region_gets_its_colour_not_black():
    alpha = np.zeros((60, 60))
    alpha[30:33, 5:55] = 1.0  # 3 px stroke: no pixel is 1.5 px inside
    rgb = np.broadcast_to([0.3, 0.9, 0.5], (60, 60, 3)).copy()
    p = paint.fit_paint(rgb, paint.inner_mask(alpha), Record())
    assert p.kind == "flat" and np.allclose(p.colour, [0.3, 0.9, 0.5])
