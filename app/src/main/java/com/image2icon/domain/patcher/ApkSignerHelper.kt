package com.image2icon.domain.patcher

import android.content.Context
import com.android.apksig.ApkSigner
import java.io.File
import java.security.KeyFactory
import java.security.PrivateKey
import java.security.cert.CertificateFactory
import java.security.cert.X509Certificate
import java.security.spec.PKCS8EncodedKeySpec

/** Signs APKs on-device with the key + certificate bundled in assets (v1 + v2 + v3). */
class ApkSignerHelper(private val context: Context) {

    private fun loadKey(): PrivateKey {
        val bytes = context.assets.open(KEY_ASSET).use { it.readBytes() }
        return KeyFactory.getInstance("RSA").generatePrivate(PKCS8EncodedKeySpec(bytes))
    }

    private fun loadCert(): X509Certificate =
        context.assets.open(CERT_ASSET).use {
            CertificateFactory.getInstance("X.509").generateCertificate(it) as X509Certificate
        }

    fun sign(input: File, output: File) {
        output.delete()
        val signer = ApkSigner.SignerConfig.Builder("image2icon", loadKey(), listOf(loadCert())).build()
        ApkSigner.Builder(listOf(signer))
            .setInputApk(input)
            .setOutputApk(output)
            .setMinSdkVersion(26)
            .setV1SigningEnabled(true)
            .setV2SigningEnabled(true)
            .setV3SigningEnabled(true)
            .build()
            .sign()
    }

    companion object {
        const val KEY_ASSET = "pack_signing_key.pk8"
        const val CERT_ASSET = "pack_signing_cert.der"
    }
}
