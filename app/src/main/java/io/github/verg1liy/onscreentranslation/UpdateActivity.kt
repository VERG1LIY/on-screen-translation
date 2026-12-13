package io.github.verg1liy.onscreentranslation

import android.app.Activity
import android.content.ActivityNotFoundException
import android.content.ClipData
import android.content.Intent
import android.net.Uri
import android.os.Bundle
import android.provider.Settings
import android.text.InputType
import android.view.View
import android.widget.Button
import android.widget.EditText
import android.widget.ProgressBar
import android.widget.TextView
import java.util.concurrent.Executors

class UpdateActivity : Activity() {
    private val worker = Executors.newSingleThreadExecutor()
    private lateinit var github: GithubUpdates
    private lateinit var tokens: UpdateTokenStore
    private lateinit var status: TextView
    private lateinit var tokenInput: EditText
    private lateinit var progress: ProgressBar
    private lateinit var checkButton: Button
    private lateinit var downloadButton: Button
    private lateinit var installButton: Button
    private lateinit var clearButton: Button
    private var asset: UpdateAsset? = null
    private var busy = false
    private var verified = false
    private var tokenSaved = false

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        github = GithubUpdates(applicationContext)
        tokens = UpdateTokenStore(applicationContext)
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
        downloadButton = ui.button("Скачать APK") { download() }
        ui.add(updates, downloadButton, 8)
        installButton = ui.button("Установить обновление") { prepareInstall() }
        ui.add(updates, installButton, 8)
        ui.add(page, updates, 16)

        val access = ui.card()
        ui.add(access, ui.text("Доступ к GitHub", 19f, bold = true))
        ui.add(access, ui.text(
            "Для закрытого репозитория нужен токен только для этого проекта с разрешением Contents: Read-only.",
            14f, Palette.muted
        ), 5)
        tokenInput = EditText(this).apply {
            isSingleLine = true
            inputType = InputType.TYPE_CLASS_TEXT or InputType.TYPE_TEXT_VARIATION_PASSWORD
            hint = "Токен GitHub"
            contentDescription = "Токен GitHub"
            setTextColor(Palette.ink)
            setHintTextColor(Palette.muted)
            setPadding(dp(12), dp(7), dp(12), dp(7))
            minHeight = dp(48)
            background = ui.rounded(Palette.canvas, 12, Palette.outline)
            isSaveEnabled = false
        }
        ui.add(access, tokenInput, 12)
        ui.add(access, ui.button("Открыть настройки токенов GitHub") {
            open(Intent(Intent.ACTION_VIEW, Uri.parse("https://github.com/settings/personal-access-tokens/new")))
        }, 8)
        clearButton = ui.button("Удалить сохранённый токен") {
            work("Удаляю токен…") {
                tokens.clear()
                whenAlive {
                    tokenSaved = false
                    tokenInput.text.clear()
                    asset = null
                    show("Сохранённый токен удалён.")
                }
            }
        }
        ui.add(access, clearButton, 8)
        ui.add(page, access, 12)
        render()

        work("Проверяю сохранённые настройки…") {
            val present = tokens.read().isNotEmpty()
            val file = GithubUpdates.apkFile(this)
            val ready = file.isFile && runCatching { github.verify(file) }.isSuccess
            whenAlive {
                tokenSaved = present
                verified = ready
                show(if (ready) "APK скачан и проверен." else "Проверьте, есть ли новая версия на GitHub.")
            }
        }
    }

    override fun onResume() {
        super.onResume()
        if (::installButton.isInitialized) render()
    }

    private fun check() {
        val entered = tokenInput.text.toString().trim()
        if (entered.length > 512 || entered.any { it !in '!'..'~' }) {
            tokenInput.error = "Вставьте токен одной строкой, без пробелов."
            return
        }
        asset = null
        work("Проверяю релизы на GitHub…") {
            val token = entered.ifEmpty { tokens.read() }
            val update = github.check(token)
            if (entered.isNotEmpty()) tokens.save(entered)
            whenAlive {
                tokenSaved = token.isNotEmpty()
                if (entered.isNotEmpty()) tokenInput.text.clear()
                asset = update
                show(if (update == null) "Доступных обновлений нет." else "Доступна версия ${update.tag}.")
            }
        }
    }

    private fun download() {
        val update = asset ?: return
        work("Скачиваю ${update.tag}…", determinate = true) {
            github.download(tokens.read(), update) { percent ->
                whenAlive { progress.progress = percent }
            }
            whenAlive {
                verified = true
                asset = null
                show("APK скачан. Версия и подпись проверены.")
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
        tokenInput.isEnabled = !busy
        tokenInput.hint = if (tokenSaved) "Токен сохранён · можно заменить" else "Токен GitHub"
        progress.visibility = if (busy) View.VISIBLE else View.GONE
        downloadButton.visibility = if (asset != null) View.VISIBLE else View.GONE
        downloadButton.isEnabled = !busy
        installButton.visibility = if (verified) View.VISIBLE else View.GONE
        installButton.isEnabled = !busy
        installButton.text = if (packageManager.canRequestPackageInstalls()) "Установить обновление" else "Разрешить установку"
        clearButton.visibility = if (tokenSaved) View.VISIBLE else View.GONE
        clearButton.isEnabled = !busy
    }

    private fun show(message: String) {
        status.text = message
        render()
    }

    private fun work(message: String, determinate: Boolean = false, task: () -> Unit) {
        if (busy) return
        busy = true
        progress.isIndeterminate = !determinate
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
