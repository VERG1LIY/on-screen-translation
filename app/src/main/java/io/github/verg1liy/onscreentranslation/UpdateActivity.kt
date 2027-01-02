package io.github.verg1liy.onscreentranslation

import android.app.Activity
import android.content.ActivityNotFoundException
import android.content.ClipData
import android.content.Intent
import android.net.Uri
import android.os.Bundle
import android.provider.Settings
import android.view.View
import android.widget.Button
import android.widget.ProgressBar
import android.widget.TextView
import java.util.concurrent.Executors

class UpdateActivity : Activity() {
    private val worker = Executors.newSingleThreadExecutor()
    private lateinit var github: GithubUpdates
    private lateinit var status: TextView
    private lateinit var progress: ProgressBar
    private lateinit var checkButton: Button
    private lateinit var installButton: Button
    private var busy = false
    private var verified = false

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        github = GithubUpdates(applicationContext)
        val ui = AppUi(this)
        val page = ui.page()
        ui.add(page, ui.button("‹ Назад") { finish() })
        ui.add(page, ui.text("Обновления", 29f, bold = true), 16)
        ui.add(page, ui.text("Установлена версия ${github.installed.versionName}", 15f, Palette.muted), 4)

        val updates = ui.card()
        status = ui.text("Проверьте, есть ли новая версия на GitHub.", 16f)
        ui.add(updates, status)
        progress = ProgressBar(this, null, android.R.attr.progressBarStyleHorizontal).apply { max = 100 }
        ui.add(updates, progress, 8)
        checkButton = ui.button("Проверить обновления", primary = true) { check() }
        ui.add(updates, checkButton, 12)
        installButton = ui.button("Установить обновление") { prepareInstall() }
        ui.add(updates, installButton, 8)
        ui.add(page, updates, 16)

        ui.add(page, ui.text("При открытии OST проверит GitHub и скачает новую версию. Установку нужно подтвердить в Android.", 14f, Palette.muted), 12)
        render()
        check()
    }

    override fun onResume() {
        super.onResume()
        if (::installButton.isInitialized) render()
    }

    private fun check() {
        work("Проверяю обновления…") {
            val file = GithubUpdates.apkFile(this)
            if (file.isFile && runCatching { github.verify(file) }.isSuccess) {
                whenAlive {
                    verified = true
                    show("Обновление уже скачано и проверено.")
                }
                return@work
            }
            val update = github.check()
            if (update == null) {
                whenAlive { show("Новых версий нет.") }
                return@work
            }
            whenAlive {
                progress.isIndeterminate = false
                show("Скачиваю ${update.tag}…")
            }
            github.download(update) { percent -> whenAlive { progress.progress = percent } }
            whenAlive {
                verified = true
                show("Версия ${update.tag} скачана. Подпись и контрольная сумма проверены.")
            }
        }
    }

    private fun prepareInstall() {
        if (!packageManager.canRequestPackageInstalls()) {
            show("Разрешите Android установку обновлений из этого приложения, затем вернитесь.")
            open(Intent(Settings.ACTION_MANAGE_UNKNOWN_APP_SOURCES, Uri.parse("package:$packageName")))
            return
        }
        work("Проверяю установленную версию и подпись…") {
            github.verify(GithubUpdates.apkFile(this))
            whenAlive {
                show("Подтвердите установку в окне Android.")
                val uri = UpdateApkProvider.uri(this)
                open(Intent(Intent.ACTION_VIEW).apply {
                    setDataAndType(uri, UpdateApkProvider.APK_MIME)
                    addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION)
                    clipData = ClipData.newRawUri("APK", uri)
                })
            }
        }
    }

    private fun render() {
        checkButton.isEnabled = !busy
        checkButton.visibility = if (verified) View.GONE else View.VISIBLE
        progress.visibility = if (busy) View.VISIBLE else View.GONE
        installButton.visibility = if (verified) View.VISIBLE else View.GONE
        installButton.isEnabled = !busy
        installButton.text = if (packageManager.canRequestPackageInstalls()) "Установить обновление" else "Разрешить установку"
    }

    private fun show(message: String) {
        status.text = message
        render()
    }

    private fun work(message: String, task: () -> Unit) {
        if (busy) return
        busy = true
        progress.isIndeterminate = true
        progress.progress = 0
        show(message)
        worker.execute {
            try {
                task()
            } catch (error: Exception) {
                val detail = (error as? UpdateException)?.message
                    ?: "Не удалось выполнить операцию. Проверьте соединение и попробуйте ещё раз."
                whenAlive { show(detail) }
            } finally {
                whenAlive {
                    busy = false
                    render()
                }
            }
        }
    }

    private fun whenAlive(action: () -> Unit) = runOnUiThread {
        if (!isFinishing && !isDestroyed) action()
    }

    private fun open(intent: Intent) {
        try {
            startActivity(intent)
        } catch (_: ActivityNotFoundException) {
            show("Android не нашёл приложение для этого действия.")
        } catch (_: SecurityException) {
            show("Проверьте разрешение на установку приложений в Android.")
        }
    }

    override fun onDestroy() {
        github.close()
        worker.shutdownNow()
        super.onDestroy()
    }
}
