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
- **Theme**: follow the system, or choose light, dark or AMOLED black in Settings. Material You colors are an
  independent option (wallpaper colors on Android 12+).
- **Launcher shortcuts**: in Nova, long-press a shortcut, choose **Edit**, tap its icon, then select **Gallery apps →
  Image2Icon icons**. Choose an imported icon, finish cropping, and save the shortcut. This changes individual
  shortcuts; Image2Icon does not provide an automatically applied whole-launcher icon pack.

## Building

```
gradle :app:assembleDebug      # Gradle 8.10+, JDK 17, Android SDK platform 35
```

CI (`.github/workflows/android-build.yml`) builds and uploads the debug APK, signed with the debug key.

With an emulator or device connected, run the Android regression tests with
`gradle :app:connectedDebugAndroidTest`.

The release build is not automatically signed. Use Android Studio's **Build → Generate Signed Bundle / APK**
with your own release keystore; keep the keystore and its passwords out of the repository and back them up securely.
A release signed with a different key cannot update a debug installation.

## Development status

Whicons import and individual Nova shortcut selection have been exercised on an Android 15 emulator. Regression
tests cover SVG-derived export framing, invalid numeric pack entries and appearance preference persistence and
migration. Launcher-wide icon-pack application remains future work; the current picker changes one shortcut at a time.

## Limits

SVG export of a raster icon embeds the PNG in an SVG wrapper rather than tracing it; the desktop tracer is not
ported. Packs that do not publish a readable `drawable.xml` / `appfilter.xml` cannot be browsed.
