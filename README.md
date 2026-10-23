# Image2Icon

Android app that builds installable icon packs from your own images or icons sampled from other installed icon packs.

* **Mode A** – patches a prebuilt template APK (500 `icon_slot_XXXX` drawables) on-device, injects `assets/appfilter.xml` / `assets/drawable.xml`, signs it with `apksig` (v1+v2+v3) and installs it via `PackageInstaller`.
* **Mode B** – pins per-app shortcuts with the mapped icon.

## Building

CI (`.github/workflows/android-build.yml`) runs `gradle generateTemplateIconPackApk` (uses `aapt2` from the SDK to create `app/src/main/assets/template_iconpack.apk` plus a signing key) and then `:app:assembleDebug`, and uploads `app-debug.apk` as an artifact. No Gradle wrapper jar is required.
