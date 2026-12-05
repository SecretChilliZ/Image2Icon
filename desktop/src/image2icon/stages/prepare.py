"""Stage 1: scaling, background removal, alpha cleanup, rotation and alignment."""
from __future__ import annotations

from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

from ..project import MIN_SIZE, Project


def remove_background(img: Image.Image, tolerance: int = 24) -> Image.Image:
    """Flood-fill from the corners, making pixels close to the corner colour transparent."""
    img = img.convert("RGBA")
    w, h = img.size
    for seed in ((0, 0), (w - 1, 0), (0, h - 1), (w - 1, h - 1)):
        if img.getpixel(seed)[3] == 0:
            continue
        ImageDraw.floodfill(img, seed, (0, 0, 0, 0), thresh=tolerance)
    return img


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
    rotate: float = 0.0,
    padding: float = 0.06,
    align: bool = True,
) -> Path:
    if size < MIN_SIZE:
        raise ValueError(f"size must be at least {MIN_SIZE}")
    img = Image.open(source)
    img.load()
    img = img.convert("RGBA")
    if remove_bg:
        img = remove_background(img, tolerance)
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
