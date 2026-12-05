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


def _fit_gradient(rgb, mask, uid, size, flat=False):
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
            f'{"" if flat else f"gradientTransform=" + chr(34) + f"translate(0 {size * 10}) scale(10 -10)" + chr(34) + " "}x1="{x1:.1f}" y1="{y1:.1f}" x2="{x2:.1f}" y2="{y2:.1f}">{st}</linearGradient>')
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

    soft = _fit_soft_field(rgb, core, sil, size, uid)
    if soft:
        defs, body = soft
        return defs + f'<clipPath id="{uid}c">{sil_path}</clipPath>', f'<g clip-path="url(#{uid}c)">{body}</g>'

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


PROXY = 192
BLOBS = 48


def _edge_fraction(rgb, core):
    g = np.hypot(*[ndimage.sobel(ndimage.gaussian_filter(rgb[..., k], 1.0), a) for k in range(3) for a in (0, 1)][:2])
    lum = ndimage.gaussian_filter(rgb @ np.array([0.3, 0.59, 0.11]), 1.0)
    g = np.hypot(ndimage.sobel(lum, 0), ndimage.sobel(lum, 1)) / 8.0
    return float((g[core] > 12).mean())


def _fit_soft_field(rgb, core, sil, size, uid):
    """Smooth multi-hue art -> base linear gradient + soft radial blobs. None if the art has hard internal edges."""
    k = PROXY / size
    small = lambda a: ndimage.zoom(a, (k, k) + (1,) * (a.ndim - 2), order=1)
    prgb = small(rgb)
    pcore = small(core.astype(float)) > 0.5
    if pcore.sum() < 200 or _edge_fraction(prgb, pcore) > 0.006:
        return None
    ys, xs = np.mgrid[0:PROXY, 0:PROXY].astype(float)
    n = size / PROXY
    defs, body = [], []
    lin = None  # flat median base; blobs carry all hue variation
    if lin:
        defs.append(lin[0])
        body.append(f'<rect width="{size}" height="{size}" fill="url(#{uid}b)"/>')
        cur = _render_linear(lin[0], xs * n, ys * n, size)
    else:
        mean = np.median(prgb[pcore], axis=0)
        body.append(f'<rect width="{size}" height="{size}" fill="{_hex(mean)}"/>')
        cur = np.broadcast_to(mean, prgb.shape).copy()
    sigmas = [0.03, 0.05, 0.08, 0.12, 0.18, 0.27, 0.4, 0.6]
    for b in range(BLOBS):
        err = ((prgb - cur) ** 2).sum(-1) * pcore
        sm = ndimage.gaussian_filter(err, 4)
        if err[pcore].mean() ** 0.5 < 1.5 or sm.max() < 0.3:
            break
        peaks = np.argwhere((sm == ndimage.maximum_filter(sm, 15)) & (sm > sm.max() * 0.25))
        peaks = peaks[np.argsort(-sm[peaks[:, 0], peaks[:, 1]])][:6]
        best = None
        for cy, cx in peaks:
            for sg in sigmas:
                sig = sg * PROXY
                d2 = (xs - cx) ** 2 + (ys - cy) ** 2
                w = np.exp(-d2 / (2 * sig * sig)) * (d2 < 9 * sig * sig) * pcore
                den = (w * w).sum()
                if den < 1:
                    continue
                col = (w[..., None] * (prgb - cur * (1 - w[..., None]))).sum((0, 1)) / den
                col = np.clip(col, 0, 255)
                new = cur * (1 - w[..., None]) + col * w[..., None]
                e = (((prgb - new) ** 2).sum(-1) * pcore).sum()
                if best is None or e < best[0]:
                    best = (e, sig, col, new, cy, cx)
        if best is None or best[0] >= err.sum() * 0.9995:
            break
        _, sig, col, cur, cy, cx = best
        stops = "".join(
            f'<stop offset="{t:.2f}" stop-color="{_hex(col)}" stop-opacity="{(np.exp(-(t * 3) ** 2 / 2) if t < 1 else 0):.3f}"/>'
            for t in (0, 0.125, 0.25, 0.375, 0.5, 0.625, 0.75, 0.875, 1.0)
        )
        defs.append(f'<radialGradient id="{uid}r{b}" gradientUnits="userSpaceOnUse" cx="{cx * n:.1f}" cy="{cy * n:.1f}" r="{3 * sig * n:.1f}">{stops}</radialGradient>')
        body.append(f'<rect width="{size}" height="{size}" fill="url(#{uid}r{b})"/>')
    globals()["_DBG"] = cur.copy()
    final = float((((prgb - cur) ** 2).sum(-1) * pcore).sum() / pcore.sum()) ** 0.5
    if final > 10:
        return None
    return "".join(defs), "".join(body)


def _render_linear(gdef, xs, ys, P):
    m = re.search(r'x1="([^"]+)" y1="([^"]+)" x2="([^"]+)" y2="([^"]+)"', gdef)
    x1, y1, x2, y2 = (float(v) for v in m.groups())
    stops = [(float(o), c) for o, c in re.findall(r'offset="([^"]+)" stop-color="#([0-9a-f]{6})"', gdef)]
    d = np.array([x2 - x1, y2 - y1])
    t = np.clip(((xs - x1) * d[0] + (ys - y1) * d[1]) / (d @ d), 0, 1)
    offs = [o for o, _ in stops]
    cols = np.array([[int(c[i:i + 2], 16) for i in (0, 2, 4)] for _, c in stops], float)
    return np.stack([np.interp(t, offs, cols[:, k]) for k in range(3)], axis=-1)
