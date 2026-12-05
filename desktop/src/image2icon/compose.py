"""Raster route for full-bleed art (paintings, scenes, framed panels): split panels, square crop on the subject,
place an optional title cutout, write PNG sizes. Painterly art is not traced: one paint per shape over
thousands of loops is slower and worse than the pixels."""
from __future__ import annotations

import numpy as np
from PIL import Image, ImageDraw
from scipy import cluster, ndimage, signal

from . import segment
from .colour import srgb_to_oklab
from .types import Record

SIZES = (1024, 512, 256, 128, 64, 32, 16)
NO_BG_RMS = 0.08  # border RMS (Oklab) above which there is no background: measured 0.12-0.18 on paintings,
#                   <= 0.06 on flat or vignetted screens
UNIQUE_WEIGHT = 0.5  # colour uniqueness against structure (1.0) in the focus map: moderate, so a rare colour
#                       steers the title off a feature without overriding structure


def _runs(ix: np.ndarray) -> list[tuple[int, int]]:
    if not len(ix):
        return []
    return [(int(r[0]), int(r[-1]) + 1) for r in np.split(ix, np.nonzero(np.diff(ix) > 1)[0] + 1)]


def _intervals(uniform: np.ndarray, min_len: int) -> list[tuple[int, int]]:
    """Content intervals between runs of uniform lines (frame and gutters)."""
    edges = [0] + [v for r in _runs(np.flatnonzero(uniform)) for v in r] + [len(uniform)]
    spans = [(edges[i], edges[i + 1]) for i in range(0, len(edges) - 1, 2)]
    return [s for s in spans if s[1] - s[0] >= min_len]


def art_boxes(rgb: np.ndarray, rec: Record) -> list[tuple[int, int, int, int]] | None:
    """Full-bleed art panels as (x0, y0, x1, y1), or None when the image is subject(s) on a background."""
    h, w = rgb.shape[:2]
    if segment.chroma_channel(rgb) is not None:
        return None
    bg, err = segment.background(rgb, Record())
    if err > NO_BG_RMS:
        rec.note("route", "full-bleed art (no background)", border_rms=round(err, 4))
        return [(0, 0, w, h)]
    colour = np.median(segment._ring(rgb), 0)
    near = np.linalg.norm(rgb - colour, axis=-1) < 0.08
    # Frame and gutters: whole lines of background colour.
    cols = _intervals((rgb.std(0).mean(-1) < 0.03) & (near.mean(0) > 0.98), w // 5)
    rows = _intervals((rgb.std(1).mean(-1) < 0.03) & (near.mean(1) > 0.98), h // 5)
    boxes = []
    for y0, y1 in rows:
        for x0, x1 in cols:
            t = 3 + int(0.005 * min(x1 - x0, y1 - y0))  # step inside the frame's anti-aliased edge
            box = (x0 + t, y0 + t, x1 - t, y1 - t)
            ring = segment._ring(rgb[box[1]:box[3], box[0]:box[2]])
            lab = srgb_to_oklab(ring)
            flat = float(np.sqrt(((lab - np.median(lab, 0)) ** 2).sum(1).mean()))
            near_bg = (np.linalg.norm(ring - colour, axis=-1) < 0.08).mean()
            if near_bg > 0.25 or flat < 0.04:  # background around it, or one flat colour: a subject, not a panel
                return None
            boxes.append(box)
    if not boxes:
        return None
    rec.note("route", f"{len(boxes)} framed art panel(s)", boxes=boxes, frame=[round(float(v), 3) for v in colour])
    return boxes


def _centre_prior(n: int, sigma: float = 0.3) -> np.ndarray:
    yy, xx = np.mgrid[0:n, 0:n] / n - 0.5
    return np.exp(-(xx ** 2 + yy ** 2) / (2 * sigma ** 2))


def saliency(rgb: np.ndarray, n: int = 128, colour: bool = True) -> np.ndarray:
    """Where the subject probably is, as a map summing to 1 at n x n, times a centre prior. No learned model:
    spectral residual of Oklab L (Hou and Zhang 2007) finds unexpected structure but misses a large smooth subject;
    colour uniqueness (UNIQUE_WEIGHT, moderate) adds features whose colour is rare in the image (a yellow visor in
    a blue scene) even with no texture on them. colour=False keeps only the first cue (the square crop, which was
    calibrated on it)."""
    small = np.asarray(Image.fromarray((rgb * 255).astype(np.uint8)).resize((n, n), Image.BOX)) / 255
    lab = srgb_to_oklab(small)
    spec = np.fft.fft2(lab[..., 0])
    logamp = np.log(np.abs(spec) + 1e-9)
    sr = ndimage.gaussian_filter(np.abs(np.fft.ifft2(np.exp(logamp - ndimage.uniform_filter(logamp, 3)
                                                             + 1j * np.angle(spec)))) ** 2, n / 40)
    m = sr / sr.sum()
    if colour:
        u = ndimage.gaussian_filter(uniqueness(lab), n / 64)
        m = m + UNIQUE_WEIGHT * u / max(u.sum(), 1e-12)
    m = m * _centre_prior(n)
    return m / m.sum()


def uniqueness(lab: np.ndarray, k: int = 24) -> np.ndarray:
    """Per pixel, how rare its colour is: the area-weighted squared Oklab distance from its colour cluster to all
    the others (global contrast, Perazzi et al. 2012). A colour few pixels share scores high."""
    pts = lab.reshape(-1, 3)
    cent, idx = cluster.vq.kmeans2(pts, k, minit="++", seed=0)
    w = np.bincount(idx, minlength=len(cent)) / len(idx)
    u = (((cent[:, None] - cent[None]) ** 2).sum(-1) * w[None]).sum(1)
    return u[idx].reshape(lab.shape[:2])


def cost_map(rgb: np.ndarray, n: int = 128) -> tuple[np.ndarray, np.ndarray]:
    """(focus, detail), each summing to 1 at n x n: what a title must not cover. Focus is saliency; detail is
    blurred gradient energy of Oklab L (busy texture behind lettering hurts legibility). Both carry the centre prior: detail far from the centre
    (a sword tip, a border of skulls) matters less in an icon."""
    small = np.asarray(Image.fromarray((rgb * 255).astype(np.uint8)).resize((n, n), Image.BOX)) / 255
    lum = srgb_to_oklab(small)[..., 0]
    grad = ndimage.gaussian_filter(np.hypot(ndimage.sobel(lum, 0), ndimage.sobel(lum, 1)), n / 64) * _centre_prior(n)
    return saliency(rgb, n), grad / grad.sum()


def square(rgb: np.ndarray, rec: Record) -> np.ndarray:
    """Square crop of side min(w, h), slid along the long axis to hold the most
    saliency."""
    h, w = rgb.shape[:2]
    side = min(w, h)
    if w == h:
        return rgb
    sal = saliency(rgb, colour=False)  # stretched to n x n: profile along the long axis, rescaled below
    prof = sal.sum(0) if w > h else sal.sum(1)
    n, win = len(prof), max(1, round(len(prof) * side / max(w, h)))
    sums = np.convolve(prof, np.ones(win), "valid")
    o = round(int(np.argmax(sums)) * max(w, h) / n)
    o = min(o, max(w, h) - side)
    rec.note("crop", "square on saliency", axis="x" if w > h else "y", offset=o, of=max(w, h) - side)
    return rgb[:, o:o + side] if w > h else rgb[o:o + side]


def cutout(rgb: np.ndarray, rec: Record) -> np.ndarray:
    """Title or logo on a background -> tight RGBA (float 0..1). The whole matte is one piece: a wordmark's
    lines and letters are never split into a sheet."""
    bg, _ = segment.background(rgb, rec)
    a, f = segment.soft_alpha(rgb, bg, True, rec)
    ys, xs = np.nonzero(a > 0.02)
    out = np.dstack([f, a])[ys.min():ys.max() + 1, xs.min():xs.max() + 1]
    rec.note("title", "cutout", size=[int(out.shape[1]), int(out.shape[0])])
    return out


def _resize_rgba(rgba: np.ndarray, w: int, h: int) -> np.ndarray:
    """Resize with premultiplied alpha, so transparent pixels' colours do not bleed into edges."""
    pm = np.dstack([rgba[..., :3] * rgba[..., 3:], rgba[..., 3:]])
    chans = [np.asarray(Image.fromarray(pm[..., c].astype(np.float32), "F").resize((w, h), Image.LANCZOS))
             for c in range(4)]
    out = np.clip(np.dstack(chans), 0, 1)
    out[..., :3] = np.where(out[..., 3:] > 1e-4, out[..., :3] / np.maximum(out[..., 3:], 1e-4), 0)
    return np.clip(out, 0, 1)


WIDTHS = tuple(round(0.9 - 0.05 * k, 2) for k in range(11))  # title width as a share of the side, 0.9 .. 0.4
# Limits for both selection and verdict. If nothing meets them, the best composite is still made and judged
# not appropriate, with the reason.
# Coverage is a density: the share of the map under the title over the title's own area share. 1.0 means the
# title sits on content exactly as important as the image's average; above it, on what matters most.
FOCUS_LIMIT = 1.0  # subject density under the title
DETAIL_LIMIT = 1.0  # detail density under the title: lettering fights the texture
MIN_WIDTH = 0.5  # narrower than this share of the side and the title is too small to read
MIN_CONTRAST = 0.08  # mean Oklab lightness difference between the title and the art under it
MAX_OFFSET = 0.01  # horizontal centring tolerance (share of the side): icons are symmetric; beyond 1% it shows


def apply(art: np.ndarray, title: np.ndarray, width: float, y: float) -> tuple[np.ndarray, float]:
    """(art with the title composited, centred, at `width` of the side and top at `y` of the side; mean Oklab
    lightness contrast between the title's opaque pixels and the art under them)."""
    s = art.shape[0]
    tw = round(s * width)
    th = round(tw * title.shape[0] / title.shape[1])
    x, y = (s - tw) // 2, min(round(y * s), s - th)
    t = _resize_rgba(title, tw, th)
    out = art.copy()
    under = out[y:y + th, x:x + tw].copy()
    out[y:y + th, x:x + tw] = t[..., :3] * t[..., 3:] + under * (1 - t[..., 3:])
    solid = t[..., 3] > 0.5
    return out, float(np.abs(srgb_to_oklab(t[..., :3])[..., 0] - srgb_to_oklab(under)[..., 0])[solid].mean())


def place(art: np.ndarray, title: np.ndarray, rec: Record, pos: str = "auto", margin: float = 0.04,
          n: int = 128, widths: tuple = WIDTHS, min_width: float = MIN_WIDTH,
          maps: tuple | None = None, max_hidden: float | None = None) -> tuple[np.ndarray, dict]:
    """Composite the title over square art at a computed scale and position; return (composite, verdict).
    Selection and verdict use the same criteria. For each width (largest first), FFT correlation of the title's
    alpha with the focus and detail maps gives their density under the title at every position (1.0 = as
    important as the image average). Positions are always centred (within MAX_OFFSET): symmetry is not traded
    for coverage. A position passes if both densities are within their limits; the largest width with a passing
    position wins, at its least dense position. If none passes, the least dense centred candidate (from
    MIN_WIDTH up, if any) is still composited, and the verdict says why it is not appropriate, noting when an
    off-centre position would have avoided the subject. `pos` top/bottom keeps the title in that half. The
    verdict carries the placement (width, at) so it can be re-applied at other sizes. `maps` reuses a cost_map
    computed by the caller when placing many titles on one art. `hidden` is absolute occlusion: the share of the
    image's focus and detail behind the title; `max_hidden` limits it (a recomposition must not hide more than
    the intact title did)."""
    s = art.shape[0]
    focus, detail = maps if maps is not None else cost_map(art, n)
    full, title = title, (title if title.shape[1] <= 4 * n else  # the search only needs a small copy
                          _resize_rgba(title, 4 * n, max(1, round(4 * n * title.shape[0] / title.shape[1]))))
    m = round(margin * n)
    trials = []
    for wf in widths:
        tw = round(n * wf)
        th = round(tw * title.shape[0] / title.shape[1])
        if th > n - 2 * m:
            continue
        alpha = _resize_rgba(title, tw, th)[..., 3]
        area = alpha.sum() / n ** 2  # what a uniform map would put under the title
        dens = {k: signal.fftconvolve(mp, alpha[::-1, ::-1], "valid") / area  # [y, x] = top-left corner
                for k, mp in (("focus", focus), ("detail", detail))}
        hidden = 0.5 * (dens["focus"] + dens["detail"]) * area
        ys, xs = np.mgrid[0:dens["focus"].shape[0], 0:dens["focus"].shape[1]]
        allowed = (ys >= m) & (ys <= n - th - m) & (xs >= m) & (xs <= n - tw - m)
        if pos == "top":
            allowed &= ys + th / 2 <= n / 2
        elif pos == "bottom":
            allowed &= ys + th / 2 >= n / 2
        if not allowed.any():
            continue
        offset = np.abs(xs + tw / 2 - n / 2) / n
        clear = (dens["focus"] <= FOCUS_LIMIT) & (dens["detail"] <= DETAIL_LIMIT) & (wf >= min_width - 1e-9)
        if max_hidden is not None:
            clear &= hidden <= max_hidden
        off_ok = allowed & clear & (offset > MAX_OFFSET)  # would pass, but only off-centre
        allowed &= offset <= MAX_OFFSET + 0.5 / n  # centred, to the map's pixel
        if not allowed.any():
            continue
        score = 0.5 * (dens["focus"] + dens["detail"])  # what is hidden; the limits stay separate
        ok = allowed & clear
        y, x = np.unravel_index(np.argmin(np.where(ok if ok.any() else allowed, score, np.inf)), score.shape)
        alt = float(offset[off_ok].min()) if off_ok.any() else None
        trials.append({"width": wf, "pass": bool(ok.any()), "score": round(float(score[y, x]), 3),
                       "off_centre_alternative": None if alt is None else round(alt, 3),
                       "focus": round(float(dens["focus"][y, x]), 3), "detail": round(float(dens["detail"][y, x]), 3),
                       "hidden": round(float(hidden[y, x]), 4), "offset": round(float(offset[y, x]), 3),
                       "at": [round(float(x) / n, 3), round(float(y) / n, 3)]})
    passing = [t for t in trials if t["pass"]]
    legible = [t for t in trials if t["width"] >= min_width - 1e-9] or trials
    best = passing[0] if passing else min(legible, key=lambda t: t["score"])
    tw = round(s * best["width"])
    best["at"][0] = round(((s - tw) // 2) / s, 3)  # candidates are centred: apply snaps exactly
    best["offset"] = round(abs((s - tw) // 2 + tw / 2 - s / 2) / s, 3)
    out, contrast = apply(art, full, best["width"], best["at"][1])  # contrast needs the composite itself
    why = []
    if best["focus"] > FOCUS_LIMIT:
        why.append(f"covers the subject: focus under the title is {best['focus']:.2f}x the image average "
                   f"(limit {FOCUS_LIMIT:.1f}x)")
    if best["detail"] > DETAIL_LIMIT:
        why.append(f"busy backdrop: detail under the title is {best['detail']:.2f}x the image average "
                   f"(limit {DETAIL_LIMIT:.1f}x)")
    if best["width"] < min_width - 1e-9:
        why.append(f"only fits at {best['width']:.0%} width (minimum {min_width:.0%}): too small to read")
    if max_hidden is not None and best["hidden"] > max_hidden:
        why.append(f"hides {best['hidden']:.1%} of the image's focus and detail (limit {max_hidden:.1%})")
    alts = [t for t in trials if t["off_centre_alternative"] is not None]
    if why and alts:
        a = alts[0]
        why.append(f"an off-centre placement ({a['off_centre_alternative']:.0%} of the side, {a['width']:.0%} width) "
                   f"would clear the subject, but breaks symmetry (limit {MAX_OFFSET:.0%})")
    if contrast < MIN_CONTRAST:
        why.append(f"lightness contrast {contrast:.2f} (minimum {MIN_CONTRAST}): title blends into the art")
    verdict = {"appropriate": not why, "why": why, "recommend": "titled" if not why else "plain",
               "width": best["width"], "at": best["at"], "score": best["score"], "hidden": best["hidden"],
               "focus_covered": best["focus"],
               "detail_covered": best["detail"], "contrast": round(contrast, 3), "offset": best["offset"]}
    rec.note("title", f"placed at {best['width']:.0%} width, top-left {best['at']}" + ("" if not why else
             ": not appropriate"), mode=pos, width=best["width"], at=best["at"], verdict=verdict, trials=trials)
    return out, verdict


def to_png(rgb: np.ndarray, size: int) -> Image.Image:
    im = Image.fromarray(np.round(np.clip(rgb, 0, 1) * 255).astype(np.uint8))
    return im if im.width == size else im.resize((size, size), Image.LANCZOS)


MARKS = {"compromise": (230, 40, 40), "recommended": (60, 200, 90)}


def contact(rows: list[tuple[str, list[Image.Image], str | None]], bg=(64, 64, 64)) -> Image.Image:
    """Review sheet: one row per variant, images at their real pixel size, bottom-aligned. A titled row judged
    not appropriate is framed red (best compromise), the plain row recommended over it green."""
    pad = 12
    width = pad + max(sum(im.width + pad for im in ims) for _, ims, _ in rows)
    height = pad + sum(max(im.height for im in ims) + pad for _, ims, _ in rows)
    sheet = Image.new("RGB", (width, height), bg)
    y = pad
    draw = ImageDraw.Draw(sheet)
    for _, ims, mark in rows:
        hmax, x = max(im.height for im in ims), pad
        for im in ims:
            sheet.paste(im.convert("RGB"), (x, y + hmax - im.height))
            if mark:
                draw.rectangle([x - 4, y + hmax - im.height - 4, x + im.width + 3, y + hmax + 3], outline=MARKS[mark],
                               width=3)
            x += im.width + pad
        y += hmax + pad
    return sheet
