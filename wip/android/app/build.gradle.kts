import java.io.File
import java.security.KeyStore
import java.security.PrivateKey

plugins {
    id("com.android.application")
    id("org.jetbrains.kotlin.android")
    id("org.jetbrains.kotlin.plugin.compose")
    id("com.google.devtools.ksp")
}

android {
    namespace = "com.image2icon"
    compileSdk = 35

    defaultConfig {
        applicationId = "com.image2icon"
        minSdk = 26
        targetSdk = 35
        versionCode = 1
        versionName = "1.0"
    }

    buildTypes {
        release {
            isMinifyEnabled = false
        }
    }
    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }
    kotlinOptions {
        jvmTarget = "17"
    }
    buildFeatures {
        compose = true
    }
    packaging {
        resources.excludes += setOf(
            "/META-INF/{AL2.0,LGPL2.1}",
            "META-INF/DEPENDENCIES"
        )
    }
}

dependencies {
    implementation("androidx.core:core-ktx:1.15.0")
    implementation("androidx.activity:activity-compose:1.9.3")
    implementation("androidx.lifecycle:lifecycle-viewmodel-compose:2.8.7")
    implementation("androidx.lifecycle:lifecycle-runtime-compose:2.8.7")
    implementation(platform("androidx.compose:compose-bom:2024.10.01"))
    implementation("androidx.compose.ui:ui")
    implementation("androidx.compose.ui:ui-graphics")
    implementation("androidx.compose.material3:material3")
    implementation("androidx.room:room-runtime:2.6.1")
    implementation("androidx.room:room-ktx:2.6.1")
    ksp("androidx.room:room-compiler:2.6.1")
    implementation("org.jetbrains.kotlinx:kotlinx-coroutines-android:1.9.0")
    implementation("io.coil-kt:coil-compose:2.7.0")
    implementation("com.android.tools.build:apksig:8.7.3")
}

// ---------------------------------------------------------------------------
// Template icon pack generation (runs aapt2 from the Android SDK build-tools).
// ---------------------------------------------------------------------------
val slotCount = 500
val placeholderPackage = "com.image2icon.pack.slot0000"
val assetsDir = layout.projectDirectory.dir("src/main/assets").asFile
val templateApk = File(assetsDir, "template_iconpack.apk")

fun slotName(i: Int) = "icon_slot_%04d".format(i)


tasks.register("generateSigningKey") {
    group = "image2icon"
    val keyFile = File(assetsDir, "pack_signing_key.pk8")
    val certFile = File(assetsDir, "pack_signing_cert.der")
    outputs.files(keyFile, certFile)
    doLast {
        assetsDir.mkdirs()
        val tmp = File(layout.buildDirectory.get().asFile, "signing").apply { mkdirs() }
        val p12 = File(tmp, "pack.p12")
        p12.delete()
        val keytool = File(System.getProperty("java.home"), "bin/keytool").absolutePath
        val pass = "image2icon"
        val proc = ProcessBuilder(
            keytool, "-genkeypair", "-alias", "pack", "-keyalg", "RSA", "-keysize", "2048",
            "-validity", "36500", "-dname", "CN=Image2Icon Pack, O=Image2Icon",
            "-storetype", "PKCS12", "-keystore", p12.absolutePath,
            "-storepass", pass, "-keypass", pass
        ).redirectErrorStream(true).start()
        val out = proc.inputStream.bufferedReader().readText()
        check(proc.waitFor() == 0) { "keytool failed: $out" }
        val ks = KeyStore.getInstance("PKCS12")
        p12.inputStream().use { ks.load(it, pass.toCharArray()) }
        val key = ks.getKey("pack", pass.toCharArray()) as PrivateKey
        keyFile.writeBytes(key.encoded)
        certFile.writeBytes(ks.getCertificate("pack").encoded)
    }
}

tasks.register("generateTemplateIconPackApk") {
    group = "image2icon"
    description = "Builds a dummy resource-only APK with $slotCount icon slots and copies it to assets."
    dependsOn("generateSigningKey")
    outputs.file(templateApk)
    doLast {
        val sdkDir = android.sdkDirectory
        val buildToolsDir = File(sdkDir, "build-tools/${android.buildToolsVersion}")
        val aapt2Name = if (System.getProperty("os.name").startsWith("Windows")) "aapt2.exe" else "aapt2"
        var aapt2 = File(buildToolsDir, aapt2Name)
        if (!aapt2.exists()) {
            aapt2 = File(sdkDir, "build-tools").listFiles()
                ?.sortedByDescending { it.name }
                ?.map { File(it, aapt2Name) }
                ?.firstOrNull { it.exists() }
                ?: error("aapt2 not found in $sdkDir/build-tools")
        }
        val androidJar = File(sdkDir, "platforms/android-35/android.jar")
        check(androidJar.exists()) { "Missing $androidJar (install platform android-35)" }

        val work = File(layout.buildDirectory.get().asFile, "template").apply {
            deleteRecursively(); mkdirs()
        }
        val resDir = File(work, "res/drawable-nodpi").apply { mkdirs() }
        File(work, "res/values").apply { mkdirs() }.resolve("strings.xml").writeText(
            """<?xml version="1.0" encoding="utf-8"?>
<resources><string name="app_name">Image2Icon Pack</string></resources>
"""
        )
        // Distinct 1x1 transparent PNG per slot is not needed; use a small transparent 8x8 PNG.
        val png = java.io.ByteArrayOutputStream().also {
            javax.imageio.ImageIO.write(
                java.awt.image.BufferedImage(8, 8, java.awt.image.BufferedImage.TYPE_INT_ARGB), "png", it
            )
        }.toByteArray()
        for (i in 1..slotCount) File(resDir, slotName(i) + ".png").writeBytes(png)

        File(work, "AndroidManifest.xml").writeText(
            """<?xml version="1.0" encoding="utf-8"?>
<manifest xmlns:android="http://schemas.android.com/apk/res/android"
    package="$placeholderPackage">
    <application android:hasCode="false" android:label="@string/app_name" android:icon="@drawable/icon_slot_0001">
        <activity android:name=".PackActivity" android:exported="true">
            <intent-filter><action android:name="org.adw.launcher.THEMES" /><category android:name="android.intent.category.DEFAULT" /></intent-filter>
            <intent-filter><action android:name="com.novalauncher.THEME" /><category android:name="android.intent.category.DEFAULT" /></intent-filter>
            <intent-filter><action android:name="com.teslacoilsw.launcher.THEME" /><category android:name="android.intent.category.DEFAULT" /></intent-filter>
            <intent-filter><action android:name="com.anddoes.launcher.THEME" /><category android:name="android.intent.category.DEFAULT" /></intent-filter>
        </activity>
    </application>
</manifest>
"""
        )
        fun run(vararg cmd: String) {
            val p = ProcessBuilder(*cmd).redirectErrorStream(true).start()
            val o = p.inputStream.bufferedReader().readText()
            check(p.waitFor() == 0) { "Command failed: ${cmd.joinToString(" ")}\n$o" }
        }
        val compiled = File(work, "compiled.zip")
        run(aapt2.absolutePath, "compile", "--dir", File(work, "res").absolutePath, "-o", compiled.absolutePath)
        val linked = File(work, "template.apk")
        run(
            aapt2.absolutePath, "link", "-o", linked.absolutePath, "-I", androidJar.absolutePath,
            "--manifest", File(work, "AndroidManifest.xml").absolutePath,
            "--min-sdk-version", "26", "--target-sdk-version", "35",
            "--version-code", "1", "--version-name", "1.0", "-0", ".arsc", "-0", ".png",
            compiled.absolutePath
        )
        assetsDir.mkdirs()
        linked.copyTo(templateApk, overwrite = true)
        logger.lifecycle("Template icon pack APK: ${templateApk} (${templateApk.length()} bytes)")
    }
}

tasks.matching { it.name == "preBuild" }.configureEach {
    dependsOn("generateTemplateIconPackApk")
}
