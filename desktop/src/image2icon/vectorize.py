"""Vector tracing by orchestrating potrace (curve fitting) with gradient/layer colouring."""
from __future__ import annotations

import re
import shutil
import subprocess
import tempfile
from pathlib import Path

import numpy as np
from PIL import Image
from scipy import ndimage

from .project import StageError

_G = re.compile(r"<g[^>]*transform=\"([^\"]*)\"[^>]*>(.*?)</g>", re.S)
_PATH_D = re.compile(r'<path d="([^"]*)"', re.S)


def have_potrace() -> bool:
    return shutil.which("potrace") is not None


def trace_mask(mask: np.ndarray, *, smooth: float = 0.0, turd: int = 4, alphamax: float = 0.75) -> str:
    """Trace a boolean mask with potrace; returns one <path> in pixel coordinates (y down)."""
    exe = shutil.which("potrace")
    if not exe:
        raise StageError("potrace not found; install it (apt install potrace / brew install potrace)")
    h, w = mask.shape
    with tempfile.TemporaryDirectory() as td:
        src, out = Path(td) / "m.pbm", Path(td) / "m.svg"
        Image.fromarray(~mask).convert("1").save(src)  # potrace traces black pixels
        subprocess.run(
            [exe, "-b", "svg", "-t", str(turd), "-a", str(alphamax), "-O", "0.4", "-u", "10",
             "-o", str(out), str(src)],
            check=True, capture_output=True,
        )
        svg = out.read_text()
    m = _G.search(svg)
    if not m:
        return ""
    ds = " ".join(_PATH_D.findall(m.group(2))).replace("\n", " ")
    # potrace emits y-up coordinates at 10x: fold into plain pixel space.
    return f'<path transform="translate(0 {h}) scale(.1 -.1)" d="{ds}"/>'


def _hex(c) -> str:
    return "#%02x%02x%02x" % tuple(int(round(max(0, min(255, v)))) for v in c[:3])


def bleed_colors(arr: np.ndarray) -> np.ndarray:
    """Replace colours of non-opaque pixels with the nearest opaque pixel's colour (kills dark halos)."""
    solid = arr[..., 3] > 200
    if solid.all() or not solid.any():
        return arr[..., :3].astype(float)
    idx = ndimage.distance_transform_edt(~solid, return_distances=False, return_indices=True)
    return arr[..., :3][idx[0], idx[1]].astype(float)


def _fit_gradient(rgb, mask, uid, size):
    """Fit a multi-stop linear gradient to the pixels in `mask`. Returns (def, rms) or None."""
    ys, xs = np.nonzero(mask)
    if len(xs) < 50:
        return None
    px = rgb[ys, xs]
    A = np.c_[xs, ys, np.ones(len(xs))].astype(float)
    coef, *_ = np.linalg.lstsq(A, px, rcond=None)  # 3x3: columns = channels
    slopes = coef[:2].T  # (3, 2)
    u, s, vt = np.linalg.svd(slopes, full_matrices=False)
    if s[0] < 1e-6:
        return None
    d = vt[0]
    t = xs * d[0] + ys * d[1]
    lo, hi = np.percentile(t, [1, 99])
    if hi - lo < 1:
        return None
    tn = np.clip((t - lo) / (hi - lo), 0, 1)
    nb = 8
    bins = np.minimum((tn * nb).astype(int), nb - 1)
    stops, cols = [], []
    for b in range(nb):
        sel = bins == b
        if sel.sum() >= 5:
            stops.append((b + 0.5) / nb)
            cols.append(np.median(px[sel], axis=0))
    if len(stops) < 2:
        return None
    stops[0], stops[-1] = 0.0, 1.0
    model = np.stack([np.interp(tn, stops, [c[k] for c in cols]) for k in range(3)], axis=1)
    rms = float(np.sqrt(((model - px) ** 2).mean()))
    x1, y1 = (lo * d[0], lo * d[1])
    x2, y2 = (hi * d[0], hi * d[1])
    # project onto the gradient line through the centroid
    cx, cy = xs.mean(), ys.mean()
    tc = cx * d[0] + cy * d[1]
    x1, y1 = cx + (lo - tc) * d[0], cy + (lo - tc) * d[1]
    x2, y2 = cx + (hi - tc) * d[0], cy + (hi - tc) * d[1]
    st = "".join(f'<stop offset="{o:.3f}" stop-color="{_hex(c)}"/>' for o, c in zip(stops, cols))
    gdef = (f'<linearGradient id="{uid}" gradientUnits="userSpaceOnUse" '
            f'gradientTransform="translate(0 {size * 10}) scale(10 -10)" x1="{x1:.1f}" y1="{y1:.1f}" x2="{x2:.1f}" y2="{y2:.1f}">{st}</linearGradient>')
    return gdef, rms


def _quantise(rgb, solid, k):
    """Median-cut palette on solid pixels; returns label map (-1 outside) and palette."""
    ys, xs = np.nonzero(solid)
    strip = Image.fromarray(rgb[ys, xs].astype(np.uint8).reshape(1, -1, 3))
    q = strip.quantize(colors=k, method=Image.MEDIANCUT, dither=Image.NONE)
    pal = np.array(q.getpalette()[: 3 * k]).reshape(-1, 3)
    labels = np.full(solid.shape, -1, int)
    labels[ys, xs] = np.array(q).reshape(-1)
    return labels, pal


def trace_colour(img: Image.Image, size: int, uid: str, max_colors: int = 10) -> tuple[str, str]:
    """Return (defs, body) for a colour icon: smooth silhouette + gradient, or stacked flat layers."""
    img = img.resize((size, size), Image.LANCZOS)
    arr = np.array(img)
    alpha = ndimage.gaussian_filter(arr[..., 3].astype(float), 0.7 * size / 512)
    sil = alpha > 127
    rgb = bleed_colors(arr)
    if not sil.any():
        return "", ""
    turd = max(4, size // 128) ** 2 // 2
    sil_path = trace_mask(sil, turd=turd)
    core = ndimage.binary_erosion(sil, iterations=max(1, size // 128))
    core = core if core.sum() > 50 else sil

    spread = float(np.sqrt(rgb[core].var(axis=0).sum()))
    if spread < 10:  # essentially flat colour
        return "", sil_path.replace("<path", f'<path fill="{_hex(rgb[core].mean(axis=0))}"', 1)
    g = _fit_gradient(rgb, core, f"{uid}g", size)
    if g and g[1] < 14:
        return g[0], sil_path.replace("<path", f'<path fill="url(#{uid}g)"', 1)

    # Multi-colour art: merge near colours, then stack layers (big areas first), each filled with its own gradient.
    labels, pal = _quantise(rgb, core, max_colors)
    labels, pal = _merge_palette(labels, pal, MERGE_DIST)
    full = _nearest_labels(labels)
    order = sorted(range(len(pal)), key=lambda i: -(full == i)[sil].sum())
    defs, parts = [], []
    for n, i in enumerate(order):
        lay = (full == i) & sil
        if n == 0:
            m = sil  # base layer covers the whole silhouette
        else:
            if lay.sum() < size * size * 0.0005:
                continue
            m = ndimage.binary_dilation(lay, iterations=1) & sil
        p = trace_mask(m, turd=turd)
        if not p:
            continue
        fill = _hex(pal[i])
        lcore = ndimage.binary_erosion(lay, iterations=max(1, size // 256))
        lcore = lcore if lcore.sum() > 50 else lay
        g = _fit_gradient(rgb, lcore, f"{uid}{n}", size) if lcore.sum() > 50 else None
        if g and g[1] < 10:
            defs.append(g[0])
            fill = f"url(#{uid}{n})"
        parts.append(p.replace("<path", f'<path fill="{fill}"', 1))
    return "".join(defs), "".join(parts)


MERGE_DIST = 48.0


def _merge_palette(labels, pal, dist):
    """Union palette entries closer than `dist` (RGB) so smooth gradients become one layer."""
    n = len(pal)
    counts = np.bincount(labels[labels >= 0], minlength=n)
    reps: list[int] = []  # greedy by weight: no chaining through intermediate shades
    owner = {}
    for i in np.argsort(-counts):
        near = [r for r in reps if np.linalg.norm(pal[i].astype(float) - pal[r]) < dist]
        if near:
            owner[i] = min(near, key=lambda r: np.linalg.norm(pal[i].astype(float) - pal[r]))
        else:
            reps.append(i)
            owner[i] = i
    remap = {r: k for k, r in enumerate(reps)}
    lut = np.array([remap[owner[i]] for i in range(n)])
    roots = reps
    out = np.where(labels >= 0, lut[np.clip(labels, 0, n - 1)], -1)
    newpal = np.zeros((len(roots), 3))
    for k, r in enumerate(roots):
        members = [i for i in range(n) if lut[i] == k]
        w = counts[members].astype(float)
        newpal[k] = (pal[members] * w[:, None]).sum(0) / max(w.sum(), 1)
    return out, newpal


def _nearest_labels(labels: np.ndarray) -> np.ndarray:
    missing = labels < 0
    if not missing.any() or missing.all():
        return labels
    idx = ndimage.distance_transform_edt(missing, return_distances=False, return_indices=True)
    return labels[idx[0], idx[1]]
