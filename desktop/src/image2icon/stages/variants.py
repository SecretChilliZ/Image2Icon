"""Stage 3: size gate, light/dark variants, optional contrast border, .icon preview, review gate."""
from __future__ import annotations

import numpy as np
from PIL import Image, ImageFilter

from ..project import MIN_SIZE, Project, StageError


def _mono_alpha(img: Image.Image) -> np.ndarray:
    """Ink mask: alpha if the image has transparency, otherwise darkness (flat dark-on-light art)."""
    arr = np.array(img.convert("RGBA")).astype(np.float32)
    alpha = arr[..., 3] / 255.0
    if alpha.min() < 0.99:
        return alpha
    lum = (0.299 * arr[..., 0] + 0.587 * arr[..., 1] + 0.114 * arr[..., 2]) / 255.0
    return 1.0 - lum


def _otsu(values: np.ndarray) -> float:
    hist, edges = np.histogram(values, bins=64, range=(0, 1))
    p = hist / max(1, hist.sum())
    centers = (edges[:-1] + edges[1:]) / 2
    w0 = np.cumsum(p)
    m0 = np.cumsum(p * centers)
    mt = m0[-1]
    with np.errstate(divide="ignore", invalid="ignore"):
        between = (mt * w0 - m0) ** 2 / (w0 * (1 - w0))
    return float(centers[np.nanargmax(np.nan_to_num(between))])


def _detail_holes(img: Image.Image) -> np.ndarray | None:
    """Mask of interior detail (e.g. a gear's hole) that contrasts strongly with the main body.

    The majority luminance class of the opaque pixels is the ink; the minority class is a hole.
    Thin anti-aliasing halos are removed by a morphological opening.
    """
    arr = np.array(img.convert("RGBA")).astype(np.float32)
    opaque = arr[..., 3] > 127
    if opaque.sum() < 100:
        return None
    lum = (0.299 * arr[..., 0] + 0.587 * arr[..., 1] + 0.114 * arr[..., 2]) / 255.0
    vals = lum[opaque]
    thr = _otsu(vals)
    low, high = vals[vals <= thr], vals[vals > thr]
    if len(low) == 0 or len(high) == 0 or abs(high.mean() - low.mean()) < 0.4:
        return None
    hole_is_high = len(low) >= len(high)
    holes = opaque & ((lum > thr) if hole_is_high else (lum <= thr))
    m = Image.fromarray((holes * 255).astype(np.uint8), "L")
    m = m.filter(ImageFilter.MinFilter(9)).filter(ImageFilter.MaxFilter(9))
    holes = np.array(m) > 127
    return holes if holes.sum() > 0.01 * opaque.sum() else None


def make_mono(img: Image.Image, color: int) -> Image.Image:
    ink = _mono_alpha(img)
    holes = _detail_holes(img) if np.array(img.convert("RGBA"))[..., 3].min() < 255 else None
    if holes is not None:
        ink = np.where(holes, 0.0, ink)
    # Smooth ragged edges (JPEG artefacts, upscaling) before tracing.
    smooth = Image.fromarray((np.clip(ink, 0, 1) * 255).astype(np.uint8), "L").filter(ImageFilter.GaussianBlur(3))
    alpha = np.where(np.array(smooth) > 127, 255, 0).astype(np.uint8)
    out = np.zeros(alpha.shape + (4,), np.uint8)
    out[..., :3] = color
    out[..., 3] = alpha
    return Image.fromarray(out, "RGBA")


def add_border(img: Image.Image, width: int, color: int) -> Image.Image:
    """Outline in `color` around the opaque content, drawn behind the artwork."""
    alpha = img.getchannel("A")
    grown = alpha.filter(ImageFilter.MaxFilter(2 * width + 1))
    border = Image.new("RGBA", img.size, (color, color, color, 0))
    border.putalpha(grown)
    return Image.alpha_composite(border, img)


def build_variants(
    project: Project,
    *,
    mono: bool = False,
    border: int = 0,
    icon_size: int = 1024,
) -> dict:
    if icon_size not in (512, 1024):
        raise ValueError("icon_size must be 512 or 1024")
    prep = project.require("prepare", "image2icon prepare")
    enh = project.get("enhance")
    src = project.path((enh or prep)["file"])
    img = Image.open(src).convert("RGBA")
    if min(img.size) < MIN_SIZE:
        raise StageError(f"image is {img.width}x{img.height}; at least {MIN_SIZE}x{MIN_SIZE} is required")

    if mono:
        light, dark = make_mono(img, 0), make_mono(img, 255)
    else:
        light, dark = img, img.copy()
    if border:
        light = add_border(light, border, 255)
        dark = add_border(dark, border, 0)

    files = {}
    for theme, variant in (("light", light), ("dark", dark)):
        full = project.path(f"variant_{theme}.png")
        variant.save(full)
        preview = variant.resize((icon_size, icon_size), Image.LANCZOS)
        icon = project.path(f"preview_{theme}.icon")
        preview.save(icon, format="PNG")  # .icon preview is PNG-encoded
        files[theme] = {"png": full.name, "icon": icon.name}

    info = {"mono": mono, "border": border, "icon_size": icon_size, "files": files}
    project.set("variants", info)
    project.set("approved", False)
    return info


def approve(project: Project, approved: bool = True) -> None:
    project.require("variants", "image2icon variants")
    project.set("approved", approved)
