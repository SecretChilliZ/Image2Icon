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


def make_mono(img: Image.Image, color: int) -> Image.Image:
    alpha = (np.clip(_mono_alpha(img), 0, 1) * 255).astype(np.uint8)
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
    mono: bool = True,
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
