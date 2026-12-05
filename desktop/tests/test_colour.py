import numpy as np

from image2icon.colour import contrast, oklab_to_srgb, srgb_to_oklab


def test_oklab_reference_points():
    assert np.allclose(srgb_to_oklab([1, 1, 1]), [1, 0, 0], atol=1e-4)
    assert np.allclose(srgb_to_oklab([0, 0, 0]), [0, 0, 0], atol=1e-6)


def test_round_trip():
    rgb = np.random.default_rng(0).random((100, 3))
    assert np.allclose(oklab_to_srgb(srgb_to_oklab(rgb)), rgb, atol=1e-6)


def test_contrast():
    assert np.isclose(contrast([1, 1, 1], [0, 0, 0]), 21)
    assert np.isclose(contrast([0.5, 0.5, 0.5], [0.5, 0.5, 0.5]), 1)
