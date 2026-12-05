"""Final clarity for raster icons: gamma-correct downscale, then sharpening of lightness, clamped to each pixel's
3x3 range so it steepens edges without ever adding a halo, plus mild clarity (local contrast) at large sizes.
Parameters depend only on the output size."""
from __future__ import annotations

import numpy as np
from PIL import Image
from scipy import ndimage

from .colour import oklab_to_srgb, srgb_to_oklab, to_linear, to_srgb_gamma


def downscale(rgb: np.ndarray, size: int) -> np.ndarray:
    """Square sRGB float image -> size x size, resampled in linear light (highlights keep their brightness)."""
    if rgb.shape[0] == size and rgb.shape[1] == size:
        return rgb
    lin = to_linear(np.clip(rgb, 0, 1))
    out = np.dstack([np.asarray(Image.fromarray(lin[..., c].astype(np.float32), "F").resize((size, size), Image.LANCZOS))
                     for c in range(3)])
    return np.clip(to_srgb_gamma(np.clip(out, 0, 1)), 0, 1)


def _amount(size: int) -> float:
    """Sharpening strength: small icons need more (0.8 at 16 px) than large ones (0.25 at 1024 px)."""
    t = np.clip((np.log2(size) - 4) / 6, 0, 1)
    return float(0.8 + (0.25 - 0.8) * t)


def acutance(rgb: np.ndarray) -> float:
    """Mean lightness gradient: a plain sharpness measure for before/after."""
    lum = srgb_to_oklab(rgb)[..., 0]
    return float(np.hypot(ndimage.sobel(lum, 0), ndimage.sobel(lum, 1)).mean())


def sharpen(rgb: np.ndarray, size: int) -> np.ndarray:
    lab = srgb_to_oklab(np.clip(rgb, 0, 1))
    lum = lab[..., 0]
    sharp = lum + _amount(size) * (lum - ndimage.gaussian_filter(lum, 0.7))
    sharp = np.clip(sharp, ndimage.minimum_filter(lum, 3), ndimage.maximum_filter(lum, 3))  # no halos
    if size >= 256:  # clarity: gentle local contrast at a scale of size/100 px, bounded
        sharp += np.clip(0.15 * (lum - ndimage.gaussian_filter(lum, size / 100)), -0.03, 0.03)
    lab[..., 0] = np.clip(sharp, 0, 1)
    return np.clip(oklab_to_srgb(lab), 0, 1)


def finish(rgb: np.ndarray, size: int) -> np.ndarray:
    """Downscale (if needed) and sharpen for this output size."""
    return sharpen(downscale(rgb, size), size)
