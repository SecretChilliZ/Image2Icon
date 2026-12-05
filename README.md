# Image2Icon

Android app that builds installable icon packs from your own images or icons sampled from other installed icon packs.

* **Mode A** – patches a prebuilt template APK (500 `icon_slot_XXXX` drawables) on-device, injects `assets/appfilter.xml` / `assets/drawable.xml`, signs it with `apksig` (v1+v2+v3) and installs it via `PackageInstaller`.
* **Mode B** – pins per-app shortcuts with the mapped icon.

## Building

CI (`.github/workflows/android-build.yml`) runs `gradle generateTemplateIconPackApk` (uses `aapt2` from the SDK to create `app/src/main/assets/template_iconpack.apk` plus a signing key) and then `:app:assembleDebug`, and uploads `app-debug.apk` as an artifact. No Gradle wrapper jar is required.

## Desktop pipeline (Windows / macOS / Linux)

`desktop/` contains a Python CLI that turns a PNG (or other raster) into a multi-size, light/dark SVG icon:

1. **prepare** – lossless-quality upscale to ≥1024px, optional background removal, alpha cleanup, rotation, centring.
2. **enhance** *(optional, experimental)* – pluggable providers (`api`: `IMAGE2ICON_API_URL`, `cli`: `IMAGE2ICON_EDIT_CMD` template such as `photocraft ... {input} {output} {prompt}`) for AI edits and tagging; failures are skipped, never fatal.
3. **variants** – requires ≥1024px; colour-preserving light/dark variants (`--mono` for black/white symbolic glyphs), optional contrast border, `.icon` previews (PNG-encoded, 1024 or 512) and a review gate.
4. **package** – one `icon.svg` holding 512/256/128/64/32/16 symbols with light/dark switching via `prefers-color-scheme`, plus standalone light/dark SVGs and per-size PNGs.
5. **finish** – strips metadata, stamps tags, saves to the internal SQLite store (`IMAGE2ICON_HOME`) and/or exports.

Curves are fitted by the external **potrace** binary (required: `apt install potrace` / `brew install potrace`); `--main-subject` cuts out the largest subject (e.g. wordmarks on wallpapers). Verify renders with `rsvg-convert`.

```
pip install -e desktop
image2icon run logo.png --remove-bg --export ~/icons      # prompts at the review gate; --yes skips it
image2icon prepare logo.png --project work && image2icon variants --project work && image2icon review --project work --approve
```
