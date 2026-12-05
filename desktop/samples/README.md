# Samples

- `user/` – real inputs supplied while developing: `wallpaper_chilliz.png` (gradient wordmark on a gradient wallpaper; use `--main-subject --tolerance 60`), `iceraven_logo.png` (colour logo; good Whicons-style white glyph test), `ncef-iso.tar.gz` (LLM-generated 3x3 brain sheet: example of poor tracing – stair-steps, cropped cells, garbled text) and `antigravity_icons.zip` (LLM-generated colour set: the quality benchmark, smooth silhouette with native gradients).
- `generated/` – 10 synthetic icons in mixed formats (png/jpg/jpeg/bmp/webp/tiff) for regression checks.
- `tools/` – scratch scripts used for testing (`gen2.py` makes the generated set, `cmp.py`/`agrun.sh`/`fit.py` build comparisons). Paths inside are `/tmp/i2i-test` specific.
