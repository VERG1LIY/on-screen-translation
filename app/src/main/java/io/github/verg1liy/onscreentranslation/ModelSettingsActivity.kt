package io.github.verg1liy.onscreentranslation

import android.app.Activity
import android.content.Intent
import android.widget.Toast
import com.google.zxing.integration.android.IntentIntegrator
import android.content.Context
import android.os.Bundle
import android.text.InputType
import android.view.View
import android.content.res.ColorStateList
import android.widget.EditText
import android.widget.LinearLayout
import android.widget.RadioButton
import android.widget.RadioGroup
import java.net.URI

internal data class ModelEndpoint(val address: String, val model: String, val key: String) {
    val validKey: Boolean get() = key.all { it in '!'..'~' }

    fun isValid(): Boolean {
        val uri = runCatching { URI(address) }.getOrNull() ?: return false
        val host = uri.host ?: return false
        val allowedTransport = uri.scheme.equals("https", ignoreCase = true) ||
            (uri.scheme.equals("http", ignoreCase = true) && host.lowercase() in LOCAL_HOSTS)
        return allowedTransport && uri.rawUserInfo == null && uri.rawFragment == null &&
            uri.port in -1..65535 && !uri.rawPath.isNullOrEmpty() &&
            model.isNotBlank() && model.none { it.isISOControl() } && validKey
    }

    private companion object {
        val LOCAL_HOSTS = setOf("localhost", "127.0.0.1", "10.0.2.2")
    }
}

internal data class TranslationSettings(
    val speech: ModelEndpoint,
    val translation: ModelEndpoint,
    val lan: LanConnection? = null,
    val lanPreset: SpeechFragmenter.Preset = SpeechFragmenter.Preset.ORIGINAL
) {
    fun screenReady() = lan != null || translation.isValid()
    fun isValid(): Boolean = lan != null || (speech.isValid() && translation.isValid())
    fun save(context: Context) {
        context.getSharedPreferences(PREFS, Context.MODE_PRIVATE).edit()
            .remove("lan_code")
            .remove("lan_ip")
            .putString("speech_address", speech.address)
            .putString("speech_model", speech.model)
            .putString("speech_key", speech.key)
            .putString("translation_address", translation.address)
            .putString("translation_model", translation.model)
            .putString("translation_key", translation.key)
            .apply()
    }

    companion object {
        private const val PREFS = "translation_models"

        fun savedLanCode(context: Context): String =
            context.getSharedPreferences(PREFS, Context.MODE_PRIVATE).getString("lan_code", "").orEmpty()

        fun saveLan(context: Context, code: String, ip: String, preset: SpeechFragmenter.Preset) {
            context.getSharedPreferences(PREFS, Context.MODE_PRIVATE).edit()
                .putString("lan_window", preset.name)
                .putString("lan_code", code)
                .putString("lan_ip", ip)
                .apply()
        }

        fun read(context: Context): TranslationSettings {
            val prefs = context.getSharedPreferences(PREFS, Context.MODE_PRIVATE)
            fun endpoint(prefix: String) = ModelEndpoint(
                prefs.getString("${prefix}_address", "").orEmpty(),
                prefs.getString("${prefix}_model", "").orEmpty(),
                prefs.getString("${prefix}_key", "").orEmpty()
            )
            val lan = LanConnection.parse(
                savedLanCode(context), prefs.getString("lan_ip", "").orEmpty()
            )
            return TranslationSettings(endpoint("speech"), endpoint("translation"), lan,
                SpeechFragmenter.Preset.restore(prefs.getString("lan_window", null)))
        }
    }
}

class ModelSettingsActivity : Activity() {
    private var pairingBusy = false
    private fun connect(raw: String) {
        if (pairingBusy) return
        val pc = LanConnection.invitation(raw.trim())
        if (pc == null) {
            Toast.makeText(this, "Нужен новый QR-код из OST на ПК", Toast.LENGTH_LONG).show()
            return
        }
        pairingBusy = true
        Toast.makeText(this, "Подключение к ${pc.manualIp}…", Toast.LENGTH_SHORT).show()
        val preset = lanPreset
        Thread {
            val result = runCatching {
                val client = ModelClient(pc)
                try { client.pair(pc) } finally { client.close() }
            }
            runOnUiThread {
                pairingBusy = false
                if (isDestroyed || isFinishing) return@runOnUiThread
                result.onSuccess {
                    TranslationSettings.saveLan(this, it, pc.manualIp, preset)
                    Toast.makeText(this, "ПК подключён", Toast.LENGTH_SHORT).show()
                    finish()
                }.onFailure {
                    Toast.makeText(this, "Проверьте сеть и создайте новый QR-код на ПК", Toast.LENGTH_LONG).show()
                }
            }
        }.start()
    }

    @Deprecated("Legacy activity result")
    override fun onActivityResult(requestCode: Int, resultCode: Int, data: Intent?) {
        val scan = IntentIntegrator.parseActivityResult(requestCode, resultCode, data)
        if (scan != null) scan.contents?.let { connect(it) }
        else super.onActivityResult(requestCode, resultCode, data)
    }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        val saved = TranslationSettings.read(this)
        val ui = AppUi(this)
        val content = ui.page()
        ui.add(content, ui.button("‹ Назад") { finish() })
        ui.add(content, ui.text("Настроить модели", 29f, bold = true), 16)

        val tabs = LinearLayout(this).apply { orientation = LinearLayout.HORIZONTAL }
        ui.add(content, tabs, 16)
        val lanCard = ui.card()
        val apiCard = ui.card()
        ui.add(content, lanCard, 12)
        ui.add(content, apiCard, 12)
        val lanTab = ui.button("ПК по Wi-Fi") { select(lanCard, apiCard, tabs, true) }
        val apiTab = ui.button("Свои серверы") { select(lanCard, apiCard, tabs, false) }
        tabs.addView(lanTab, LinearLayout.LayoutParams(0, LinearLayout.LayoutParams.WRAP_CONTENT, 1f))
        tabs.addView(apiTab, LinearLayout.LayoutParams(0, LinearLayout.LayoutParams.WRAP_CONTENT, 1f).apply {
            marginStart = dp(8)
        })

        fun field(parent: LinearLayout, id: Int, title: String, value: String, type: Int, example: String? = null): EditText {
            val label = ui.text(title, 14f, Palette.muted).apply { labelFor = id }
            ui.add(parent, label, 12)
            return EditText(this).apply {
                this.id = id
                isSingleLine = true
                inputType = type
                hint = example
                setText(value)
                setTextColor(Palette.ink)
                setHintTextColor(Palette.muted)
                textSize = 15f
                minHeight = dp(48)
                setPadding(dp(12), dp(7), dp(12), dp(7))
                background = ui.rounded(Palette.canvas, 12, Palette.outline)
                ui.add(parent, this, 4)
            }
        }

        ui.add(lanCard, ui.text("Подключение к компьютеру", 19f, bold = true))
        ui.add(lanCard, ui.text(
            if (saved.lan == null) "Откройте «Субтитры» → «Подключить телефон» на ПК. Сканируйте только свой код." else "Сохранён ПК · ${saved.lan.manualIp}",
            14f, Palette.muted
        ), 5)
        ui.add(lanCard, ui.button("Сканировать QR-код", primary = true) {
            if (!pairingBusy) {
                val scanner = IntentIntegrator(this)
                scanner.setDesiredBarcodeFormats(IntentIntegrator.QR_CODE_TYPES)
                scanner.setPrompt("Наведите камеру на QR-код OST")
                scanner.setBeepEnabled(false)
                scanner.setBarcodeImageEnabled(false)
                scanner.initiateScan()
            }
        }, 12)
        // This preference is LAN-only; external API fragment sizes remain unchanged.
        lanPreset = if (savedInstanceState?.containsKey("lan_window") == true)
            SpeechFragmenter.Preset.restore(savedInstanceState.getString("lan_window")) else saved.lanPreset
        ui.add(lanCard, ui.text("Длина фразы для субтитров", 16f, bold = true), 12)
        val windows = RadioGroup(this)
        listOf(
            SpeechFragmenter.Preset.BALANCED to "Сбалансированный: ищет паузу с 2 с, предел 2,8 с",
            SpeechFragmenter.Preset.FAST to "Быстрый: с 1,5 с, предел 2 с. Может разбивать слова",
            SpeechFragmenter.Preset.ORIGINAL to "Прежний режим (по умолчанию): до 2,8 с"
        ).forEach { (preset, label) ->
            val option = RadioButton(this).apply {
                id = View.generateViewId()
                text = label
                setTextColor(Palette.ink)
                minHeight = dp(48)
            }
            windows.addView(option)
            if (preset == lanPreset) windows.check(option.id)
            option.setOnCheckedChangeListener { _, checked -> if (checked) lanPreset = preset }
        }
        ui.add(lanCard, windows, 4)
        val secret = InputType.TYPE_CLASS_TEXT or InputType.TYPE_TEXT_VARIATION_PASSWORD
        val uri = InputType.TYPE_CLASS_TEXT or InputType.TYPE_TEXT_VARIATION_URI
        val pairing = field(lanCard, R.id.lan_code, "Код подключения", "", secret, "OST3:…").apply { isSaveEnabled = false }
        val fallback = field(lanCard, R.id.lan_ip, "IPv4 сохранённого ПК", saved.lan?.manualIp.orEmpty(), uri, "Необязательно")
        ui.add(lanCard, ui.button("Подключить ПК") {
            val ip = fallback.text.toString().trim()
            val code = pairing.text.toString().trim().ifEmpty { TranslationSettings.savedLanCode(this) }
            when {
                pairing.text.isNotBlank() -> connect(code)
                ip.isNotEmpty() && !LanConnection.isPrivateIpv4(ip) -> {
                    fallback.error = "Укажите IPv4 из домашней сети"
                    fallback.requestFocus()
                }
                LanConnection.parse(code, ip) == null -> {
                    pairing.error = "Вставьте полный код из окна сервера на ПК"
                    pairing.requestFocus()
                }
                else -> {
                    TranslationSettings.saveLan(this, code, ip, lanPreset)
                    finish()
                }
            }
        }, 16)

        ui.add(apiCard, ui.text("Речь · для экрана не требуется", 17f, bold = true))
        val speechAddress = field(apiCard, R.id.speech_address, "URL распознавания", saved.speech.address, uri, "…/v1/audio/transcriptions")
        val speechModel = field(apiCard, R.id.speech_model, "Модель распознавания", saved.speech.model, InputType.TYPE_CLASS_TEXT)
        val speechKey = field(apiCard, R.id.speech_key, "Ключ распознавания", saved.speech.key, secret, "Если нужен")
        ui.add(apiCard, ui.text("Перевод", 19f, bold = true), 20)
        val translationAddress = field(apiCard, R.id.translation_address, "URL перевода", saved.translation.address, uri, "…/v1/chat/completions")
        val translationModel = field(apiCard, R.id.translation_model, "Модель перевода", saved.translation.model, InputType.TYPE_CLASS_TEXT)
        val translationKey = field(apiCard, R.id.translation_key, "Ключ перевода", saved.translation.key, secret, "Если нужен")
        ui.add(apiCard, ui.button("Сохранить модели", primary = true) {
            val speech = ModelEndpoint(speechAddress.text.toString().trim(), speechModel.text.toString().trim(), speechKey.text.toString().trim())
            val translation = ModelEndpoint(translationAddress.text.toString().trim(), translationModel.text.toString().trim(), translationKey.text.toString().trim())
            when {
                !speech.isValid() && listOf(speech.address, speech.key, speech.model).any { it.isNotBlank() } -> reportInvalid(speechAddress, speechModel, speechKey, speech)
                !translation.isValid() -> reportInvalid(translationAddress, translationModel, translationKey, translation)
                else -> {
                    TranslationSettings(speech, translation).save(this)
                    finish()
                }
            }
        }, 16)
        select(lanCard, apiCard, tabs, savedInstanceState?.getBoolean("lan_tab") ?: (saved.lan != null || !saved.screenReady()))
    }

    private var lanPreset = SpeechFragmenter.Preset.ORIGINAL
    private var lanSelected = true

    private fun select(lan: View, api: View, tabs: LinearLayout, showLan: Boolean) {
        val changed = lanSelected != showLan
        lanSelected = showLan
        lan.visibility = if (showLan) View.VISIBLE else View.GONE
        api.visibility = if (showLan) View.GONE else View.VISIBLE
        if (changed && tabs.isLaidOut) (if (showLan) lan else api).reveal()
        for (index in 0 until tabs.childCount) {
            val button = tabs.getChildAt(index) as android.widget.Button
            val selected = (index == 0) == showLan
            button.isSelected = selected
            button.backgroundTintList = ColorStateList.valueOf(if (selected) Palette.accent else Palette.control)
            button.setTextColor(if (selected) Palette.onAccent else Palette.ink)
        }
    }

    override fun onSaveInstanceState(outState: Bundle) {
        super.onSaveInstanceState(outState)
        outState.putBoolean("lan_tab", lanSelected)
        outState.putString("lan_window", lanPreset.name)
    }

    private fun reportInvalid(address: EditText, model: EditText, key: EditText, endpoint: ModelEndpoint) {
        val invalidField = when {
            endpoint.model.isBlank() || endpoint.model.any { it.isISOControl() } ->
                model.also { it.error = "Укажите имя модели на сервере одной строкой" }
            !endpoint.validKey -> key.also { it.error = "Ключ должен содержать символы ASCII без пробелов" }
            else -> address.also { it.error = "Укажите полный HTTPS-адрес. HTTP доступен только для локального сервера." }
        }
        invalidField.requestFocus()
    }
}
