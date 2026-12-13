package io.github.verg1liy.onscreentranslation

import android.os.SystemClock
import org.json.JSONObject
import java.io.IOException
import java.net.DatagramPacket
import java.net.DatagramSocket
import java.net.Inet4Address
import java.net.InetAddress
import java.net.NetworkInterface
import java.net.SocketTimeoutException
import java.security.MessageDigest
import java.security.cert.CertificateException
import java.security.cert.X509Certificate
import java.util.Base64
import java.util.UUID
import javax.crypto.Mac
import javax.crypto.spec.SecretKeySpec
import javax.net.ssl.SSLContext
import javax.net.ssl.SSLSocketFactory
import javax.net.ssl.X509TrustManager

internal class LanConnection private constructor(
    val manualIp: String,
    private val port: Int,
    private val token: String,
    private val fingerprint: ByteArray,
    private val automatic: Boolean
) {
    fun resolve(): ModelEndpoint {
        if (automatic) {
            val found = runCatching { discover() }.getOrNull()
            if (found != null) return found
        }
        if (manualIp.isNotEmpty()) return endpoint(manualIp, port)
        throw IOException("Paired PC was not found on the local network")
    }

    private fun endpoint(ip: String, port: Int) =
        ModelEndpoint("https://$ip:$port/v1/caption", "pc", token)

    private fun discover(): ModelEndpoint? {
        val nonce = UUID.randomUUID().toString().replace("-", "")
        val mac = Mac.getInstance("HmacSHA256").apply {
            init(SecretKeySpec(token.toByteArray(Charsets.US_ASCII), "HmacSHA256"))
        }
        fun sign(value: String) = mac.doFinal(value.toByteArray(Charsets.US_ASCII))
        val query = "$VERSION $nonce ${sign("find:$nonce").toHex()}".toByteArray(Charsets.US_ASCII)
        val targets = linkedSetOf(InetAddress.getByName("255.255.255.255"))
        runCatching { NetworkInterface.getNetworkInterfaces()?.toList() }.getOrNull()?.forEach { network ->
            network.interfaceAddresses.forEach { link ->
                val ip = link.address as? Inet4Address
                val broadcast = link.broadcast
                if (ip != null && isPrivateIpv4(ip.hostAddress.orEmpty()) && !ip.isLoopbackAddress && broadcast != null) {
                    targets.add(broadcast)
                }
            }
        }

        return DatagramSocket().use { socket ->
            socket.broadcast = true
            targets.forEach { target ->
                runCatching { socket.send(DatagramPacket(query, query.size, target, DISCOVERY_PORT)) }
            }
            val deadline = SystemClock.elapsedRealtime() + 700
            val bytes = ByteArray(256)
            while (true) {
                val remaining = deadline - SystemClock.elapsedRealtime()
                if (remaining <= 0) break
                socket.soTimeout = remaining.toInt()
                val packet = DatagramPacket(bytes, bytes.size)
                try {
                    socket.receive(packet)
                } catch (_: SocketTimeoutException) {
                    break
                }
                val fields = String(packet.data, packet.offset, packet.length, Charsets.US_ASCII).split(' ')
                if (fields.size != 4 || fields[0] != VERSION) continue
                val ip = fields[1]
                val advertisedPort = fields[2].toIntOrNull() ?: continue
                if (!isPrivateIpv4(ip) || advertisedPort !in 1..65535 || !HEX_256.matches(fields[3])) continue
                val signature = sign("reply:$nonce:$ip:$advertisedPort")
                if (MessageDigest.isEqual(signature, fields[3].hexBytes())) {
                    return@use endpoint(ip, advertisedPort)
                }
            }
            null
        }
    }

    fun socketFactory(): SSLSocketFactory {
        val pairedServer = object : X509TrustManager {
            override fun checkServerTrusted(chain: Array<out X509Certificate>, authType: String) {
                val cert = chain.firstOrNull() ?: throw CertificateException("Missing server certificate")
                cert.checkValidity()
                val pinned = if (automatic) cert.publicKey.encoded else cert.encoded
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
        private const val DISCOVERY_PORT = 8444
        private val HEX_256 = Regex("[a-fA-F0-9]{64}")

        fun parse(code: String, fallbackIp: String = ""): LanConnection? {
            val automatic = code.startsWith("$VERSION.")
            if (code.length > 512 || (!automatic && !code.startsWith("OST1."))) return null
            return runCatching {
                val data = Base64.getUrlDecoder().decode(code.substringAfter('.'))
                val value = JSONObject(data.toString(Charsets.UTF_8))
                val ip = if (automatic) fallbackIp else value.getString("ip")
                val port = if (automatic) 8443 else value.getInt("port")
                val token = value.getString("token")
                val hex = value.getString(if (automatic) "key" else "sha256")
                require(((automatic && ip.isEmpty()) || isPrivateIpv4(ip)) && port in 1..65535)
                require(token.matches(Regex("[A-Za-z0-9_-]{32}")))
                require(HEX_256.matches(hex))
                LanConnection(ip, port, token, hex.hexBytes(), automatic)
            }.getOrNull()
        }

        private fun String.hexBytes() = chunked(2).map { it.toInt(16).toByte() }.toByteArray()

        private fun ByteArray.toHex() = joinToString("") { "%02x".format(it.toInt() and 0xff) }

        fun isPrivateIpv4(ip: String): Boolean {
            val parts = ip.split('.').mapNotNull { it.toIntOrNull() }
            if (parts.size != 4 || parts.any { it !in 0..255 } || parts.joinToString(".") != ip) return false
            return parts[0] == 10 || parts[0] == 127 ||
                (parts[0] == 172 && parts[1] in 16..31) ||
                (parts[0] == 192 && parts[1] == 168)
        }
    }
}
