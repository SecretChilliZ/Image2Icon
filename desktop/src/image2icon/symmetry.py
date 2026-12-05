"""Mirror symmetry: find a vertical or horizontal axis in a field, fit half of each loop and mirror it.

Coordinates are pixel-edge (pixel i spans [i, i+1]); an axis "x" at c is the line x = c.
"""
from __future__ import annotations

import numpy as np
from scipy import ndimage

from . import fit
from .types import Record, Seg


def mirror_field(field: np.ndarray, axis: str, c: float) -> np.ndarray:
    """field reflected about x = c (axis "x") or y = c (axis "y"), linear interpolation."""
    f = field if axis == "x" else field.T
    w = f.shape[1]
    m = ndimage.shift(f[:, ::-1], (0, 2 * c - w), order=1, mode="constant")  # f[:, ::-1] mirrors about w/2
    return m if axis == "x" else m.T


def _soft_iou(a, b) -> float:
    return float(np.minimum(a, b).sum() / max(np.maximum(a, b).sum(), 1e-9))


def find_axis(field: np.ndarray, min_iou: float = 0.985, search: float = 3.0):
    """Best mirror axis ("x" or "y", c, iou) near the field's centroid, or None if below min_iou."""
    best = None
    k = min(1.0, 256 / max(field.shape))
    small = ndimage.zoom(field, k, order=1) if k < 1 else field
    for axis in ("x", "y"):
        weights = small.sum(0 if axis == "x" else 1)
        centre = float((weights * (np.arange(len(weights)) + 0.5)).sum() / max(weights.sum(), 1e-9))
        coarse = max(np.arange(centre - search * k, centre + search * k + 1e-9, 0.05),
                     key=lambda c: _soft_iou(small, mirror_field(small, axis, c)))
        c0 = coarse / k
        fine = max(np.arange(c0 - 0.3, c0 + 0.3 + 1e-9, 0.05),
                   key=lambda c: _soft_iou(field, mirror_field(field, axis, c)))
        iou = _soft_iou(field, mirror_field(field, axis, fine))
        if best is None or iou > best[2]:
            best = (axis, float(fine), iou)
    return best if best[2] >= min_iou else None


def mirror_seg(s: Seg, axis: str, c: float) -> Seg:
    """Mirror a segment and reverse its direction, so a mirrored half continues the loop."""
    def f(p):
        return np.array([2 * c - p[0], p[1]]) if axis == "x" else np.array([p[0], 2 * c - p[1]])
    if s.kind == "L":
        return Seg("L", f(s.p1), f(s.p0))
    if s.kind == "A":  # mirroring and reversing each flip the sweep, so it stays
        return Seg("A", f(s.p1), f(s.p0), r=s.r, large=s.large, sweep=s.sweep)
    return Seg("C", f(s.p1), f(s.p0), c1=f(s.c2), c2=f(s.c1))


def fit_symmetric_loop(loop: np.ndarray, axis: str, c: float, tol: float):
    """Fit a loop that crosses the axis exactly twice: fit the negative-side half, mirror it. None otherwise."""
    pts = fit.resample(loop)
    n = len(pts)
    ax = 0 if axis == "x" else 1
    s = pts[:, ax] - c
    cross = [i for i in range(n) if s[i] == 0 or s[i] * s[(i + 1) % n] < 0]
    if len(cross) != 2:
        return None

    def crossing(i):
        j = (i + 1) % n
        t = s[i] / (s[i] - s[j]) if s[i] != s[j] else 0.0
        p = pts[i] + t * (pts[j] - pts[i])
        p[ax] = c
        return p

    i, j = cross
    middle = s[(i + 1 + ((j - i) % n) // 2) % n]
    start, end = (i, j) if middle < 0 else (j, i)
    idx = np.arange(start + 1, start + 1 + (end - start) % n) % n
    half = np.vstack([crossing(start), pts[idx], crossing(end)])

    bend = fit.turning(pts, max(1, round(4 / fit.STEP)))
    t_in = np.array([-1.0, 0.0]) if axis == "x" else np.array([0.0, -1.0])  # into the negative side
    smooth_start, smooth_end = bend[start] <= 30, bend[end] <= 30
    pos = {int(k): p + 1 for p, k in enumerate(idx)}
    cuts = [0] + sorted(pos[k] for k in fit.corners(pts) if k in pos and 0 < pos[k] < len(half) - 1) \
        + [len(half) - 1]
    segs: list[Seg] = []
    for a, b in zip(cuts, cuts[1:]):
        ta = t_in if (a == 0 and smooth_start) else None
        tb = t_in if (b == len(half) - 1 and smooth_end) else None
        segs += fit.fit_open(half[a:b + 1], tol, ta, tb)
    segs = fit.merge_lines(segs, tol, closed=False)
    full = fit.merge_lines(segs + [mirror_seg(q, axis, c) for q in reversed(segs)], tol)
    return full, pts


def fit_loops(loops: list[np.ndarray], axis_info, tol: float, rec: Record) -> list[list[Seg]]:
    """Fit all loops, exploiting a mirror axis when given: crossing loops by half-and-mirror, mirrored pairs
    by fitting one and mirroring it. Anything else is fitted plainly (logged)."""
    if axis_info is None:
        return [fit.fit_loop(lp, tol, rec) for lp in loops]
    axis, c = axis_info[0], axis_info[1]
    ax = 0 if axis == "x" else 1
    out: list[list[Seg] | None] = [None] * len(loops)
    cents = [lp.mean(0) for lp in loops]
    for k, lp in enumerate(loops):
        if out[k] is not None:
            continue
        ok, stats = mirror_match(lp, lp, axis, c, tol)
        res = fit_symmetric_loop(lp, axis, c, tol) if ok else None
        if res is not None:
            segs, pts = res
            reg = fit.regularise(segs, tol)
            out[k] = reg if fit.loop_error(pts, reg) <= 1.5 * tol else segs
            rec.note("symmetry", "loop mirrored", loop=k, **stats)
            continue
        target = cents[k].copy()
        target[ax] = 2 * c - target[ax]
        partner = next((m for m in range(len(loops)) if m != k and out[m] is None
                        and np.hypot(*(cents[m] - target)) < 2.0
                        and mirror_match(lp, loops[m], axis, c, tol)[0]), None)
        segs = fit.fit_loop(lp, tol, rec)
        out[k] = segs
        if partner is not None:
            out[partner] = [mirror_seg(q, axis, c) for q in reversed(segs)]
            rec.note("symmetry", "loop pair mirrored", loops=[k, partner])
        else:
            rec.note("symmetry", "loop fitted without symmetry", loop=k, **stats)
    return out


def mirror_match(a: np.ndarray, b: np.ndarray, axis: str, c: float, tol: float):
    """Does loop b mirror loop a? Mean distance <= tol and 95th percentile <= 2 tol (max is logged)."""
    from scipy.spatial import cKDTree
    pa, pb = fit.resample(a), fit.resample(b)
    m = pa.copy()
    ax = 0 if axis == "x" else 1
    m[:, ax] = 2 * c - m[:, ax]
    d = cKDTree(pb).query(m)[0]
    stats = {"mirror_mean": round(float(d.mean()), 3), "mirror_p95": round(float(np.percentile(d, 95)), 3),
             "mirror_max": round(float(d.max()), 3)}
    return bool(d.mean() <= tol and np.percentile(d, 95) <= 2 * tol), stats
