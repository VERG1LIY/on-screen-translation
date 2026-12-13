package io.github.verg1liy.onscreentranslation

import android.content.Context
import android.content.SharedPreferences
import android.graphics.Color
import android.graphics.PixelFormat
import android.graphics.drawable.GradientDrawable
import android.text.method.ScrollingMovementMethod
import android.util.DisplayMetrics
import android.view.Gravity
import android.view.MotionEvent
import android.view.WindowManager
import android.widget.Button
import android.widget.LinearLayout
import android.widget.TextView

class OverlayWindow(context: Context, title: String, scrollCaption: Boolean, stop: () -> Unit) {
    private val windowManager = context.getSystemService(WindowManager::class.java)
    private val prefs = context.getSharedPreferences(PREFS, Context.MODE_PRIVATE)
    private val density = context.resources.displayMetrics.density
    private val background = GradientDrawable().apply { cornerRadius = dp(15).toFloat() }
    private val panel = LinearLayout(context).apply {
        orientation = LinearLayout.VERTICAL
        background = this@OverlayWindow.background
        setPadding(dp(13), dp(3), dp(9), dp(11))
    }
    private val grip = TextView(context).apply {
        text = title
        textSize = 14f
        setTextColor(Color.rgb(179, 220, 245))
        gravity = Gravity.CENTER_VERTICAL
    }
    private val caption = TextView(context).apply {
        textSize = 17f
        setTextColor(Color.WHITE)
        minLines = 2
        if (scrollCaption) {
            maxHeight = dp(160)
            movementMethod = ScrollingMovementMethod.getInstance()
        } else {
            maxLines = 4
        }
    }
    private val params = WindowManager.LayoutParams(
        0, WindowManager.LayoutParams.WRAP_CONTENT,
        WindowManager.LayoutParams.TYPE_APPLICATION_OVERLAY,
        WindowManager.LayoutParams.FLAG_NOT_FOCUSABLE,
        PixelFormat.TRANSLUCENT
    ).apply {
        gravity = Gravity.TOP or Gravity.LEFT
    }
    private val listener = SharedPreferences.OnSharedPreferenceChangeListener { _, key ->
        if (key == WIDTH || key == OPACITY) {
            applyStyle()
            if (attached) windowManager.updateViewLayout(panel, params)
        }
    }
    private var attached = false

    init {
        val header = LinearLayout(context).apply {
            gravity = Gravity.CENTER_VERTICAL
            addView(grip, LinearLayout.LayoutParams(0, dp(46), 1f))
            addView(Button(context).apply {
                text = "Закрыть"
                isAllCaps = false
                setOnClickListener { stop() }
            })
        }
        panel.addView(header)
        panel.addView(caption)
        panel.addOnLayoutChangeListener { _, _, top, _, bottom, _, oldTop, _, oldBottom ->
            if (attached && bottom - top != oldBottom - oldTop) {
                val oldY = params.y
                clampPosition()
                if (params.y != oldY) windowManager.updateViewLayout(panel, params)
            }
        }
        configureDrag()
    }

    fun show() {
        val metrics = displayMetrics()
        applyStyle()
        params.x = prefs.getInt("x", (metrics.widthPixels - params.width) / 2)
        params.y = prefs.getInt("y", metrics.heightPixels * 2 / 3)
        clampPosition()
        windowManager.addView(panel, params)
        attached = true
        prefs.registerOnSharedPreferenceChangeListener(listener)
    }

    fun update(text: String) {
        if (caption.text == text) return
        caption.text = text
        caption.scrollTo(0, 0)
    }

    fun close() {
        prefs.unregisterOnSharedPreferenceChangeListener(listener)
        if (attached) {
            attached = false
            windowManager.removeViewImmediate(panel)
        }
    }

    private fun configureDrag() {
        var downX = 0f
        var downY = 0f
        var startX = 0
        var startY = 0
        grip.setOnTouchListener { view, event ->
            when (event.actionMasked) {
                MotionEvent.ACTION_DOWN -> {
                    downX = event.rawX
                    downY = event.rawY
                    startX = params.x
                    startY = params.y
                    true
                }
                MotionEvent.ACTION_MOVE -> {
                    params.x = startX + (event.rawX - downX).toInt()
                    params.y = startY + (event.rawY - downY).toInt()
                    clampPosition()
                    windowManager.updateViewLayout(panel, params)
                    true
                }
                MotionEvent.ACTION_UP, MotionEvent.ACTION_CANCEL -> {
                    prefs.edit().putInt("x", params.x).putInt("y", params.y).apply()
                    if (event.actionMasked == MotionEvent.ACTION_UP) view.performClick()
                    true
                }
                else -> false
            }
        }
    }

    private fun applyStyle() {
        params.width = displayMetrics().widthPixels * prefs.getInt(WIDTH, 86) / 100
        val alpha = prefs.getInt(OPACITY, 86) * 255 / 100
        background.setColor(Color.argb(alpha, 19, 26, 38))
        clampPosition()
    }

    private fun clampPosition() {
        val metrics = displayMetrics()
        params.x = params.x.coerceIn(0, (metrics.widthPixels - params.width).coerceAtLeast(0))
        params.y = params.y.coerceIn(0, (metrics.heightPixels - panel.height.coerceAtLeast(dp(125))).coerceAtLeast(0))
    }

    @Suppress("DEPRECATION")
    private fun displayMetrics() = DisplayMetrics().also { windowManager.defaultDisplay.getMetrics(it) }
    private fun dp(value: Int) = (value * density).toInt()

    companion object {
        const val PREFS = "overlay"
        const val WIDTH = "width"
        const val OPACITY = "opacity"
    }
}
