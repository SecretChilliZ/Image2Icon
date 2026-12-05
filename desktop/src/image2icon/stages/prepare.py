"""Stage 1: scaling, background removal, alpha cleanup, rotation and alignment."""
from __future__ import annotations

from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter
from scipy import ndimage

from ..project import MIN_SIZE, Project


def _remove_flat_background(img: Image.Image, tolerance: int = 24) -> Image.Image:
    """Make the border-connected region close to the median border colour transparent.

    Matching is done on a median-filtered copy so noise/JPEG artefacts don't stop the fill.
    """
    img = img.convert("RGBA")
    arr = np.array(img)
    if arr[..., 3].min() == 0:  # already has transparency
        return img
    border = np.concatenate([arr[0], arr[-1], arr[:, 0], arr[:, -1]])[:, :3]
    bg = np.median(border, axis=0)
    smooth = np.array(img.convert("RGB").filter(ImageFilter.MedianFilter(5))).astype(np.float32)
    near = (np.abs(smooth - bg).max(axis=2) <= tolerance).astype(np.uint8) * 255
    mask = Image.fromarray(near, "L").copy()  # fromarray buffers are read-only; floodfill needs a writable copy
    w, h = mask.size
    for seed in ((0, 0), (w - 1, 0), (0, h - 1), (w - 1, h - 1)):
        if mask.getpixel(seed) == 255:
            ImageDraw.floodfill(mask, seed, 128)
    arr[np.array(mask) == 128, 3] = 0
    return Image.fromarray(arr, "RGBA")


def _bg_models(small: np.ndarray):
    """Candidate background models for a (h, w, 3) image: flat, per-row or per-column gradient."""
    border = np.concatenate([small[0], small[-1], small[:, 0], small[:, -1]])
    return {
        "const": np.median(border, axis=0)[None, None, :],
        "rows": np.median(small, axis=1)[:, None, :],
        "cols": np.median(small, axis=0)[None, :, :],
    }


def _border_bg(near: np.ndarray) -> np.ndarray:
    """Pixels of `near` that belong to components touching the image border."""
    labels, _ = ndimage.label(near)
    edge = np.unique(np.concatenate([labels[0], labels[-1], labels[:, 0], labels[:, -1]]))
    return np.isin(labels, edge[edge > 0])


def remove_background(
    img: Image.Image, tolerance: int = 24, main_subject: bool = False, gap: float = 0.015
) -> Image.Image:
    """Cut the subject out of its background, including smooth gradient backgrounds.

    The background is modelled as flat, per-row or per-column (whichever leaves the least
    foreground), only border-connected background is removed so enclosed highlights survive,
    edges get a soft alpha ramp with the background colour removed, and the result is cropped
    to the subject. With `main_subject`, only the largest cluster of foreground is kept
    (clusters closer than `gap` of the longer side are merged), dropping captions and rules.
    """
    img = img.convert("RGBA")
    if np.array(img.getchannel("A")).min() == 0:
        return img
    scale = min(1.0, 1024 / max(img.size))
    small_img = img.convert("RGB").resize(
        (max(1, round(img.width * scale)), max(1, round(img.height * scale))), Image.BOX
    )
    small = np.array(small_img).astype(np.float32)
    best = None
    for name, model in _bg_models(small).items():
        fg = ~_border_bg(np.abs(small - model).max(axis=2) <= tolerance)
        if best is None or fg.mean() < best[2].mean():
            best = (name, model, fg)
    name, model, fg = best
    if fg.mean() > 0.6 or not fg.any():
        return _remove_flat_background(img, tolerance)

    if main_subject:
        r = max(1, int(round(gap * max(fg.shape))))
        grown = ndimage.binary_dilation(fg, iterations=r)
        labels, n = ndimage.label(grown)
        sizes = ndimage.sum(fg, labels, range(1, n + 1))
        fg = fg & (labels == 1 + int(np.argmax(sizes)))
    ys, xs = np.where(fg)
    pad = max(2, int(0.01 * max(fg.shape)))
    x0, x1 = max(0, xs.min() - pad), min(fg.shape[1], xs.max() + pad + 1)
    y0, y1 = max(0, ys.min() - pad), min(fg.shape[0], ys.max() + pad + 1)
    box = tuple(int(round(v / scale)) for v in (x0, y0, x1, y1))
    box = (box[0], box[1], min(img.width, box[2]), min(img.height, box[3]))
    crop = np.array(img.crop(box)).astype(np.float32)
    ch, cw = crop.shape[:2]

    if name == "rows":
        ys_full = np.arange(box[1], box[3]) * scale
        full = np.stack([np.interp(ys_full, np.arange(model.shape[0]) + 0.5, model[:, 0, c])
                         for c in range(3)], axis=-1)[:, None, :]
    elif name == "cols":
        full = np.stack([np.interp(np.arange(box[0], box[2]) * scale, np.arange(model.shape[1]) + 0.5, model[0, :, c])
                         for c in range(3)], axis=-1)[None, :, :]
    else:
        full = model
    dist = np.abs(crop[..., :3] - full).max(axis=2)

    bgc = _border_bg(dist <= tolerance)
    ring = ndimage.binary_dilation(bgc, iterations=3) & ~bgc
    alpha = np.where(bgc, 0.0, 1.0)
    alpha[ring] = np.clip((dist[ring] - tolerance) / tolerance, 0, 1)
    if main_subject:
        keep = np.array(
            Image.fromarray((fg * 255).astype(np.uint8), "L")
            .crop((x0, y0, x1, y1))
            .resize((cw, ch), Image.NEAREST)
        ) > 127
        keep = ndimage.binary_dilation(keep, iterations=max(2, int(0.004 * max(cw, ch))))
        alpha[~keep] = 0
    # Remove the background's contribution from soft edge pixels.
    soft = (alpha > 0) & (alpha < 1)
    a = np.maximum(alpha[soft], 0.05)[:, None]
    bgb = np.broadcast_to(full, crop[..., :3].shape)[soft]
    crop[..., :3][soft] = np.clip((crop[..., :3][soft] - (1 - a) * bgb) / a, 0, 255)
    crop[..., 3] = alpha * 255
    return Image.fromarray(crop.astype(np.uint8), "RGBA")


def clean_alpha(img: Image.Image, threshold: int = 8) -> Image.Image:
    arr = np.array(img.convert("RGBA"))
    arr[arr[..., 3] < threshold] = 0
    return Image.fromarray(arr, "RGBA")


def align_square(img: Image.Image, size: int, padding: float) -> Image.Image:
    """Trim to content, centre on a square transparent canvas and scale up without loss."""
    bbox = img.getchannel("A").getbbox()
    if bbox:
        img = img.crop(bbox)
    inner = max(1, round(size * (1 - 2 * padding)))
    scale = inner / max(img.size)
    new = (max(1, round(img.width * scale)), max(1, round(img.height * scale)))
    img = img.resize(new, Image.LANCZOS)
    canvas = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    canvas.paste(img, ((size - new[0]) // 2, (size - new[1]) // 2), img)
    return canvas


def prepare(
    project: Project,
    source: str | Path,
    *,
    size: int = MIN_SIZE,
    remove_bg: bool = False,
    tolerance: int = 24,
    main_subject: bool = False,
    rotate: float = 0.0,
    padding: float = 0.06,
    align: bool = True,
) -> Path:
    if size < MIN_SIZE:
        raise ValueError(f"size must be at least {MIN_SIZE}")
    img = Image.open(source)
    img.load()
    img = img.convert("RGBA")
    if remove_bg or main_subject:
        img = remove_background(img, tolerance, main_subject)
    img = clean_alpha(img)
    if rotate:
        img = img.rotate(rotate, resample=Image.BICUBIC, expand=True)
    if align:
        img = align_square(img, size, padding)
    elif img.width < size or img.height < size:
        img = img.resize((max(size, img.width), max(size, img.height)), Image.LANCZOS)
    out = project.path("prepared.png")
    img.save(out)
    project.set("prepare", {"source": str(source), "file": out.name, "size": list(img.size)})
    return out
