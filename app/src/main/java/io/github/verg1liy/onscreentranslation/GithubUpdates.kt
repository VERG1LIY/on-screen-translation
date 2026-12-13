package io.github.verg1liy.onscreentranslation

import android.content.Context
import android.content.pm.PackageInfo
import android.content.pm.PackageManager
import org.json.JSONArray
import java.io.ByteArrayOutputStream
import java.io.File
import java.io.IOException
import java.io.InputStream
import java.net.HttpURLConnection
import java.net.URL
import java.security.MessageDigest
import java.util.concurrent.atomic.AtomicReference

internal data class UpdateAsset(val tag: String, val id: Long, val size: Long, val sha256: String?)
internal class UpdateException(message: String) : IOException(message)

internal class GithubUpdates(private val context: Context) {
    private val active = AtomicReference<HttpURLConnection?>()
    @Volatile private var closed = false

    @Suppress("DEPRECATION")
    val installed: PackageInfo = context.packageManager.getPackageInfo(
        context.packageName, PackageManager.GET_SIGNING_CERTIFICATES
    )

    fun check(token: String): UpdateAsset? {
        val own = Revision.parse(installed.versionName.orEmpty())
            ?: throw UpdateException("Не удалось определить установленную версию.")
        var candidate: Pair<Revision, UpdateAsset>? = null
        for (page in 1..3) {
            val response = readReleases(token, page)
            val newest = (0 until response.length()).mapNotNull { index ->
                val release = response.optJSONObject(index) ?: return@mapNotNull null
                val tag = release.optString("tag_name")
                val version = Revision.parse(tag) ?: return@mapNotNull null
                if (release.optBoolean("draft") || version.base <= own.base) return@mapNotNull null

                val assets = release.optJSONArray("assets") ?: return@mapNotNull null
                val apk = (0 until assets.length()).mapNotNull { assets.optJSONObject(it) }
                    .firstOrNull {
                        val name = it.optString("name")
                        name == "on-screen-translation-${version.base}-debug.apk" ||
                            name == "on-screen-translation-${version.base}.apk" || name == "app-debug.apk"
                    } ?: return@mapNotNull null
                val id = apk.optLong("id")
                val size = apk.optLong("size")
                if (id <= 0 || size !in 1..MAX_APK_BYTES || apk.optString("state", "uploaded") != "uploaded") return@mapNotNull null
                val digest = apk.optString("digest")
                val sha256 = digest.takeIf { DIGEST.matches(it) }?.substringAfter(':')
                version to UpdateAsset(tag, id, size, sha256)
            }.maxByOrNull { it.first }
            val current = candidate
            if (newest != null && (current == null || newest.first > current.first)) candidate = newest
            if (response.length() < RELEASES_PER_PAGE) break
        }
        return candidate?.second
    }

    private fun readReleases(token: String, page: Int): JSONArray =
        withConnection(URL("$API/releases?per_page=$RELEASES_PER_PAGE&page=$page"), JSON, token) { conn ->
            checkStatus(conn.responseCode)
            JSONArray(conn.inputStream.use { it.readBounded(MAX_RELEASE_BYTES) }.toString(Charsets.UTF_8))
        }

    fun download(token: String, asset: UpdateAsset, progress: (Int) -> Unit): File {
        val directory = apkFile(context).parentFile ?: error("Missing update directory")
        if (!directory.exists() && !directory.mkdirs()) throw UpdateException("Не удалось создать папку загрузки.")
        val partial = File.createTempFile("pending-", ".apk", directory)
        val digest = MessageDigest.getInstance("SHA-256")
        try {
            fetchAsset(asset.id, token) { input ->
                partial.outputStream().use { output ->
                    val buffer = ByteArray(32 * 1024)
                    var total = 0L
                    var last = -1
                    while (true) {
                        val count = input.read(buffer)
                        if (count < 0) break
                        total += count
                        if (total > asset.size) throw UpdateException("Размер APK отличается от указанного в релизе.")
                        digest.update(buffer, 0, count)
                        output.write(buffer, 0, count)
                        val percent = (total * 100 / asset.size).toInt()
                        if (percent != last) progress(percent)
                        last = percent
                    }
                    if (total != asset.size) throw UpdateException("APK загрузился не полностью. Попробуйте ещё раз.")
                }
            }
            if (asset.sha256 != null && !digest.digest().toHex().equals(asset.sha256, ignoreCase = true)) {
                throw UpdateException("Контрольная сумма APK не совпала с GitHub.")
            }
            verify(partial)
            val ready = apkFile(context)
            // Partial and final are in the same private directory, so replacement is atomic.
            java.nio.file.Files.move(partial.toPath(), ready.toPath(),
                java.nio.file.StandardCopyOption.REPLACE_EXISTING, java.nio.file.StandardCopyOption.ATOMIC_MOVE)
            return ready
        } finally {
            partial.delete()
        }
    }

    @Suppress("DEPRECATION")
    fun verify(file: File) {
        val archive = context.packageManager.getPackageArchiveInfo(
            file.absolutePath, PackageManager.GET_SIGNING_CERTIFICATES
        ) ?: throw UpdateException("GitHub вернул файл, который Android не распознал как APK.")
        if (archive.packageName != context.packageName || archive.longVersionCode <= installed.longVersionCode) {
            throw UpdateException("Для установки требуется более новая версия этого приложения.")
        }
        val expected = installed.signingInfo?.apkContentsSigners.orEmpty().toSet()
        val actual = archive.signingInfo?.apkContentsSigners.orEmpty().toSet()
        if (expected.isEmpty() || expected != actual) {
            throw UpdateException("APK подписан другим ключом. Установка остановлена.")
        }
    }

    private fun fetchAsset(id: Long, token: String, consume: (InputStream) -> Unit) {
        var url = URL("$API/releases/assets/$id")
        var credential = token
        repeat(5) {
            val target = withConnection(url, "application/octet-stream", credential) { conn ->
                val status = conn.responseCode
                if (status in REDIRECTS) {
                    conn.getHeaderField("Location") ?: throw UpdateException("GitHub не указал адрес файла.")
                } else {
                    checkStatus(status)
                    if (conn.contentType.orEmpty().contains("json", ignoreCase = true)) {
                        throw UpdateException("GitHub не выдал APK. Проверьте доступ токена к релизу.")
                    }
                    conn.inputStream.use(consume)
                    null
                }
            } ?: return
            val redirect = URL(url, target)
            if (redirect.protocol != "https" || redirect.host.lowercase() !in DOWNLOAD_HOSTS ||
                redirect.userInfo != null || redirect.port !in listOf(-1, 443)) {
                throw UpdateException("GitHub указал неподдерживаемый адрес загрузки.")
            }
            // The token is sent only to api.github.com, never to the signed CDN URL.
            url = redirect
            credential = ""
        }
        throw UpdateException("Слишком много перенаправлений при загрузке APK.")
    }

    private fun <T> withConnection(url: URL, accept: String, token: String, action: (HttpURLConnection) -> T): T {
        if (closed) throw IOException("Update screen closed")
        val conn = url.openConnection() as HttpURLConnection
        conn.instanceFollowRedirects = false
        conn.useCaches = false
        conn.connectTimeout = 12_000
        conn.readTimeout = 30_000
        conn.setRequestProperty("Accept", accept)
        conn.setRequestProperty("User-Agent", "OnScreenTranslation-Android")
        if (url.host == "api.github.com") {
            conn.setRequestProperty("X-GitHub-Api-Version", "2022-11-28")
            if (token.isNotEmpty()) conn.setRequestProperty("Authorization", "Bearer $token")
        }
        active.set(conn)
        try {
            if (closed) throw IOException("Update screen closed")
            return action(conn)
        } finally {
            active.compareAndSet(conn, null)
            conn.disconnect()
        }
    }

    fun close() {
        closed = true
        active.getAndSet(null)?.disconnect()
    }

    private fun checkStatus(code: Int) {
        when (code) {
            200 -> return
            401, 403, 404 -> throw UpdateException(
                "GitHub не открыл репозиторий. Проверьте срок действия токена и доступ Contents: Read-only."
            )
            429 -> throw UpdateException("GitHub ограничил частоту запросов. Попробуйте позднее.")
            else -> throw UpdateException("GitHub вернул HTTP $code. Попробуйте позднее.")
        }
    }

    private fun InputStream.readBounded(limit: Int): ByteArray {
        val result = ByteArrayOutputStream()
        val buffer = ByteArray(8 * 1024)
        while (true) {
            val count = read(buffer)
            if (count < 0) return result.toByteArray()
            if (result.size() + count > limit) throw UpdateException("Список релизов GitHub слишком большой.")
            result.write(buffer, 0, count)
        }
    }

    private fun ByteArray.toHex() = joinToString("") { "%02x".format(it.toInt() and 0xff) }

    private data class Version(val major: Int, val minor: Int, val patch: Int) : Comparable<Version> {
        override fun compareTo(other: Version): Int = compareValuesBy(this, other, { it.major }, { it.minor }, { it.patch })
        override fun toString() = "$major.$minor.$patch"
    }

    private data class Revision(val base: Version, val build: Int) : Comparable<Revision> {
        override fun compareTo(other: Revision): Int = compareValuesBy(this, other, { it.base }, { it.build })

        companion object {
            private val pattern = Regex("v?([0-9]+)\\.([0-9]+)\\.([0-9]+)(?:-debug\\.([0-9]+))?")

            fun parse(value: String): Revision? {
                val parts = pattern.matchEntire(value)?.groupValues ?: return null
                val major = parts[1].toIntOrNull() ?: return null
                val minor = parts[2].toIntOrNull() ?: return null
                val patch = parts[3].toIntOrNull() ?: return null
                val build = if (parts[4].isEmpty()) Int.MAX_VALUE else parts[4].toIntOrNull() ?: return null
                return Revision(Version(major, minor, patch), build)
            }
        }
    }

    companion object {
        private const val API = "https://api.github.com/repos/VERG1LIY/on-screen-translation"
        private const val JSON = "application/vnd.github+json"
        private const val RELEASES_PER_PAGE = 30
        private const val MAX_RELEASE_BYTES = 1024 * 1024
        private const val MAX_APK_BYTES = 100L * 1024 * 1024
        private val REDIRECTS = setOf(301, 302, 303, 307, 308)
        private val DOWNLOAD_HOSTS = setOf(
            "release-assets.githubusercontent.com", "objects.githubusercontent.com",
            "github-releases.githubusercontent.com",
        )
        private val DIGEST = Regex("sha256:[a-fA-F0-9]{64}")

        fun apkFile(context: Context) = File(context.cacheDir, "github-release/on-screen-translation.apk")
    }
}
