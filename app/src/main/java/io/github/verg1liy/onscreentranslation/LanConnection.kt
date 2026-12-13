package io.github.verg1liy.onscreentranslation

import org.json.JSONObject
import java.security.MessageDigest
import java.security.cert.CertificateException
import java.security.cert.X509Certificate
import java.util.Base64
import javax.net.ssl.SSLContext
import javax.net.ssl.SSLSocketFactory
import javax.net.ssl.X509TrustManager

internal class LanConnection private constructor(
    private val ip: String,
    private val port: Int,
    private val token: String,
    private val fingerprint: ByteArray
) {
    val endpoint: ModelEndpoint
        get() = ModelEndpoint("https://$ip:$port/v1/caption", "pc", token)

    fun socketFactory(): SSLSocketFactory {
        val pairedServer = object : X509TrustManager {
            override fun checkServerTrusted(chain: Array<out X509Certificate>, authType: String) {
                val cert = chain.firstOrNull() ?: throw CertificateException("Missing server certificate")
                cert.checkValidity()
                val actual = MessageDigest.getInstance("SHA-256").digest(cert.encoded)
                if (!MessageDigest.isEqual(fingerprint, actual)) {
                    throw CertificateException("Server certificate differs from pairing code")
                }
            }

            override fun checkClientTrusted(chain: Array<out X509Certificate>, authType: String) {
                throw CertificateException("Client certificates are not used")
            }

            override fun getAcceptedIssuers(): Array<X509Certificate> = emptyArray()
        }
        // Keep HTTPS hostname verification enabled. This trust rule applies only to the paired PC.
        return SSLContext.getInstance("TLS").apply {
            init(null, arrayOf(pairedServer), null)
        }.socketFactory
    }

    companion object {
        fun parse(code: String): LanConnection? {
            if (code.length > 512 || !code.startsWith("OST1.")) return null
            return runCatching {
                val data = Base64.getUrlDecoder().decode(code.substringAfter('.'))
                val value = JSONObject(data.toString(Charsets.UTF_8))
                val ip = value.getString("ip")
                val port = value.getInt("port")
                val token = value.getString("token")
                val hex = value.getString("sha256")
                require(isPrivateIpv4(ip) && port in 1..65535)
                require(token.matches(Regex("[A-Za-z0-9_-]{32}")))
                require(hex.matches(Regex("[a-fA-F0-9]{64}")))
                val fingerprint = hex.chunked(2).map { it.toInt(16).toByte() }.toByteArray()
                LanConnection(ip, port, token, fingerprint)
            }.getOrNull()
        }

        private fun isPrivateIpv4(ip: String): Boolean {
            val parts = ip.split('.').mapNotNull { it.toIntOrNull() }
            if (parts.size != 4 || parts.any { it !in 0..255 } || parts.joinToString(".") != ip) return false
            return parts[0] == 10 || parts[0] == 127 ||
                (parts[0] == 172 && parts[1] in 16..31) ||
                (parts[0] == 192 && parts[1] == 168)
        }
    }
}
