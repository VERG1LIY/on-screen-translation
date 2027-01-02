package io.github.verg1liy.onscreentranslation

import android.annotation.SuppressLint
import android.app.Activity
import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.app.Service
import android.content.Intent
import android.content.res.Configuration
import android.content.pm.ServiceInfo
import android.media.AudioAttributes
import android.media.AudioFormat
import android.media.AudioPlaybackCaptureConfiguration
import android.media.AudioRecord
import android.media.projection.MediaProjection
import android.media.projection.MediaProjectionManager
import android.os.Build
import android.os.Handler
import android.os.IBinder
import android.os.Looper
import android.provider.Settings
import android.util.Log
import android.widget.Toast
import kotlin.math.sqrt

class CaptureService : Service() {
    private val main = Handler(Looper.getMainLooper())
    private var scanner: ScreenScanner? = null
    private var overlay: OverlayWindow? = null
    private var projection: MediaProjection? = null
    private var capture: PlaybackMonitor? = null
    private var translator: SpeechTranslation? = null
    private var stopping = false
    private val projectionCallback = object : MediaProjection.Callback() {
        override fun onStop() = endSession()
    }

    override fun onBind(intent: Intent?): IBinder? = null

    override fun onStartCommand(intent: Intent?, flags: Int, startId: Int): Int {
        val action = intent?.action
        if (action == STOP || (action != SCREEN && action != CAPTURE && action != DEMO)) {
            endSession()
            return START_NOT_STICKY
        }
        if (isActive) return START_NOT_STICKY

        try {
            if (action == SCREEN) {
                startForeground(NOTIFICATION_ID, buildNotification("Перевод экрана по нажатию «Ая»"),
                    ServiceInfo.FOREGROUND_SERVICE_TYPE_MEDIA_PROJECTION)
                check(Settings.canDrawOverlays(this))
                val manager = getSystemService(MediaProjectionManager::class.java)
                val session = requireNotNull(manager.getMediaProjection(Activity.RESULT_OK,
                    requireNotNull(intent?.projectionData())))
                projection = session
                session.registerCallback(projectionCallback, main)
                scanner = ScreenScanner(this, session, ::endSession)
                scanner?.show()
                screenActive = true
                isActive = true
                return START_NOT_STICKY
            }
            val demo = action == DEMO
            val translate = !demo && intent?.getBooleanExtra(TRANSLATE, false) == true
            val serviceType = when {
                !demo -> ServiceInfo.FOREGROUND_SERVICE_TYPE_MEDIA_PROJECTION
                Build.VERSION.SDK_INT >= 34 -> ServiceInfo.FOREGROUND_SERVICE_TYPE_SPECIAL_USE
                else -> 0
            }
            val title = when {
                demo -> "Демо субтитров"
                translate -> "Перевод речи"
                else -> "Захват звука видео"
            }
            val notification = when {
                demo -> "Открыто демо субтитров"
                translate -> "Включён перевод речи из видео"
                else -> "Включён захват звука видео"
            }
            startForeground(NOTIFICATION_ID, buildNotification(notification), serviceType)
            check(Settings.canDrawOverlays(this)) { "Overlay permission missing" }
            overlay = OverlayWindow(this, title, translate || demo, ::endSession)
                .also { it.show() }
            isActive = true
            if (demo) showDemo(0)
            else startCapture(requireNotNull(intent?.projectionData()), translate)
        } catch (error: RuntimeException) {
            fail(error)
        }
        return START_NOT_STICKY
    }

    override fun onConfigurationChanged(newConfig: Configuration) {
        super.onConfigurationChanged(newConfig)
        overlay?.refreshBounds()
        scanner?.resize()
    }

    private fun buildNotification(title: String): Notification {
        val notifications = getSystemService(NotificationManager::class.java)
        notifications.createNotificationChannel(
            NotificationChannel(CHANNEL_ID, "Перевод поверх видео", NotificationManager.IMPORTANCE_LOW)
        )
        val pendingFlags = PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT
        val open = PendingIntent.getActivity(this, 0, Intent(this, MainActivity::class.java), pendingFlags)
        val stop = PendingIntent.getService(
            this, 1, Intent(this, CaptureService::class.java).setAction(STOP), pendingFlags
        )
        return Notification.Builder(this, CHANNEL_ID)
            .setSmallIcon(android.R.drawable.ic_media_play)
            .setContentTitle(title)
            .setContentIntent(open)
            .setOngoing(true)
            .addAction(Notification.Action.Builder(null, "Остановить", stop).build())
            .build()
    }

    @Suppress("DEPRECATION")
    private fun Intent.projectionData(): Intent? {
        return if (Build.VERSION.SDK_INT >= 33) getParcelableExtra(PROJECTION_DATA, Intent::class.java)
        else getParcelableExtra(PROJECTION_DATA)
    }

    private fun startCapture(data: Intent, translate: Boolean) {
        val manager = getSystemService(MediaProjectionManager::class.java)
        val mediaProjection = requireNotNull(manager.getMediaProjection(Activity.RESULT_OK, data))
        projection = mediaProjection
        mediaProjection.registerCallback(projectionCallback, main)
        val translation = if (translate) {
            val settings = TranslationSettings.read(this)
            check(settings.isValid()) { "Invalid model settings" }
            SpeechTranslation(settings, main,
                { text, final -> overlay?.translation(text, final) },
                { text -> overlay?.update(text) }).also { translator = it }
        } else null
        overlay?.update(if (translate) "Включите видео с английской речью." else "Включите видео. Ожидание звука…")
        capture = PlaybackMonitor(
            mediaProjection, main, if (translate) null else ::showSignal, translation?.let { it::accept }, ::fail
        ).also { it.start() }
    }

    private fun showSignal(rms: Double) {
        if (rms < 0.001) {
            overlay?.update("Звук пока не поступает. Включите видео в приложении, где разрешён захват.")
            return
        }
        val percent = (rms * 100).toInt().coerceIn(1, 100)
        overlay?.update("Звук видео поступает · уровень $percent%")
    }

    private fun showDemo(index: Int) {
        val captions = listOf(
            "Так будет выглядеть русский перевод.",
            "Текст обновляется по фразам.",
            "Окно можно передвинуть поверх видео."
        )
        overlay?.translation(captions[index % captions.size], final = true)
        main.postDelayed({ showDemo((index + 1) % captions.size) }, 2600)
    }

    private fun fail(error: RuntimeException) {
        Log.w("OnScreenTranslation", "Session could not continue", error)
        Toast.makeText(this, "Не удалось запустить или продолжить сеанс.", Toast.LENGTH_LONG).show()
        endSession()
    }

    private fun endSession() {
        if (stopping) return
        stopping = true
        translator?.close()
        translator = null
        stopForeground(STOP_FOREGROUND_REMOVE)
        stopSelf()
    }

    override fun onDestroy() {
        stopping = true
        main.removeCallbacksAndMessages(null)
        translator?.close()
        translator = null
        capture?.close()
        capture = null
        scanner?.close()
        scanner = null
        screenActive = false
        projection?.let {
            it.unregisterCallback(projectionCallback)
            it.stop()
        }
        projection = null
        overlay?.close()
        overlay = null
        isActive = false
        super.onDestroy()
    }

    companion object {
        var screenActive = false
            private set
        const val SCREEN = "io.github.verg1liy.onscreentranslation.SCREEN"
        const val CAPTURE = "io.github.verg1liy.onscreentranslation.CAPTURE"
        const val DEMO = "io.github.verg1liy.onscreentranslation.DEMO"
        const val PROJECTION_DATA = "projection_data"
        const val TRANSLATE = "translate_capture"
        private const val STOP = "io.github.verg1liy.onscreentranslation.STOP"
        private const val CHANNEL_ID = "translation_session"
        private const val NOTIFICATION_ID = 101

        private val sessionObservers = mutableSetOf<(Boolean) -> Unit>()

        var isActive = false
            private set(value) {
                if (field == value) return
                field = value
                sessionObservers.toList().forEach { it(value) }
            }

        internal fun observeSession(observer: (Boolean) -> Unit) {
            sessionObservers.add(observer)
            observer(isActive)
        }

        internal fun removeSessionObserver(observer: (Boolean) -> Unit) {
            sessionObservers.remove(observer)
        }
    }
}

private class PlaybackMonitor(
    private val projection: MediaProjection,
    private val main: Handler,
    private val onLevel: ((Double) -> Unit)?,
    private val onSamples: ((ShortArray, Int, Double) -> Unit)?,
    private val onFailure: (RuntimeException) -> Unit
) {
    private val lock = Any()
    @Volatile private var closed = false
    private var record: AudioRecord? = null

    fun start() {
        Thread(::monitor, "playback-audio").start()
    }

    fun close() {
        synchronized(lock) {
            closed = true
            record?.let {
                runCatching {
                    if (it.recordingState == AudioRecord.RECORDSTATE_RECORDING) it.stop()
                }
            }
        }
    }

    @SuppressLint("MissingPermission")
    private fun monitor() {
        var audio: AudioRecord? = null
        try {
            val format = AudioFormat.Builder()
                .setEncoding(AudioFormat.ENCODING_PCM_16BIT)
                .setSampleRate(PLAYBACK_SAMPLE_RATE)
                .setChannelMask(AudioFormat.CHANNEL_IN_MONO)
                .build()
            val minimum = AudioRecord.getMinBufferSize(
                PLAYBACK_SAMPLE_RATE, AudioFormat.CHANNEL_IN_MONO, AudioFormat.ENCODING_PCM_16BIT
            )
            check(minimum > 0) { "Unsupported playback capture format" }
            val configuration = AudioPlaybackCaptureConfiguration.Builder(projection)
                .addMatchingUsage(AudioAttributes.USAGE_MEDIA)
                .addMatchingUsage(AudioAttributes.USAGE_GAME)
                .addMatchingUsage(AudioAttributes.USAGE_UNKNOWN)
                .build()
            val input = AudioRecord.Builder().setAudioFormat(format)
                .setBufferSizeInBytes(maxOf(minimum, PLAYBACK_SAMPLE_RATE / 5 * 2))
                .setAudioPlaybackCaptureConfig(configuration).build()
            audio = input
            synchronized(lock) {
                if (closed) return
                check(input.state == AudioRecord.STATE_INITIALIZED)
                input.startRecording()
                record = input
            }
            val samples = ShortArray(PLAYBACK_SAMPLE_RATE / (if (onSamples == null) 8 else 25))
            while (!closed) {
                val count = input.read(samples, 0, samples.size, AudioRecord.READ_BLOCKING)
                if (closed) break
                check(count >= 0) { "Playback read error: $count" }
                if (count == 0) continue
                var squares = 0.0
                for (index in 0 until count) {
                    val sample = samples[index] / 32768.0
                    squares += sample * sample
                }
                val level = sqrt(squares / count)
                onSamples?.invoke(samples, count, level)
                onLevel?.let { callback -> main.post { if (!closed) callback(level) } }
            }
        } catch (error: RuntimeException) {
            main.post { if (!closed) onFailure(error) }
        } finally {
            synchronized(lock) {
                record = null
                audio?.release()
            }
        }
    }
}
