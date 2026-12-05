# Image2Icon

Android app that builds installable icon packs from your own images or icons sampled from other installed icon packs.

* **Mode A** – patches a prebuilt template APK (500 `icon_slot_XXXX` drawables) on-device, injects `assets/appfilter.xml` / `assets/drawable.xml`, signs it with `apksig` (v1+v2+v3) and installs it via `PackageInstaller`.
* **Mode B** – pins per-app shortcuts with the mapped icon.

## Building

CI (`.github/workflows/android-build.yml`) runs `gradle generateTemplateIconPackApk` (uses `aapt2` from the SDK to create `app/src/main/assets/template_iconpack.apk` plus a signing key) and then `:app:assembleDebug`, and uploads `app-debug.apk` as an artifact. No Gradle wrapper jar is required.

## Desktop pipeline (Windows / macOS / Linux)

`desktop/` is being rebuilt as a geometric vectoriser: sub-pixel contours, primitive fitting (lines, arcs, symmetry, uniform strokes), a small gradient budget, one geometry with light/dark palettes, and hinted small sizes, all checked by an rsvg-based quality harness. No AI in the core.

The first pipeline (potrace + fitted gradients) and its full dev trail live on the `legacy/desktop-v1` branch.

Usage, from `desktop/` with `PYTHONPATH=src` (or installed, as `image2icon`):

```
python3 -m image2icon.cli analyse IMAGE...              # how each image would be treated
python3 -m image2icon.cli convert LOGO.png              # flat graphics -> SVG per subject (+ score, record)
python3 -m image2icon.cli icon ART... --title LOGO.png  # full-bleed art -> PNG sizes, .ico, .svg, contact sheet
```

`icon` places the title where it covers the least subject and detail, always centred. It judges the result and,
when the intact title is not appropriate, tries the title's own lines (split or alone) under the same limits.
Every decision and its reasons go to `record.json`. The art stays raster (finished per size: gamma-correct resize,
halo-free sharpening). In the SVG the title is vector.

The same functions are an MCP server (`python3 -m image2icon.mcp_server`, needs the `mcp` package;
`.mcp.json` registers it for Claude Code in this repo): `analyse`, `make_icons`, `convert_to_svg`,
`score_svg`, `view`.
