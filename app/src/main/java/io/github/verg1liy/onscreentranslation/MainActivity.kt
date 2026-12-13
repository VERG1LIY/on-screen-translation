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
import android.view.ViewGroup
import android.widget.Button
import android.widget.LinearLayout
import android.widget.ScrollView
import android.widget.SeekBar
import android.widget.TextView
import android.widget.Toast

class MainActivity : Activity() {
    private val preferences by lazy { getSharedPreferences(OverlayWindow.PREFS, MODE_PRIVATE) }
    private var translateCapture = false

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        translateCapture = savedInstanceState?.getBoolean(CaptureService.TRANSLATE) ?: false

        val content = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            val padding = (24 * resources.displayMetrics.density).toInt()
            setPadding(padding, padding, padding, padding)
        }
        fun label(value: String, size: Float) = TextView(this).apply {
            text = value
            textSize = size
            content.addView(this)
        }
        fun button(value: String, action: () -> Unit) = Button(this).apply {
            text = value
            isAllCaps = false
            setOnClickListener { action() }
            content.addView(this)
        }

        label("Перевод поверх видео", 26f)
        label("Переводит английскую речь из видео на русский с помощью ваших моделей.", 16f)
        button("Переводить речь из видео") { startCapture(translate = true) }
        button("Настроить модели") { openModelSettings() }
        button("Проверить захват звука") { startCapture(translate = false) }
        button("Показать демо субтитров") {
            if (canShowOverlay()) {
                startForegroundService(Intent(this, CaptureService::class.java).setAction(CaptureService.DEMO))
            }
        }
        button("Остановить") { stopService(Intent(this, CaptureService::class.java)) }
        if (Build.VERSION.SDK_INT >= 33 && checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS) != PackageManager.PERMISSION_GRANTED) {
            button("Разрешить уведомление с кнопкой остановки") {
                requestPermissions(arrayOf(Manifest.permission.POST_NOTIFICATIONS), REQUEST_NOTIFICATION)
            }
        }

        slider(content, "Ширина окна", OverlayWindow.WIDTH, 45, 98, 86)
        slider(content, "Непрозрачность фона", OverlayWindow.OPACITY, 20, 100, 86)
        label("Перетащите окно за его заголовок. Остановить сеанс можно также кнопкой «Закрыть» в окне.", 16f)
        setContentView(ScrollView(this).apply {
            addView(content, ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT)
        })
    }

    private fun slider(content: LinearLayout, title: String, key: String, min: Int, max: Int, initial: Int) {
        val label = TextView(this)
        val current = preferences.getInt(key, initial)
        label.text = "$title · $current%"
        content.addView(label)
        content.addView(SeekBar(this).apply {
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
        })
    }

    private fun canShowOverlay(): Boolean {
        if (Settings.canDrawOverlays(this)) return true
        toast("Разрешите показ поверх других приложений, затем нажмите кнопку ещё раз.")
        startActivity(Intent(Settings.ACTION_MANAGE_OVERLAY_PERMISSION, Uri.parse("package:$packageName")))
        return false
    }

    private fun startCapture(translate: Boolean) {
        if (CaptureService.isActive) {
            toast("Сначала остановите текущий сеанс.")
            return
        }
        if (translate) {
            val settings = TranslationSettings.read(this)
            if (!settings.speech.isValid() || !settings.translation.isValid()) {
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
        if (requestCode != REQUEST_PROJECTION) return
        if (resultCode != RESULT_OK || data == null) {
            toast("Захват отменён.")
            return
        }
        startForegroundService(Intent(this, CaptureService::class.java)
            .setAction(CaptureService.CAPTURE)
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
        private const val REQUEST_NOTIFICATION = 3
    }
}
