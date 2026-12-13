package io.github.verg1liy.onscreentranslation

import android.app.Activity
import android.content.Context
import android.os.Bundle
import android.text.InputType
import android.widget.Button
import android.widget.EditText
import android.widget.LinearLayout
import android.widget.ScrollView
import android.widget.TextView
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
    val lan: LanConnection? = null
) {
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

        fun saveLan(context: Context, code: String, ip: String) {
            context.getSharedPreferences(PREFS, Context.MODE_PRIVATE).edit()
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
            return TranslationSettings(endpoint("speech"), endpoint("translation"), lan)
        }
    }
}

class ModelSettingsActivity : Activity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        val saved = TranslationSettings.read(this)
        val content = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            val padding = (24 * resources.displayMetrics.density).toInt()
            setPadding(padding, padding, padding, padding)
        }

        fun label(value: String, size: Float): TextView = TextView(this).apply {
            text = value
            textSize = size
            content.addView(this)
        }

        fun field(id: Int, title: String, value: String, type: Int, example: String? = null): EditText {
            val fieldLabel = label(title, 14f)
            return EditText(this).apply {
                this.id = id
                fieldLabel.labelFor = id
                isSingleLine = true
                inputType = type
                hint = example
                setText(value)
                content.addView(this)
            }
        }

        label("Перевод через ПК по Wi-Fi", 24f)
        if (saved.lan != null) label("ПК привязан. Можно начать перевод.", 16f)
        val secret = InputType.TYPE_CLASS_TEXT or InputType.TYPE_TEXT_VARIATION_PASSWORD
        val savedIp = saved.lan?.manualIp.orEmpty()
        val pairing = field(R.id.lan_code, "Код подключения с ПК", "", secret, "OST2.…")
        val fallback = field(
            R.id.lan_ip, "Резервный IP ПК (если поиск заблокирован сетью)", savedIp,
            InputType.TYPE_CLASS_TEXT or InputType.TYPE_TEXT_VARIATION_URI, "Необязательно"
        )
        content.addView(Button(this).apply {
            text = "Подключить ПК"
            isAllCaps = false
            setOnClickListener {
                val ip = fallback.text.toString().trim()
                if (ip.isNotEmpty() && !LanConnection.isPrivateIpv4(ip)) {
                    fallback.error = "Укажите IPv4 из домашней сети"
                    fallback.requestFocus()
                    return@setOnClickListener
                }
                val code = pairing.text.toString().trim().ifEmpty {
                    TranslationSettings.savedLanCode(this@ModelSettingsActivity)
                }
                if (LanConnection.parse(code, ip) == null) {
                    pairing.error = "Вставьте полный код из окна сервера на ПК"
                    pairing.requestFocus()
                } else {
                    TranslationSettings.saveLan(this@ModelSettingsActivity, code, ip)
                    finish()
                }
            }
        })

        label("Собственные серверы моделей", 20f)
        label(
            "Укажите адреса OpenAI-совместимых серверов. " +
                "Первый получает фрагменты звука, второй — распознанный текст. " +
                "Можно использовать модели на своём компьютере.",
            16f
        )
        val uri = InputType.TYPE_CLASS_TEXT or InputType.TYPE_TEXT_VARIATION_URI
        val speechAddress = field(R.id.speech_address, "URL распознавания", saved.speech.address, uri, "…/v1/audio/transcriptions")
        val speechModel = field(R.id.speech_model, "Модель распознавания", saved.speech.model, InputType.TYPE_CLASS_TEXT)
        val speechKey = field(R.id.speech_key, "Ключ распознавания (если нужен)", saved.speech.key, secret)
        val translationAddress = field(
            R.id.translation_address, "URL перевода", saved.translation.address, uri, "…/v1/chat/completions"
        )
        val translationModel = field(R.id.translation_model, "Модель перевода", saved.translation.model, InputType.TYPE_CLASS_TEXT)
        val translationKey = field(R.id.translation_key, "Ключ перевода (если нужен)", saved.translation.key, secret)
        content.addView(Button(this).apply {
            text = "Сохранить модели"
            isAllCaps = false
            setOnClickListener {
                val speech = ModelEndpoint(
                    speechAddress.text.toString().trim(),
                    speechModel.text.toString().trim(),
                    speechKey.text.toString().trim()
                )
                val translation = ModelEndpoint(
                    translationAddress.text.toString().trim(),
                    translationModel.text.toString().trim(),
                    translationKey.text.toString().trim()
                )
                when {
                    !speech.isValid() -> reportInvalid(speechAddress, speechModel, speechKey, speech)
                    !translation.isValid() -> reportInvalid(translationAddress, translationModel, translationKey, translation)
                    else -> {
                        TranslationSettings(speech, translation).save(this@ModelSettingsActivity)
                        finish()
                    }
                }
            }
        })
        setContentView(ScrollView(this).apply {
            isFocusableInTouchMode = true
            addView(content)
        })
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
