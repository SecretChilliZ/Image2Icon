"""Background model, soft alpha and subject selection for images without real transparency."""
from __future__ import annotations

import numpy as np
from scipy import ndimage

from .colour import srgb_to_oklab
from .types import Record

LOSSY = (".jpg", ".jpeg", ".webp")


def _ring(a: np.ndarray, w: int = 2) -> np.ndarray:
    return np.concatenate([a[:w].reshape(-1, a.shape[-1]), a[-w:].reshape(-1, a.shape[-1]),
                           a[:, :w].reshape(-1, a.shape[-1]), a[:, -w:].reshape(-1, a.shape[-1])])


def background(rgb: np.ndarray, rec: Record) -> tuple[np.ndarray, float]:
    """(background colour per pixel (H x W x 3, sRGB 0..1), its border RMS in Oklab). Constant unless a per-row
    or per-column model fits the border clearly better (richer models always fit a little better, so they must
    earn it). A high RMS means there is no background: full-bleed art."""
    h, w = rgb.shape[:2]
    const = np.median(_ring(rgb), axis=0)
    models = {"const": np.broadcast_to(const, rgb.shape)}
    rows = np.median(np.concatenate([rgb[:, :2], rgb[:, -2:]], axis=1), axis=1)  # left/right edges per row
    cols = np.median(np.concatenate([rgb[:2], rgb[-2:]], axis=0), axis=0)  # top/bottom edges per column
    models["rows"] = np.broadcast_to(ndimage.median_filter(rows, (9, 1))[:, None, :], rgb.shape)
    models["cols"] = np.broadcast_to(ndimage.median_filter(cols, (9, 1))[None, :, :], rgb.shape)
    ring = srgb_to_oklab(_ring(rgb))
    err = {k: float(np.sqrt(((ring - srgb_to_oklab(_ring(np.asarray(m)))) ** 2).sum(1).mean())) for k, m in models.items()}
    choice = "const"
    for k in ("rows", "cols"):
        if err[k] <= 0.75 * err[choice] and err[choice] - err[k] >= 0.005:
            choice = k
    rec.note("segment", f"background {choice}", border_rms={k: round(v, 4) for k, v in err.items()},
             colour=[round(float(v), 3) for v in np.asarray(models[choice])[h // 2, w // 2]])
    return np.asarray(models[choice]), err[choice]


def chroma_channel(rgb: np.ndarray) -> int | None:
    """The dominant channel when the border is a chroma-key screen (one channel well above the others)."""
    ring = _ring(rgb)
    dom = int(np.argmax(np.median(ring, 0)))
    key = ring[:, dom] - np.delete(ring, dom, 1).max(1)
    return dom if np.percentile(key, 10) > 0.25 else None


def _key(rgb: np.ndarray, bg: np.ndarray, dom: int, rec: Record) -> tuple[np.ndarray, np.ndarray]:
    """Chroma keyer: alpha from how far the dominant channel stands above the others, relative to the local
    screen (so a vignette does not leak); colour unmixed from the screen, then despilled. Every pixel is keyed on
    its own, so enclosed screen areas (letter counters) are holes, and a dark drop shadow becomes soft black."""
    others = [c for c in range(3) if c != dom]
    k = rgb[..., dom] - rgb[..., others].max(-1)
    # Screen strength as a smooth quadratic surface fitted to clear-screen pixels: models a radial vignette.
    h, w = k.shape
    yy, xx = np.mgrid[0:h, 0:w]
    terms = lambda x, y: np.stack([np.ones_like(x), x, y, x * x, x * y, y * y], -1)
    x, y = xx / w - 0.5, yy / h - 0.5
    screen = k > 0.9 * np.median(_ring(k[..., None]))
    idx = np.flatnonzero(screen)[:: max(1, int(screen.sum()) // 20000)]
    coef = np.linalg.lstsq(terms(x.flat[idx], y.flat[idx]), k.flat[idx], rcond=None)[0]
    kb = np.maximum(terms(x, y) @ coef, 0.1)
    a = np.clip(1 - k / kb, 0, 1)
    lo = min(0.2, float(np.percentile(_ring(a[..., None])[_ring(screen[..., None])], 99)))  # screen unevenness
    a = np.clip((a - lo) / (1 - lo), 0, 1)
    f = np.clip((rgb - (1 - a[..., None]) * bg) / np.maximum(a, 1e-3)[..., None], 0, 1)
    f[..., dom] = np.minimum(f[..., dom], f[..., others].max(-1))  # despill
    rec.note("segment", "chroma-key screen: keyed per pixel, despilled", channel="RGB"[dom], noise=round(lo, 4))
    return a, f


def soft_alpha(rgb: np.ndarray, bg: np.ndarray, lossy: bool, rec: Record) -> tuple[np.ndarray, np.ndarray]:
    """(alpha 0..1, foreground colour per pixel). Edge pixels are unmixed against the background
    (images are anti-aliased in sRGB): alpha = clip((p - b).(f - b) / |f - b|^2). Chroma screens are keyed."""
    dom = chroma_channel(rgb)
    if dom is not None:
        return _key(rgb, bg, dom, rec)
    lab, lab_bg = srgb_to_oklab(rgb), srgb_to_oklab(bg)
    dist = np.linalg.norm(lab - lab_bg, axis=-1)
    noise = float(np.median(np.abs(_ring(dist[..., None])))) * 1.4826
    tol = max(0.05 if lossy else 0.025, 6 * noise)
    fg = dist > tol
    if not fg.any():
        raise ValueError("no foreground found: the image matches its background")
    core = ndimage.binary_erosion(fg, iterations=2)
    core = core if core.sum() > 100 else fg
    ink = np.median(rgb[core], axis=0)
    # Ink spread relative to ink-background contrast, in sRGB: Oklab's cube root inflates noise near black.
    contrast = float(np.linalg.norm(ink - np.median(_ring(rgb), axis=0)))
    spread = float(np.percentile(np.linalg.norm(rgb[core] - ink, axis=-1), 95)) / max(contrast, 1e-6)
    two_tone = spread < 0.12
    if two_tone:  # one ink colour: background-coloured areas inside it are holes, not paint
        rec.note("segment", "two-tone image: enclosed background-coloured areas become holes",
                 ink=[round(float(v), 3) for v in ink], tol=round(tol, 4))
        f = np.broadcast_to(ink, rgb.shape)
        keep = np.ones(fg.shape, bool)
    else:  # colour art: only background connected to the border is removed, enclosed highlights stay
        labels, _ = ndimage.label(~fg)
        edge = np.unique(np.concatenate([labels[0], labels[-1], labels[:, 0], labels[:, -1]]))
        keep = ~np.isin(labels, edge[edge > 0])  # enclosed non-foreground pixels count as subject
        inside = fg | keep
        idx = ndimage.distance_transform_edt(~ndimage.binary_erosion(inside, iterations=2) | ~inside,
                                             return_distances=False, return_indices=True)
        f = rgb[idx[0], idx[1]]
        rec.note("segment", "colour image: border-connected background removed", tol=round(tol, 4))
    d = f - bg
    alpha = np.clip(((rgb - bg) * d).sum(-1) / np.maximum((d * d).sum(-1), 1e-6), 0, 1)
    if not two_tone:
        alpha[keep & ~fg] = 1.0  # enclosed areas belong to the subject in colour art
    return alpha, np.asarray(f)


def subjects(alpha: np.ndarray, rec: Record, gap: float = 0.015, min_share: float = 0.25) -> list[np.ndarray]:
    """Masks of the main subjects: clusters (merged within `gap` of the long side) holding at least
    `min_share` of the largest cluster's ink. More than one means a sheet. Small clusters (labels) are dropped."""
    ink = alpha > 0.5
    near = ndimage.distance_transform_edt(~ink) <= gap * max(alpha.shape) / 2  # both sides grow: merge within gap
    labels, n = ndimage.label(near)
    areas = ndimage.sum(ink, labels, range(1, n + 1))
    keep = [i + 1 for i in np.argsort(-areas) if areas[i] >= min_share * areas.max()]
    dropped = [int(a) for i, a in enumerate(areas) if i + 1 not in keep]
    masks = [labels == k for k in keep]
    order = sorted(range(len(masks)), key=lambda m: tuple(np.argwhere(masks[m]).min(0)[::-1]))
    rec.note("segment", f"{len(keep)} subject(s)" + (" (sheet)" if len(keep) > 1 else ""),
             dropped_clusters=len(dropped), dropped_ink_px=dropped[:10])
    return [masks[m] for m in order]


def square_crop(mask: np.ndarray, margin: float = 0.06) -> tuple[int, int, int]:
    """(x0, y0, side) of a square box around the mask with a margin; may extend past the image."""
    ys, xs = np.nonzero(mask)
    cx, cy = (xs.min() + xs.max() + 1) / 2, (ys.min() + ys.max() + 1) / 2
    side = int(np.ceil(max(xs.max() + 1 - xs.min(), ys.max() + 1 - ys.min()) * (1 + 2 * margin)))
    return int(round(cx - side / 2)), int(round(cy - side / 2)), side


def crop(a: np.ndarray, x0: int, y0: int, side: int) -> np.ndarray:
    """Square crop, zero-padded where the box leaves the image."""
    out = np.zeros((side, side) + a.shape[2:], a.dtype)
    sx0, sy0 = max(0, x0), max(0, y0)
    sx1, sy1 = min(a.shape[1], x0 + side), min(a.shape[0], y0 + side)
    out[sy0 - y0:sy1 - y0, sx0 - x0:sx1 - x0] = a[sy0:sy1, sx0:sx1]
    return out
