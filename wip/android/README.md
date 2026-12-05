# Image2Icon for Android

One app, one icon pack. Every icon lives in a single tagged library and is found by what it depicts, not by
which app it is for.

- **Upload** PNG, ICO and SVG (SVG sources are kept so large exports stay sharp). Art is trimmed and squared on its
  subject (the Android port of the desktop square-crop step) into a 512 px master.
- **Tags and search**: name, tag or pack name. File-name tags are suggested; you can add your own. Share-sheet or
  `adb` imports can pass tags (`com.image2icon.TAGS`) so an agent can tag automatically.
- **Import from other icon packs** (Delta, Whicons, Flight…): they are read through `drawable.xml` /
  `appfilter.xml`, and filed under the source pack's name. Nothing is back-tagged.
- **Export** any selection as a zip in any mix of PNG, ICO, SVG and WebP at chosen sizes.
- **Theme**: monochrome by default, Material You optional (Settings).

## Building

```
gradle :app:assembleDebug      # Gradle 8.10+, JDK 17, Android SDK platform 35
```

CI (`.github/workflows/android-build.yml`) builds and uploads the debug APK, signed with the debug key.

## Limits

SVG export of a raster icon embeds the PNG in an SVG wrapper rather than tracing it; the desktop tracer is not
ported. Packs that do not publish a readable `drawable.xml` / `appfilter.xml` cannot be browsed.
