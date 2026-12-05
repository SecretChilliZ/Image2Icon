"""Raster route for full-bleed art (paintings, scenes, framed panels): split panels, square crop on the subject,
place an optional title cutout, write PNG sizes. Painterly art is not traced: one paint per shape over
thousands of loops is slower and worse than the pixels."""
from __future__ import annotations

import numpy as np
from PIL import Image, ImageDraw
from scipy import ndimage, signal

from . import segment
from .colour import srgb_to_oklab
from .types import Record

SIZES = (1024, 512, 256, 128, 64, 32, 16)
NO_BG_RMS = 0.08  # border RMS (Oklab) above which there is no background: measured 0.12-0.18 on paintings,
#                   <= 0.06 on flat or vignetted screens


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


def saliency(rgb: np.ndarray, n: int = 128) -> np.ndarray:
    """Where the subject probably is, as a map summing to 1 at n x n: spectral residual of Oklab L (Hou and
    Zhang 2007, no learned model) times a centre prior."""
    small = np.asarray(Image.fromarray((rgb * 255).astype(np.uint8)).resize((n, n), Image.BOX)) / 255
    spec = np.fft.fft2(srgb_to_oklab(small)[..., 0])
    logamp = np.log(np.abs(spec) + 1e-9)
    sr = np.abs(np.fft.ifft2(np.exp(logamp - ndimage.uniform_filter(logamp, 3) + 1j * np.angle(spec)))) ** 2
    yy, xx = np.mgrid[0:n, 0:n] / n - 0.5
    m = ndimage.gaussian_filter(sr, n / 40) * np.exp(-(xx ** 2 + yy ** 2) / (2 * 0.3 ** 2))
    return m / m.sum()


def cost_map(rgb: np.ndarray, n: int = 128) -> tuple[np.ndarray, np.ndarray]:
    """(focus, detail), each summing to 1 at n x n: what a title must not cover. Focus is saliency; detail is
    blurred gradient energy of Oklab L (busy texture behind lettering hurts legibility even off the subject)."""
    small = np.asarray(Image.fromarray((rgb * 255).astype(np.uint8)).resize((n, n), Image.BOX)) / 255
    lum = srgb_to_oklab(small)[..., 0]
    grad = ndimage.gaussian_filter(np.hypot(ndimage.sobel(lum, 0), ndimage.sobel(lum, 1)), n / 64)
    return saliency(rgb, n), grad / grad.sum()


def square(rgb: np.ndarray, rec: Record) -> np.ndarray:
    """Square crop of side min(w, h), slid along the long axis to hold the most
    saliency."""
    h, w = rgb.shape[:2]
    side = min(w, h)
    if w == h:
        return rgb
    sal = saliency(rgb)  # stretched to n x n: profile along the long axis, rescaled below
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
COVER_BUDGET = 0.12  # most of the cost map (focus + detail) a title may cover when choosing scale
# Disqualification: the best composite is still made, but judged not appropriate, with the reason.
# Coverage is a density: the share of the map under the title over the title's own area share. 1.0 means the
# title sits on content exactly as important as the image's average; above it, on what matters most.
FOCUS_LIMIT = 1.0  # subject density under the title
DETAIL_LIMIT = 1.0  # detail density under the title: lettering fights the texture
MIN_WIDTH = 0.5  # narrower than this share of the side and the title is too small to read
MIN_CONTRAST = 0.08  # mean Oklab lightness difference between the title and the art under it
SYM_WEIGHT = 0.25  # cost of horizontal asymmetry: offset from centre / half side, added to the covered cost
MAX_OFFSET = 0.05  # off-centre by more than this share of the side: flagged as breaking symmetry


def place(art: np.ndarray, title: np.ndarray, rec: Record, pos: str = "auto", margin: float = 0.04,
          n: int = 128) -> tuple[np.ndarray, dict]:
    """Composite the title over square art at a computed scale and position. For each width (largest first),
    the covered cost at every position is one FFT correlation of the cost map with the title's alpha; the first
    width whose best position covers at most COVER_BUDGET wins, at that position (ties lean to horizontal
    centre: asymmetry is costed by SYM_WEIGHT). If no width fits the budget, the least-covering (width, position) overall, flagged for review.
    `pos` top/bottom limits the title to that half. Returns (composite, verdict): the verdict judges the result
    against the disqualification limits and says why it is not appropriate, if it is not."""
    s = art.shape[0]
    focus, detail = cost_map(art, n)
    cost = 0.5 * focus + 0.5 * detail
    m = round(margin * n)
    trials = []
    for wf in WIDTHS:
        tw = round(n * wf)
        th = round(tw * title.shape[0] / title.shape[1])
        if th > n - 2 * m:
            continue
        alpha = _resize_rgba(title, tw, th)[..., 3]
        cover = signal.fftconvolve(cost, alpha[::-1, ::-1] / alpha.max(), "valid")  # [y, x] = top-left corner
        ys, xs = np.mgrid[0:cover.shape[0], 0:cover.shape[1]]
        allowed = (ys >= m) & (ys <= n - th - m) & (xs >= m) & (xs <= n - tw - m)
        if pos == "top":
            allowed &= ys + th / 2 <= n / 2
        elif pos == "bottom":
            allowed &= ys + th / 2 >= n / 2
        if not allowed.any():
            continue
        asym = SYM_WEIGHT * np.abs(xs + tw / 2 - n / 2) / (n / 2)  # icons read best centred
        score = np.where(allowed, cover + asym, np.inf)
        y, x = np.unravel_index(np.argmin(score), score.shape)
        trials.append({"width": wf, "cover": round(float(cover[y, x]), 3), "score": round(float(score[y, x]), 3),
                       "at": [round(float(x) / n, 3), round(float(y) / n, 3)]})
    fits = [t for t in trials if t["score"] <= COVER_BUDGET]
    best = fits[0] if fits else min(trials, key=lambda t: t["score"])
    tw = round(s * best["width"])
    th = round(tw * title.shape[0] / title.shape[1])
    x, y = min(round(best["at"][0] * s), s - tw), min(round(best["at"][1] * s), s - th)
    t = _resize_rgba(title, tw, th)
    out = art.copy()
    under = out[y:y + th, x:x + tw].copy()
    out[y:y + th, x:x + tw] = t[..., :3] * t[..., 3:] + under * (1 - t[..., 3:])
    # Verdict on the composite actually made.
    up = lambda mp: np.array(Image.fromarray((mp * mp.size / (s * s)).astype(np.float32), "F").resize((s, s), Image.BILINEAR))
    area = float(t[..., 3].sum()) / (s * s)  # what a uniform map would put under the title
    covered = {k: float((up(mp)[y:y + th, x:x + tw] * t[..., 3]).sum()) / area
               for k, mp in (("focus", focus), ("detail", detail))}  # density: 1 = as important as average
    solid = t[..., 3] > 0.5
    contrast = float(np.abs(srgb_to_oklab(t[..., :3])[..., 0] - srgb_to_oklab(under)[..., 0])[solid].mean())
    why = []
    if covered["focus"] > FOCUS_LIMIT:
        why.append(f"covers the subject: focus under the title is {covered['focus']:.2f}x the image average "
                   f"(limit {FOCUS_LIMIT:.1f}x)")
    if covered["detail"] > DETAIL_LIMIT:
        why.append(f"busy backdrop: detail under the title is {covered['detail']:.2f}x the image average "
                   f"(limit {DETAIL_LIMIT:.1f}x)")
    if best["width"] < MIN_WIDTH:
        why.append(f"only fits at {best['width']:.0%} width (minimum {MIN_WIDTH:.0%}): too small to read")
    offset = abs(x + tw / 2 - s / 2) / s
    if offset > MAX_OFFSET:
        why.append(f"off-centre by {offset:.0%} of the side to avoid the subject (limit {MAX_OFFSET:.0%}): breaks symmetry")
    if contrast < MIN_CONTRAST:
        why.append(f"lightness contrast {contrast:.2f} (minimum {MIN_CONTRAST}): title blends into the art")
    verdict = {"appropriate": not why, "why": why, "focus_covered": round(covered["focus"], 3),
               "detail_covered": round(covered["detail"], 3), "contrast": round(contrast, 3), "offset": round(offset, 3)}
    rec.note("title", f"placed at {best['width']:.0%} width, top-left {best['at']}" + ("" if not why else
             ": not appropriate"), mode=pos, width=best["width"], at=best["at"], budget=COVER_BUDGET,
             within_budget=bool(fits), verdict=verdict, trials=trials)
    return out, verdict


def to_png(rgb: np.ndarray, size: int) -> Image.Image:
    im = Image.fromarray(np.round(np.clip(rgb, 0, 1) * 255).astype(np.uint8))
    return im if im.width == size else im.resize((size, size), Image.LANCZOS)


def contact(rows: list[tuple[str, list[Image.Image], bool]], bg=(64, 64, 64)) -> Image.Image:
    """Review sheet: one row per variant, images at their real pixel size, bottom-aligned; rows judged not
    appropriate get a red frame."""
    pad = 12
    width = pad + max(sum(im.width + pad for im in ims) for _, ims, _ in rows)
    height = pad + sum(max(im.height for im in ims) + pad for _, ims, _ in rows)
    sheet = Image.new("RGB", (width, height), bg)
    y = pad
    draw = ImageDraw.Draw(sheet)
    for _, ims, flagged in rows:
        hmax, x = max(im.height for im in ims), pad
        for im in ims:
            sheet.paste(im.convert("RGB"), (x, y + hmax - im.height))
            if flagged:
                draw.rectangle([x - 4, y + hmax - im.height - 4, x + im.width + 3, y + hmax + 3], outline=(230, 40, 40), width=3)
            x += im.width + pad
        y += hmax + pad
    return sheet
