# Android icon pack builder (parked, work in progress)

An app that builds installable icon packs from your own images, or from icons sampled out of other installed
icon packs.

- **Mode A** patches a prebuilt template APK (500 `icon_slot_XXXX` drawables) on the device, injects
  `assets/appfilter.xml` and `assets/drawable.xml`, signs it with `apksig` (v1, v2 and v3) and installs it with
  `PackageInstaller`.
- **Mode B** pins per-app shortcuts with the mapped icon.

## Building

From this folder, with the Android SDK installed and no Gradle wrapper needed:

```
gradle generateTemplateIconPackApk    # creates the template APK and a local signing key (both git-ignored)
gradle :app:assembleDebug
```

## State

Not finished. The CI build was failing, so its workflow is parked here as
`android-build.yml` instead of running from `.github/workflows/`. The desktop pipeline is where the work is.
