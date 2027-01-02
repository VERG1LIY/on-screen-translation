package io.github.verg1liy.onscreentranslation

import android.content.Context
import android.util.AtomicFile
import java.io.File
import java.security.KeyStore

/** Remove only the obsolete GitHub update credential, never translation API keys. */
internal fun removeLegacyUpdateToken(context: Context) {
    val prefs = context.getSharedPreferences("update_cleanup", Context.MODE_PRIVATE)
    if (prefs.getBoolean("done", false)) return
    runCatching {
        AtomicFile(File(context.noBackupFilesDir, "github-update-token")).delete()
        val store = KeyStore.getInstance("AndroidKeyStore").apply { load(null) }
        val alias = "github-release-read-token"
        if (store.containsAlias(alias)) store.deleteEntry(alias)
        prefs.edit().putBoolean("done", true).apply()
    }
}
