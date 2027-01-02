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
    val manualIp: String,
    private val port: Int,
    private val token: String,
    private val fingerprint: ByteArray,
    private val pinPublicKey: Boolean
) {
    fun resolve() = ModelEndpoint("https://$manualIp:$port/v1/caption", "pc", token)

    // Persist only the credential issued by the pinned PC, never the invitation.
    fun savedCode(credential: String): String {
        require(SECRET.matches(credential))
        val data = JSONObject().put("key", fingerprint.joinToString("") { "%02x".format(it.toInt() and 255) })
            .put("token", credential).toString().toByteArray(Charsets.UTF_8)
        return "OST2." + Base64.getUrlEncoder().withoutPadding().encodeToString(data)
    }

    fun socketFactory(): SSLSocketFactory {
        val pairedServer = object : X509TrustManager {
            override fun checkServerTrusted(chain: Array<out X509Certificate>, authType: String) {
                val cert = chain.firstOrNull() ?: throw CertificateException("Missing server certificate")
                cert.checkValidity()
                val pinned = if (pinPublicKey) cert.publicKey.encoded else cert.encoded
                val actual = MessageDigest.getInstance("SHA-256").digest(pinned)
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
        private const val VERSION = "OST2"
        private val HEX_256 = Regex("[a-fA-F0-9]{64}")

        private val SECRET = Regex("[A-Za-z0-9_-]{32}")
        fun invitation(code: String): LanConnection? {
            if (code.length > 128) return null
            val parts = code.split(':')
            if (parts.size != 4 || parts[0] != "OST3") return null
            val (_, ip, pin, ticket) = parts
            if (!isPrivateIpv4(ip) || ip.startsWith("127.") || !HEX_256.matches(pin) || !SECRET.matches(ticket)) return null
            return LanConnection(ip, 8443, ticket, pin.hexBytes(), true)
        }

        fun parse(code: String, fallbackIp: String = ""): LanConnection? {
            val pinPublicKey = code.startsWith("$VERSION.")
            if (code.length > 512 || (!pinPublicKey && !code.startsWith("OST1."))) return null
            return runCatching {
                val data = Base64.getUrlDecoder().decode(code.substringAfter('.'))
                val value = JSONObject(data.toString(Charsets.UTF_8))
                val ip = if (pinPublicKey) fallbackIp else value.getString("ip")
                val port = if (pinPublicKey) 8443 else value.getInt("port")
                val token = value.getString("token")
                val hex = value.getString(if (pinPublicKey) "key" else "sha256")
                require(isPrivateIpv4(ip) && port in 1..65535)
                require(token.matches(Regex("[A-Za-z0-9_-]{32}")))
                require(HEX_256.matches(hex))
                LanConnection(ip, port, token, hex.hexBytes(), pinPublicKey)
            }.getOrNull()
        }

        private fun String.hexBytes() = chunked(2).map { it.toInt(16).toByte() }.toByteArray()


        fun isPrivateIpv4(ip: String): Boolean {
            val parts = ip.split('.').mapNotNull { it.toIntOrNull() }
            if (parts.size != 4 || parts.any { it !in 0..255 } || parts.joinToString(".") != ip) return false
            return parts[0] == 10 || parts[0] == 127 ||
                (parts[0] == 172 && parts[1] in 16..31) ||
                (parts[0] == 192 && parts[1] == 168)
        }
    }
}
