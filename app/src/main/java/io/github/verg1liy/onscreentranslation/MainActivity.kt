package io.github.verg1liy.onscreentranslation

import android.Manifest
import android.app.Activity
import android.content.Intent
import android.content.pm.PackageManager
import android.media.projection.MediaProjectionManager
import android.net.Uri
import android.os.Build
import android.os.Bundle
import android.provider.Settings
import android.widget.Button
import android.widget.LinearLayout
import android.widget.SeekBar
import android.widget.TextView
import android.view.View
import android.widget.Toast

class MainActivity : Activity() {
    private val preferences by lazy { getSharedPreferences(OverlayWindow.PREFS, MODE_PRIVATE) }
    private var translateCapture = false

    private val windowSliders = mutableMapOf<String, SeekBar>()
    private val windowObserver = android.content.SharedPreferences.OnSharedPreferenceChangeListener { _, key ->
        windowSliders[key]?.let { slider -> slider.progress = preferences.getInt(key, slider.progress) }
    }
    private lateinit var modelStatus: TextView
    private lateinit var sessionStatus: TextView
    private lateinit var start: Button
    private lateinit var screen: Button
    private lateinit var stop: Button
    private val sessionObserver: (Boolean) -> Unit = ::showSession

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        Thread { removeLegacyUpdateToken(applicationContext) }.start()
        translateCapture = savedInstanceState?.getBoolean(CaptureService.TRANSLATE) ?: false

        val ui = AppUi(this)
        val content = ui.page()
        ui.add(content, ui.text("Перевод", 36f, bold = true), 8)
        val session = ui.card()
        val languages = ui.text("Английский  →  Русский", 16f, Palette.onAccent, true).apply {
            background = ui.rounded(Palette.language, 24)
            setPadding(dp(16), dp(7), dp(16), dp(7))
        }
        session.addView(languages)
        sessionStatus = ui.text("Перевод выключен", 17f, bold = true)
        ui.add(session, sessionStatus, 12)
        modelStatus = ui.text("", 15f, Palette.muted)
        ui.add(session, modelStatus, 10)
        start = ui.button("▶    Субтитры", primary = true) { startCapture(translate = true) }
        ui.add(session, start, 18)
        screen = ui.button("Перевести экран") { startScreen() }
        ui.add(session, screen, 8)
        stop = ui.button("■    Остановить", primary = true) {
            stopService(Intent(this, CaptureService::class.java))
        }
        ui.add(session, stop, 18)
        ui.add(content, session, 18)

        val appearance = ui.card()
        ui.add(appearance, ui.text("Плавающее окно", 19f, bold = true))
        ui.add(appearance, ui.text("В окне тяните за заголовок, чтобы переместить его, или за ↘, чтобы изменить размер.", 14f, Palette.muted), 5)
        slider(ui, appearance, "Ширина", OverlayWindow.WIDTH, OverlayWindow.MIN_WIDTH, OverlayWindow.MAX_WIDTH, OverlayWindow.DEFAULT_WIDTH)
        slider(ui, appearance, "Высота", OverlayWindow.HEIGHT, OverlayWindow.MIN_HEIGHT, OverlayWindow.MAX_HEIGHT, OverlayWindow.DEFAULT_HEIGHT)
        slider(ui, appearance, "Непрозрачность фона", OverlayWindow.OPACITY, 20, 100, 86)
        appearance.visibility = View.GONE
        ui.add(content, ui.row("Плавающее окно", R.drawable.ic_window, Palette.lilac, first = true) {
            ui.expand(content, appearance)
        }, 16)
        ui.add(content, appearance, 3)
        ui.add(content, ui.row("Модели", R.drawable.ic_layers, Palette.accent) { openModelSettings() }, 3)

        val checks = ui.card()
        ui.add(checks, ui.text("Проверка", 19f, bold = true))
        ui.add(checks, ui.button("Показать демо субтитров") {
            if (canShowOverlay()) {
                startForegroundService(Intent(this, CaptureService::class.java).setAction(CaptureService.DEMO))
            }
        }, 12)
        ui.add(checks, ui.button("Проверить захват звука") { startCapture(translate = false) }, 8)
        if (Build.VERSION.SDK_INT >= 33 && checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS) != PackageManager.PERMISSION_GRANTED) {
            ui.add(checks, ui.button("Разрешить уведомление об остановке") {
                requestPermissions(arrayOf(Manifest.permission.POST_NOTIFICATIONS), REQUEST_NOTIFICATION)
            }, 8)
        }
        checks.visibility = View.GONE
        ui.add(content, ui.row("Проверка звука", R.drawable.ic_mic, Palette.lilac) {
            ui.expand(content, checks)
        }, 3)
        ui.add(content, checks, 3)
        ui.add(content, ui.row("Обновления", R.drawable.ic_sync, Palette.accent, last = true) {
            startActivity(Intent(this, UpdateActivity::class.java))
        }, 3)
        showSession(CaptureService.isActive)
    }

    override fun onResume() {
        super.onResume()
        val settings = TranslationSettings.read(this)
        modelStatus.text = when {
            settings.lan != null -> "ПК по Wi-Fi · привязка сохранена"
            settings.isValid() -> "Собственные серверы · настроены"
            settings.screenReady() -> "Сервер перевода экрана настроен"
            else -> "Сначала настройте подключение к моделям"
        }
        windowSliders.forEach { (key, slider) -> slider.progress = preferences.getInt(key, slider.progress) }
        preferences.registerOnSharedPreferenceChangeListener(windowObserver)
        CaptureService.observeSession(sessionObserver)
    }

    override fun onPause() {
        preferences.unregisterOnSharedPreferenceChangeListener(windowObserver)
        CaptureService.removeSessionObserver(sessionObserver)
        super.onPause()
    }

    private fun showSession(active: Boolean) {
        val changed = sessionStatus.visibility != (if (active) View.VISIBLE else View.GONE)
        sessionStatus.visibility = if (active) View.VISIBLE else View.GONE
        screen.visibility = if (active) View.GONE else View.VISIBLE
        sessionStatus.text = if (CaptureService.screenActive) "Кнопка «Ая» активна" else "Сеанс запущен"
        sessionStatus.setTextColor(if (active) Palette.highlight else Palette.ink)
        start.visibility = if (active) View.GONE else View.VISIBLE
        stop.visibility = if (active) View.VISIBLE else View.GONE
        if (changed && start.isLaidOut) (if (active) stop else start).reveal()
    }

    private fun slider(ui: AppUi, content: LinearLayout, title: String, key: String, min: Int, max: Int, initial: Int) {
        val label = ui.text("", 14f)
        val current = preferences.getInt(key, initial)
        label.text = "$title · $current%"
        ui.add(content, label, 11)
        val slider = SeekBar(this).apply {
            progressTintList = android.content.res.ColorStateList.valueOf(Palette.highlight)
            thumbTintList = progressTintList
            contentDescription = title
            this.min = min
            this.max = max
            progress = current
            setOnSeekBarChangeListener(object : SeekBar.OnSeekBarChangeListener {
                override fun onProgressChanged(view: SeekBar, value: Int, fromUser: Boolean) {
                    label.text = "$title · $value%"
                    if (fromUser) preferences.edit().putInt(key, value).apply()
                }

                override fun onStartTrackingTouch(view: SeekBar) = Unit
                override fun onStopTrackingTouch(view: SeekBar) = Unit
            })
        }
        windowSliders[key] = slider
        ui.add(content, slider)
    }

    private fun canShowOverlay(): Boolean {
        if (Settings.canDrawOverlays(this)) return true
        toast("Разрешите показ поверх других приложений, затем нажмите кнопку ещё раз.")
        startActivity(Intent(Settings.ACTION_MANAGE_OVERLAY_PERMISSION, Uri.parse("package:$packageName")))
        return false
    }

    private fun startScreen() {
        if (CaptureService.isActive) return
        val settings = TranslationSettings.read(this)
        if (!settings.screenReady()) {
            toast("Подключите ПК или укажите сервер перевода. Для экрана модель речи не нужна.")
            openModelSettings()
            return
        }
        if (!canShowOverlay()) return
        val destination = if (settings.lan != null) "связанный ПК"
            else java.net.URI(settings.translation.address).host
        android.app.AlertDialog.Builder(this).setTitle("Перевод экрана")
            .setMessage("Нажмите плавающую кнопку «Ая» для одного снимка. Текст распознаётся на телефоне. Распознанный текст получит $destination. Не сканируйте пароли и личные данные.\n\nКасание закроет перевод. Кнопку можно перемещать, удержание выключает её.")
            .setNegativeButton("Отмена", null)
            .setPositiveButton("Включить") { _, _ ->
                val manager = getSystemService(MediaProjectionManager::class.java)
                val request = if (Build.VERSION.SDK_INT >= 34)
                    manager.createScreenCaptureIntent(android.media.projection.MediaProjectionConfig.createConfigForDefaultDisplay())
                    else manager.createScreenCaptureIntent()
                @Suppress("DEPRECATION")
                startActivityForResult(request, REQUEST_SCREEN)
            }.show()
    }

    private fun startCapture(translate: Boolean) {
        if (CaptureService.isActive) {
            toast("Сначала остановите текущий сеанс.")
            return
        }
        if (translate) {
            val settings = TranslationSettings.read(this)
            if (!settings.isValid()) {
                toast("Укажите серверы и имена моделей для распознавания и перевода.")
                openModelSettings()
                return
            }
        }
        if (!canShowOverlay()) return
        translateCapture = translate
        if (checkSelfPermission(Manifest.permission.RECORD_AUDIO) != PackageManager.PERMISSION_GRANTED) {
            requestPermissions(arrayOf(Manifest.permission.RECORD_AUDIO), REQUEST_AUDIO)
            return
        }
        val projectionManager = getSystemService(MediaProjectionManager::class.java)
        @Suppress("DEPRECATION")
        startActivityForResult(projectionManager.createScreenCaptureIntent(), REQUEST_PROJECTION)
    }

    override fun onRequestPermissionsResult(requestCode: Int, permissions: Array<String>, results: IntArray) {
        super.onRequestPermissionsResult(requestCode, permissions, results)
        if (requestCode == REQUEST_AUDIO) {
            if (results.firstOrNull() == PackageManager.PERMISSION_GRANTED) startCapture(translateCapture)
            else toast("Для захвата звука видео требуется разрешение на запись аудио.")
        }
    }

    @Deprecated("Uses the platform activity result API to keep the prototype dependency-free.")
    override fun onActivityResult(requestCode: Int, resultCode: Int, data: Intent?) {
        super.onActivityResult(requestCode, resultCode, data)
        if (requestCode != REQUEST_PROJECTION && requestCode != REQUEST_SCREEN) return
        if (resultCode != RESULT_OK || data == null) {
            toast("Захват отменён.")
            return
        }
        startForegroundService(Intent(this, CaptureService::class.java)
            .setAction(if (requestCode == REQUEST_SCREEN) CaptureService.SCREEN else CaptureService.CAPTURE)
            .putExtra(CaptureService.PROJECTION_DATA, data)
            .putExtra(CaptureService.TRANSLATE, translateCapture))
    }

    override fun onSaveInstanceState(outState: Bundle) {
        super.onSaveInstanceState(outState)
        outState.putBoolean(CaptureService.TRANSLATE, translateCapture)
    }

    private fun openModelSettings() = startActivity(Intent(this, ModelSettingsActivity::class.java))

    private fun toast(value: String) = Toast.makeText(this, value, Toast.LENGTH_LONG).show()

    companion object {
        private const val REQUEST_AUDIO = 1
        private const val REQUEST_PROJECTION = 2
        private const val REQUEST_SCREEN = 4
        private const val REQUEST_NOTIFICATION = 3
    }
}
