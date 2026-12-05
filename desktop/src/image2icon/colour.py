"""Colour maths: sRGB <-> linear <-> Oklab, and WCAG contrast. Arrays are float, sRGB in 0..1."""
from __future__ import annotations

import numpy as np

_M1 = np.array([[0.4122214708, 0.5363325363, 0.0514459929],
                [0.2119034982, 0.6806995451, 0.1073969566],
                [0.0883024619, 0.2817188376, 0.6299787005]])
_M2 = np.array([[0.2104542553, 0.7936177850, -0.0040720468],
                [1.9779984951, -2.4285922050, 0.4505937099],
                [0.0259040371, 0.7827717662, -0.8086757660]])


def to_linear(srgb):
    s = np.asarray(srgb, float)
    return np.where(s <= 0.04045, s / 12.92, ((s + 0.055) / 1.055) ** 2.4)


def to_srgb_gamma(lin):
    v = np.clip(np.asarray(lin, float), 0, 1)
    return np.where(v <= 0.0031308, v * 12.92, 1.055 * v ** (1 / 2.4) - 0.055)


def srgb_to_oklab(srgb):
    lms = to_linear(srgb) @ _M1.T
    return np.cbrt(lms) @ _M2.T


def oklab_to_srgb(lab):
    lms = (np.asarray(lab, float) @ np.linalg.inv(_M2).T) ** 3
    return to_srgb_gamma(lms @ np.linalg.inv(_M1).T)


def luminance(srgb):
    return to_linear(srgb) @ np.array([0.2126, 0.7152, 0.0722])


def contrast(a, b):
    """WCAG contrast ratio between sRGB colours (broadcasts)."""
    la, lb = luminance(a), luminance(b)
    return (np.maximum(la, lb) + 0.05) / (np.minimum(la, lb) + 0.05)
