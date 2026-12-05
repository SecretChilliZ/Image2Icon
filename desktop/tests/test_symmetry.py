import numpy as np
import pytest
from scipy.spatial import cKDTree

from image2icon import contour, fit, harness, svg, symmetry
from image2icon.types import Record
from test_fit import aa_mask


def arch(d, s):  # symmetric about x = 100
    d.polygon([(100 * s, 20 * s), (170 * s, 170 * s), (130 * s, 170 * s), (100 * s, 90 * s),
               (70 * s, 170 * s), (30 * s, 170 * s)], fill=255)


def test_find_axis_on_symmetric_shape():
    axis, c, iou = symmetry.find_axis(aa_mask(arch))
    assert axis == "x" and abs(c - 100) < 0.15 and iou > 0.99


def test_symmetric_fit_is_exactly_mirrored():
    field = aa_mask(arch)
    ax = symmetry.find_axis(field)
    field = (field + symmetry.mirror_field(field, ax[0], ax[1])) / 2
    segs = symmetry.fit_loops(contour.loops(field), ax, 0.5, Record())[0]
    pts = np.concatenate([fit.sample(s) for s in segs])
    mirrored = np.c_[2 * ax[1] - pts[:, 0], pts[:, 1]]
    assert cKDTree(pts).query(mirrored)[0].max() < 0.11  # sampling step is 0.1 px


@pytest.mark.skipif(not harness.have_rsvg(), reason="rsvg-convert not installed")
def test_semicircle_arcs_render_exactly():
    """Two arcs between antipodal points: rounding r must not bulge the circle (writer guard)."""
    c, r = np.array([64.0, 64.13]), 58.087
    a, b = c - [r, 0], c + [r, 0]
    from image2icon.types import Seg
    segs = [Seg("A", a, b, r=r + 0.004, large=1, sweep=1), Seg("A", b, a, r=r + 0.004, large=1, sweep=1)]
    doc = svg.document(f'<path d="{svg.path_d([segs])}"/>', 128, 128)
    alpha = harness.render(doc, 128, 128)[..., 3]
    pts = harness.edge_points(alpha)
    radii = np.hypot(*(pts - c).T)
    assert np.abs(radii - r).max() < 0.3  # unguarded writer bulges ~0.76 px
