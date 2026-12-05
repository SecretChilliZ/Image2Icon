"""Paint budget per region: flat -> linear gradient -> linear + one radial overlay, chosen by BIC.

Stops are solved in sRGB because renderers interpolate gradients in sRGB; error is measured in Oklab.
Coordinates are pixel-edge user space (pixel i spans [i, i+1]).
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
from scipy import ndimage

from .colour import srgb_to_oklab
from .types import Record

FALLOFF_S = np.array([0.0, 0.25, 0.5, 0.75, 1.0])
FALLOFF_F = (1 - FALLOFF_S ** 2) ** 2  # smooth bump sampled at the stops; renderer interpolates linearly
MSE_FLOOR = 0.004 ** 2  # Oklab; below this, differences are noise or dither
MIN_GAIN = 0.006  # Oklab RMS a richer model must save to be worth it


@dataclass
class Paint:
    kind: str  # "flat" | "linear" | "linear+radial"
    colour: np.ndarray | None = None  # flat
    p1: np.ndarray | None = None  # linear start (t = 0)
    p2: np.ndarray | None = None  # linear end (t = 1)
    stops: list = field(default_factory=list)  # [(t, rgb)]
    centre: np.ndarray | None = None  # radial overlay
    radius: float = 0.0
    overlay: np.ndarray | None = None  # overlay colour
    alpha: float = 0.0  # overlay peak opacity
    rms: float = 0.0  # Oklab RMS on the fitted pixels


def _hat(t, k):
    """Piecewise-linear basis: k evenly spaced knots on [0, 1]; rows sum to 1."""
    knots = np.linspace(0, 1, k)
    return np.clip(1 - np.abs(t[:, None] - knots[None, :]) * (k - 1), 0, 1), knots


def _proj(xy, theta):
    d = np.array([np.cos(theta), np.sin(theta)])
    s = xy @ d
    lo, hi = s.min(), s.max()
    return (s - lo) / max(hi - lo, 1e-9), d, lo, hi


def _fit_linear(xy, rgb, k, theta, weight=None, target=None):
    """Least-squares stop colours for direction theta. Returns (stops matrix k x 3, model)."""
    t, *_ = _proj(xy, theta)
    b, _ = _hat(t, k)
    w = np.ones(len(t)) if weight is None else weight
    y = rgb if target is None else target
    cols, *_ = np.linalg.lstsq(b * w[:, None], y, rcond=None)
    return np.clip(cols, 0, 1), np.clip(b @ np.clip(cols, 0, 1), 0, 1)


def _oklab_rms(a, b) -> float:
    return float(np.sqrt(((srgb_to_oklab(a) - srgb_to_oklab(b)) ** 2).sum(1).mean()))


def _falloff(s):
    return np.interp(s, FALLOFF_S, FALLOFF_F, right=0.0)


def _fit_overlay(xy, rgb, base, centre, radius):
    """Overlay colour C and peak opacity a for a fixed radial bump: out = base (1 - a f) + a C f.
    Linear in (a C, a). Returns (C, a, model) or None."""
    f = _falloff(np.hypot(*(xy - centre).T) / radius)
    if f.sum() < 1e-6:
        return None
    # Normal equations of rows [f e_ch, -f base_ch] (one row per pixel and channel), from vector sums.
    y = rgb - base
    f2 = f * f
    ata = np.zeros((4, 4))
    ata[[0, 1, 2], [0, 1, 2]] = f2.sum()
    ata[:3, 3] = ata[3, :3] = -(f2[:, None] * base).sum(0)
    ata[3, 3] = (f2[:, None] * base * base).sum()
    atb = np.r_[(f[:, None] * y).sum(0), -(f[:, None] * base * y).sum()]
    try:
        sol = np.linalg.solve(ata, atb)
    except np.linalg.LinAlgError:
        return None
    a = float(sol[3])
    if not 0.02 < a <= 1.0:
        return None
    colour = np.clip(sol[:3] / a, 0, 1)
    af = (a * f)[:, None]
    return colour, a, np.clip(base * (1 - af) + colour * af, 0, 1)


def _bic(rms, n, p):
    return n * np.log(max(rms ** 2, MSE_FLOOR)) + p * np.log(n)


def fit_paint(rgb: np.ndarray, mask: np.ndarray, rec: Record, max_samples: int = 40000) -> Paint:
    """Fit the paint for the pixels in `mask` (rgb float 0..1, H x W x 3). Tiny masks get a flat colour."""
    ys, xs = np.nonzero(mask)
    if len(xs) < 64:  # too thin for a trustworthy gradient (e.g. a 3 px stroke has no inner pixels)
        colour = rgb[ys, xs].mean(0) if len(xs) else np.zeros(3)
        rec.note("paint", "flat (region too small for gradients)", pixels=int(len(xs)))
        return Paint("flat", colour=colour)
    step = max(1, len(xs) // max_samples)
    xy = np.c_[xs, ys][::step] + 0.5  # pixel centres
    px = rgb[ys, xs][::step]
    n_eff = max(4, int(mask.sum() // 64))  # one independent sample per 8x8 block (pixels are correlated)

    flat = px.mean(0)
    best = Paint("flat", colour=flat, rms=_oklab_rms(px, np.broadcast_to(flat, px.shape)))
    best_bic = _bic(best.rms, n_eff, 3)
    if best.rms <= MIN_GAIN:
        rec.note("paint", "flat", rms=round(best.rms, 4))
        return best

    lin = None
    for k in (2, 3, 4, 5):
        thetas = np.radians(np.arange(0, 180, 5.0))
        th = min(thetas, key=lambda a: _oklab_rms(px, _fit_linear(xy, px, k, a)[1]))
        th = min(th + np.radians(np.arange(-5, 5.5, 1.0)), key=lambda a: _oklab_rms(px, _fit_linear(xy, px, k, a)[1]))
        snapped = np.radians(round(np.degrees(th) / 45) * 45)
        if _oklab_rms(px, _fit_linear(xy, px, k, snapped)[1]) <= 1.02 * _oklab_rms(px, _fit_linear(xy, px, k, th)[1]):
            th = snapped
        cols, model = _fit_linear(xy, px, k, th)
        rms = _oklab_rms(px, model)
        bic = _bic(rms, n_eff, 1 + 3 * k)
        if lin is None or bic < lin[0]:
            lin = (bic, k, th, cols, model, rms)
    bic, k, th, cols, model, rms = lin
    if bic < best_bic and best.rms - rms >= MIN_GAIN:
        best, best_bic = _linear_paint(xy, k, th, cols, rms), bic

    # The overlay search is the slow part: only try it on sizeable regions a linear gradient clearly misses.
    if best.kind == "linear" and best.rms > 2 * MIN_GAIN and mask.sum() >= 4096:
        # The best lone gradient is not always the best base under an overlay (it may absorb what the overlay
        # should carry), so try bases at several angles and keep the best joint fit.
        rad = None
        for th_b in sorted({round(float(v) % np.pi, 6) for v in (th, th + np.pi / 2, 0, np.pi / 2)}):
            for kb in sorted({max(k, 3), 4}):
                cols_b, model_b = _fit_linear(xy, px, kb, th_b)
                r = _fit_radial(xy, px, kb, th_b, cols_b, model_b)
                if r is not None and (rad is None or r[1] < rad[0][1]):
                    rad = (r, kb)
        if rad is not None:
            (p, rms_r), kb = rad
            bic_r = _bic(rms_r, n_eff, 1 + 3 * kb + 7)
            if bic_r < best_bic and best.rms - rms_r >= MIN_GAIN:
                best, best_bic = p, bic_r
    rec.note("paint", best.kind, rms=round(best.rms, 4), stops=len(best.stops))
    return best


def _linear_paint(xy, k, th, cols, rms) -> Paint:
    t, d, lo, hi = _proj(xy, th)
    c = xy.mean(0)
    sc = c @ d
    return Paint("linear", p1=c + (lo - sc) * d, p2=c + (hi - sc) * d,
                 stops=list(zip(np.linspace(0, 1, k), cols)), rms=rms)


def _fit_radial(xy, px, k, th, cols, base):
    """Grid-search the overlay centre/radius, then alternate overlay and base refits."""
    lo, hi = xy.min(0), xy.max(0)
    size = float(max(hi - lo))
    sub = slice(None, None, max(1, len(xy) // 10000))  # coarse search on a subsample
    best = None
    for cx in np.linspace(lo[0], hi[0], 8):
        for cy in np.linspace(lo[1], hi[1], 8):
            for rf in (0.2, 0.35, 0.5, 0.75):
                o = _fit_overlay(xy[sub], px[sub], base[sub], np.array([cx, cy]), rf * size)
                if o is None:
                    continue
                rms = float(((px[sub] - o[2]) ** 2).mean())  # cheap sRGB proxy for ranking the grid
                if best is None or rms < best[0]:
                    best = (rms, np.array([cx, cy]), rf * size, o)
    if best is None:
        return None
    _, centre, radius, (colour, a, _) = best
    for _ in range(2):  # refit the base under the overlay, then the overlay over the new base
        af = a * _falloff(np.hypot(*(xy - centre).T) / radius)
        cols, base = _fit_linear(xy, px, k, th, weight=1 - af, target=px - colour * af[:, None])
        o = _fit_overlay(xy, px, base, centre, radius)
        if o is None:
            return None
        colour, a, model = o
    p = _linear_paint(xy, k, th, cols, _oklab_rms(px, model))
    p.kind, p.centre, p.radius, p.overlay, p.alpha = "linear+radial", centre, radius, colour, a
    return p, p.rms


def inner_mask(alpha: np.ndarray, inset: float = 1.5) -> np.ndarray:
    """Opaque pixels at least `inset` px inside the shape (edge pixels mix with the background).
    Thin shapes fall back to all opaque pixels, then to any pixel at least half covered."""
    solid = alpha > 0.9
    inner = ndimage.distance_transform_edt(solid) > inset
    if inner.sum() >= 64:
        return inner
    return solid if solid.sum() >= 16 else alpha > 0.5
