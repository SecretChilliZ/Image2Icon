"""Corners and primitive-first fitting: per span try line -> circular arc -> cubic; simplest within tol wins."""
from __future__ import annotations

import numpy as np
from scipy.optimize import least_squares

from .types import Seg

STEP = 0.5  # resampling step along loops, px


def _unit(v):
    n = float(np.hypot(*v))
    return v / n if n > 1e-12 else v


def resample(loop: np.ndarray, step: float = STEP) -> np.ndarray:
    """Evenly spaced points along a closed loop (last point not repeated)."""
    closed = np.vstack([loop, loop[:1]])
    s = np.concatenate([[0], np.cumsum(np.hypot(*np.diff(closed, axis=0).T))])
    t = np.linspace(0, s[-1], max(8, int(round(s[-1] / step))), endpoint=False)
    return np.c_[np.interp(t, s, closed[:, 0]), np.interp(t, s, closed[:, 1])]


def turning(pts: np.ndarray, k: int) -> np.ndarray:
    """Turning angle (degrees) at each point between chords k samples back and k samples ahead (cyclic)."""
    v1 = pts - np.roll(pts, k, axis=0)
    v2 = np.roll(pts, -k, axis=0) - pts
    cos = (v1 * v2).sum(1) / (np.linalg.norm(v1, axis=1) * np.linalg.norm(v2, axis=1) + 1e-12)
    return np.degrees(np.arccos(np.clip(cos, -1, 1)))


def corners(pts: np.ndarray, step: float = STEP, angle: float = 30.0, fine: float = 25.0,
            nms: float = 3.0) -> list[int]:
    """Indices of corners: local maxima of the 4px turning angle above `angle`, confirmed at 2px."""
    n = len(pts)
    k2, k4, w = max(1, round(2 / step)), max(1, round(4 / step)), max(1, round(nms / step))
    if n < 2 * k4 + 2:
        return []
    t2, t4 = turning(pts, k2), turning(pts, k4)
    out: list[int] = []
    for i in np.where((t4 > angle) & (t2 > fine))[0]:
        if t4[i] >= t4[np.arange(i - w, i + w + 1) % n].max() and \
                all(min(abs(i - j), n - abs(i - j)) > w for j in out):
            out.append(int(i))
    return sorted(out)


def _line_err(pts) -> float:
    d = pts[-1] - pts[0]
    length = float(np.hypot(*d))
    if length < 1e-9:
        return np.inf
    rel = pts - pts[0]
    return float(np.abs(d[0] * rel[:, 1] - d[1] * rel[:, 0]).max() / length)


def fit_arc(pts, max_ratio: float = 50.0, min_sweep: float = 8.0):
    """Circular arc through both endpoints (1 DOF: centre on the chord bisector). Returns (Seg, max err)."""
    p0, p1 = pts[0], pts[-1]
    d = p1 - p0
    length = float(np.hypot(*d))
    if length < 1e-6 or len(pts) < 5:
        return None, np.inf
    mid, nrm = (p0 + p1) / 2, np.array([-d[1], d[0]]) / length
    x, y = pts[:, 0], pts[:, 1]
    (cx, cy, _), *_ = np.linalg.lstsq(np.c_[2 * x, 2 * y, np.ones(len(x))], x * x + y * y, rcond=None)
    h0 = float(np.dot(np.array([cx, cy]) - mid, nrm))  # algebraic (Kasa) seed, projected on the bisector

    def res(h):
        return np.hypot(*(pts - (mid + h[0] * nrm)).T) - np.hypot(length / 2, h[0])

    h = float(least_squares(res, [h0]).x[0])
    c, r = mid + h * nrm, float(np.hypot(length / 2, h))
    if r > max_ratio * length:
        return None, np.inf
    ang = np.unwrap(np.arctan2(pts[:, 1] - c[1], pts[:, 0] - c[0]))
    sweep = ang[-1] - ang[0]
    if abs(np.degrees(sweep)) < min_sweep or np.any(np.diff(ang) * np.sign(sweep) < -0.02):
        return None, np.inf  # too flat to be worth an arc, or points do not progress along it
    seg = Seg("A", p0, p1, r=r, large=int(abs(sweep) > np.pi), sweep=int(sweep > 0))
    seg.c1 = c  # centre, used for end tangents
    return seg, float(np.abs(res([h])).max())


def _seg_tangents(seg: Seg):
    """Direction leaving p0, and direction leaving p1 backwards, for lines and arcs."""
    if seg.kind == "L":
        t = _unit(seg.p1 - seg.p0)
        return t, -t
    sg = 1 if seg.sweep else -1
    perp = lambda v: _unit(np.array([-v[1], v[0]]))  # direction of increasing angle (y down)
    return sg * perp(seg.p0 - seg.c1), -sg * perp(seg.p1 - seg.c1)


_COS_G1 = np.cos(np.radians(4.0))


def _g1_ok(seg: Seg, t0, t1) -> bool:
    a, b = _seg_tangents(seg)
    return (t0 is None or np.dot(a, t0) >= _COS_G1) and (t1 is None or np.dot(b, t1) >= _COS_G1)


def _bez(c, t):
    t = t[:, None]
    mt = 1 - t
    return mt ** 3 * c[0] + 3 * mt ** 2 * t * c[1] + 3 * mt * t ** 2 * c[2] + t ** 3 * c[3]


def _solve_cubic(pts, u, t0, t1):
    """Schneider: least-squares handle lengths along fixed end tangents."""
    p0, p3 = pts[0], pts[-1]
    b0, b1, b2, b3 = (1 - u) ** 3, 3 * (1 - u) ** 2 * u, 3 * (1 - u) * u ** 2, u ** 3
    a1v, a2v = b1[:, None] * t0, b2[:, None] * t1
    cmat = np.array([[(a1v * a1v).sum(), (a1v * a2v).sum()], [(a1v * a2v).sum(), (a2v * a2v).sum()]])
    rest = pts - (b0 + b1)[:, None] * p0 - (b2 + b3)[:, None] * p3
    rhs = np.array([(a1v * rest).sum(), (a2v * rest).sum()])
    seg = float(np.hypot(*(p3 - p0)))
    a1 = a2 = seg / 3
    if abs(np.linalg.det(cmat)) > 1e-12:
        s1, s2 = np.linalg.solve(cmat, rhs)
        if s1 > 1e-6 * seg and s2 > 1e-6 * seg:
            a1, a2 = s1, s2
    return np.array([p0, p0 + a1 * t0, p3 + a2 * t1, p3])


def fit_cubic(pts, t0, t1, iters: int = 4):
    """Cubic with end tangents t0 (out of p0) and t1 (out of p1, backwards). Returns (Seg, max err, err index)."""
    s = np.concatenate([[0], np.cumsum(np.hypot(*np.diff(pts, axis=0).T))])
    u = s / s[-1] if s[-1] > 0 else np.linspace(0, 1, len(pts))
    best = None
    for _ in range(iters + 1):
        c = _solve_cubic(pts, u, t0, t1)
        diff = _bez(c, u) - pts
        err = np.hypot(*diff.T)
        if best is None or err.max() < best[1]:
            best = (c, float(err.max()), int(err.argmax()))
        tt = u[:, None]  # Newton step on each parameter (Schneider's reparameterisation)
        d1 = 3 * (1 - tt) ** 2 * (c[1] - c[0]) + 6 * (1 - tt) * tt * (c[2] - c[1]) + 3 * tt ** 2 * (c[3] - c[2])
        d2 = 6 * (1 - tt) * (c[2] - 2 * c[1] + c[0]) + 6 * tt * (c[3] - 2 * c[2] + c[1])
        num, den = (diff * d1).sum(1), (d1 * d1).sum(1) + (diff * d2).sum(1)
        u = np.clip(u - np.where(np.abs(den) > 1e-12, num / np.where(den == 0, 1, den), 0), 0, 1)
    c, e, i = best
    return Seg("C", c[0], c[3], c1=c[1], c2=c[2]), e, i


def tangent_at(pts, i: int, reach: float = 3.0, cyclic: bool = False):
    """Forward unit tangent at pts[i]: principal axis of the points within `reach` px."""
    k = max(2, round(reach / STEP))
    idx = np.arange(i - k, i + k + 1)
    idx = idx % len(pts) if cyclic else idx[(idx >= 0) & (idx < len(pts))]
    win = pts[idx] - pts[idx].mean(0)
    axis = np.linalg.svd(win, full_matrices=False)[2][0]
    return axis if np.dot(axis, pts[idx[-1]] - pts[idx[0]]) >= 0 else -axis


def _fit_one(pts, tol, t0, t1):
    """Simplest primitive for the whole span within tol and matching the given end tangents, else None."""
    if len(pts) < 2:
        return None
    line = Seg("L", pts[0], pts[-1])
    if _line_err(pts) <= tol and _g1_ok(line, t0, t1):
        return line
    arc, e = fit_arc(pts)
    if arc is not None and e <= tol and _g1_ok(arc, t0, t1):
        return arc
    if len(pts) < 4:
        return line if (t0 is None and t1 is None) else None
    k = min(len(pts) - 1, round(2 / STEP))
    ta = t0 if t0 is not None else _unit(pts[k] - pts[0])
    tb = t1 if t1 is not None else _unit(pts[-1 - k] - pts[-1])
    cub, e, _ = fit_cubic(pts, ta, tb)
    return cub if e <= tol else None


def fit_open(pts, tol: float, t0=None, t1=None) -> list[Seg]:
    """Fit an open span: from each break take the longest stretch one primitive covers (binary search).

    Breaks inside the span share a data tangent, so every interior join is smooth (G1).
    None tangents (corners) leave that end free.
    """
    n, a, ta, segs = len(pts), 0, t0, []
    while a < n - 1:
        end_t = lambda b: t1 if b == n - 1 else -tangent_at(pts, b)
        seg = _fit_one(pts[a:], tol, ta, t1)
        if seg is not None:
            segs.append(seg)
            break
        lo, hi, best = a + 1, n - 1, None
        while hi - lo > 1:
            mid = (lo + hi) // 2
            s = _fit_one(pts[a:mid + 1], tol, ta, end_t(mid))
            if s is not None:
                lo, best = mid, s
            else:
                hi = mid
        if best is None:  # even the shortest stretch failed: force a short cubic
            lo = min(a + 2, n - 1)
            best = fit_cubic(pts[a:lo + 1], ta if ta is not None else tangent_at(pts, a), end_t(lo))[0] \
                if lo - a >= 2 else Seg("L", pts[a], pts[lo])
        segs.append(best)
        a, ta = lo, (None if lo == n - 1 else tangent_at(pts, lo))
    return segs


def fit_loop(loop: np.ndarray, tol: float = 0.5) -> list[Seg]:
    """Fit a closed loop: split at corners; a cornerless loop is split into two halves (so circles -> 2 arcs)."""
    pts = resample(loop)
    n = len(pts)
    cs = corners(pts)
    smooth = not cs
    if smooth:
        cs = [0, n // 2]
    segs: list[Seg] = []
    for a, b in zip(cs, cs[1:] + [cs[0] + n]):
        span = pts[np.arange(a, b + 1) % n]
        if smooth:
            segs += fit_open(span, tol, tangent_at(pts, a, cyclic=True), -tangent_at(pts, b % n, cyclic=True))
        else:
            segs += fit_open(span, tol)
    return segs
