package io.github.verg1liy.onscreentranslation

import android.content.Context
import android.content.SharedPreferences
import android.graphics.Color
import android.graphics.PixelFormat
import android.graphics.Typeface
import android.graphics.drawable.GradientDrawable
import android.text.TextUtils
import android.text.SpannableStringBuilder
import android.text.Spanned
import android.text.style.ForegroundColorSpan
import android.util.DisplayMetrics
import android.view.Gravity
import android.view.MotionEvent
import android.view.View
import android.view.ViewConfiguration
import android.view.WindowManager
import android.widget.LinearLayout
import android.widget.ScrollView
import android.widget.TextView
import kotlin.math.abs
import kotlin.math.roundToInt

class OverlayWindow(private val context: Context, title: String, private val scrollCaption: Boolean, stop: () -> Unit) {
    private val windowManager = context.getSystemService(WindowManager::class.java)
    private val prefs = context.getSharedPreferences(PREFS, Context.MODE_PRIVATE)
    private val background = GradientDrawable().apply { cornerRadius = context.dp(18).toFloat() }
    private val panel = LinearLayout(context).apply {
        orientation = LinearLayout.VERTICAL
        background = this@OverlayWindow.background
        setPadding(context.dp(12), 0, context.dp(4), 0)
    }
    private val grip = TextView(context).apply {
        text = title
        textSize = 13f
        setTextColor(if (android.os.Build.VERSION.SDK_INT >= 31) context.getColor(android.R.color.system_accent1_200) else Color.rgb(180,251,197))
        typeface = Typeface.create("sans-serif-medium", Typeface.NORMAL)
        gravity = Gravity.CENTER_VERTICAL
        isSingleLine = true
        ellipsize = TextUtils.TruncateAt.END
    }
    private val caption = TextView(context).apply {
        textSize = 18f
        setTextColor(Color.rgb(243,248,249))
        setPadding(context.dp(2), 0, context.dp(8), 0)
        if (scrollCaption) gravity = Gravity.BOTTOM
    }
    private val scroll = if (scrollCaption) ScrollView(context).apply {
        isFillViewport = true
        isVerticalScrollBarEnabled = true
        addView(caption)
    } else null
    private val history = ArrayDeque<String>()
    private var activeCaption = ""
    private var finishedCaption = false
    private var following = true
    private val followLatest = Runnable {
        scroll?.let { it.scrollTo(0, caption.height) }
    }
    private val params = WindowManager.LayoutParams(
        0, 0,
        WindowManager.LayoutParams.TYPE_APPLICATION_OVERLAY,
        WindowManager.LayoutParams.FLAG_NOT_FOCUSABLE,
        PixelFormat.TRANSLUCENT
    ).apply {
        gravity = Gravity.TOP or Gravity.LEFT
    }
    private val listener = SharedPreferences.OnSharedPreferenceChangeListener { _, key ->
        if (key == WIDTH || key == HEIGHT || key == OPACITY) refreshBounds()
    }
    private var attached = false

    init {
        val header = LinearLayout(context).apply {
            gravity = Gravity.CENTER_VERTICAL
            addView(grip, LinearLayout.LayoutParams(0, context.dp(44), 1f))
            addView(control("×", "Закрыть окно").apply {
                setOnClickListener { stop() }
            }, LinearLayout.LayoutParams(context.dp(48), context.dp(44)))
        }
        panel.addView(header)
        panel.addView(scroll ?: caption, LinearLayout.LayoutParams(LinearLayout.LayoutParams.MATCH_PARENT, 0, 1f))
        scroll?.setOnScrollChangeListener { view, _, _, _, _ ->
            following = !view.canScrollVertically(1)
        }
        val resize = control("↘", "Изменить размер окна").apply {
            setOnClickListener {
                val expanded = prefs.getInt(HEIGHT, DEFAULT_HEIGHT) < 40
                prefs.edit().putInt(WIDTH, if (expanded) 90 else DEFAULT_WIDTH)
                    .putInt(HEIGHT, if (expanded) 42 else DEFAULT_HEIGHT).apply()
            }
        }
        panel.addView(resize, LinearLayout.LayoutParams(context.dp(48), context.dp(38)).apply {
            gravity = Gravity.END
        })
        trackGesture(grip, resizing = false)
        trackGesture(resize, resizing = true)
    }

    private fun control(symbol: String, label: String) = TextView(context).apply {
        text = symbol
        contentDescription = label
        textSize = 24f
        gravity = Gravity.CENTER
        setTextColor(Color.rgb(192,207,208))
    }

    fun show() {
        val bounds = displayMetrics()
        applySize(bounds)
        params.x = prefs.getInt("x", (bounds.widthPixels - params.width) / 2)
        params.y = prefs.getInt("y", bounds.heightPixels * 2 / 3)
        clampPosition(bounds)
        windowManager.addView(panel, params)
        attached = true
        panel.reveal()
        prefs.registerOnSharedPreferenceChangeListener(listener)
    }

    fun refreshBounds() {
        val bounds = displayMetrics()
        applySize(bounds)
        clampPosition(bounds)
        if (attached) windowManager.updateViewLayout(panel, params)
    }

    fun update(text: String) {
        if (scrollCaption) {
            render(text)
            return
        }
        val prior = caption.text.toString()
        if (prior == text) return
        val oldScroll = caption.scrollY
        caption.text = text
        caption.scrollTo(0, if (text.startsWith(prior)) oldScroll else 0)
    }

    fun translation(text: String, final: Boolean) {
        if (finishedCaption) {
            if (history.size == 60) history.removeFirst()
            history.addLast(activeCaption)
        }
        activeCaption = text
        finishedCaption = final
        render(text)
    }

    private fun render(text: String) {
        val content = SpannableStringBuilder()
        history.forEach { content.append(it).append('\n') }
        if (finishedCaption && text != activeCaption) content.append(activeCaption).append('\n')
        if (content.isNotEmpty()) content.setSpan(
            ForegroundColorSpan(Color.rgb(192,207,208)), 0, content.length, Spanned.SPAN_EXCLUSIVE_EXCLUSIVE
        )
        content.append(text)
        val atBottom = following
        caption.text = content
        scroll?.removeCallbacks(followLatest)
        if (atBottom) scroll?.post(followLatest)
    }

    fun close() {
        prefs.unregisterOnSharedPreferenceChangeListener(listener)
        scroll?.removeCallbacks(followLatest)
        if (attached) {
            attached = false
            windowManager.removeViewImmediate(panel)
        }
    }

    private fun trackGesture(control: View, resizing: Boolean) {
        val slop = ViewConfiguration.get(context).scaledTouchSlop
        var downX = 0f
        var downY = 0f
        var initialX = 0
        var initialY = 0
        var initialWidth = 0
        var initialHeight = 0
        var moved = false
        control.setOnTouchListener { view, event ->
            val bounds = displayMetrics()
            when (event.actionMasked) {
                MotionEvent.ACTION_DOWN -> {
                    downX = event.rawX
                    downY = event.rawY
                    initialX = params.x
                    initialY = params.y
                    initialWidth = params.width
                    initialHeight = params.height
                    moved = false
                    true
                }
                MotionEvent.ACTION_MOVE -> {
                    val dx = (event.rawX - downX).roundToInt()
                    val dy = (event.rawY - downY).roundToInt()
                    if (moved || abs(dx) > slop || abs(dy) > slop) {
                        moved = true
                        if (resizing) {
                            params.width = widthOf(initialWidth + dx, bounds)
                            params.height = heightOf(initialHeight + dy, bounds)
                        } else {
                            params.x = initialX + dx
                            params.y = initialY + dy
                        }
                        clampPosition(bounds)
                        windowManager.updateViewLayout(panel, params)
                    }
                    true
                }
                MotionEvent.ACTION_UP, MotionEvent.ACTION_CANCEL -> {
                    if (moved) {
                        prefs.edit().putInt("x", params.x).putInt("y", params.y).apply {
                            if (resizing) {
                                putInt(WIDTH, (params.width * 100f / bounds.widthPixels).roundToInt().coerceIn(MIN_WIDTH, MAX_WIDTH))
                                putInt(HEIGHT, (params.height * 100f / bounds.heightPixels).roundToInt().coerceIn(MIN_HEIGHT, MAX_HEIGHT))
                            }
                        }.apply()
                    } else if (resizing && event.actionMasked == MotionEvent.ACTION_UP) {
                        view.performClick()
                    }
                    true
                }
                else -> false
            }
        }
    }

    private fun applySize(bounds: DisplayMetrics) {
        params.width = widthOf(bounds.widthPixels * prefs.getInt(WIDTH, DEFAULT_WIDTH) / 100, bounds)
        params.height = heightOf(bounds.heightPixels * prefs.getInt(HEIGHT, DEFAULT_HEIGHT) / 100, bounds)
        val alpha = prefs.getInt(OPACITY, 86).coerceIn(20, 100) * 255 / 100
        background.setColor(Color.argb(alpha, 23, 33, 36))
        background.setStroke(context.dp(1), Color.argb(alpha / 2, 161, 210, 183))
    }

    private fun widthOf(pixels: Int, bounds: DisplayMetrics): Int {
        val max = bounds.widthPixels * MAX_WIDTH / 100
        val min = maxOf(context.dp(168), bounds.widthPixels * MIN_WIDTH / 100).coerceAtMost(max)
        return pixels.coerceIn(min, max)
    }

    private fun heightOf(pixels: Int, bounds: DisplayMetrics): Int {
        val max = bounds.heightPixels * MAX_HEIGHT / 100
        val min = maxOf(context.dp(126), bounds.heightPixels * MIN_HEIGHT / 100).coerceAtMost(max)
        return pixels.coerceIn(min, max)
    }

    private fun clampPosition(bounds: DisplayMetrics) {
        params.x = params.x.coerceIn(0, (bounds.widthPixels - params.width).coerceAtLeast(0))
        params.y = params.y.coerceIn(0, (bounds.heightPixels - params.height).coerceAtLeast(0))
    }

    @Suppress("DEPRECATION")
    private fun displayMetrics() = DisplayMetrics().also { windowManager.defaultDisplay.getMetrics(it) }

    companion object {
        const val PREFS = "overlay"
        const val WIDTH = "width"
        const val HEIGHT = "height"
        const val OPACITY = "opacity"
        const val MIN_WIDTH = 36
        const val MAX_WIDTH = 98
        const val DEFAULT_WIDTH = 86
        const val MIN_HEIGHT = 18
        const val MAX_HEIGHT = 72
        const val DEFAULT_HEIGHT = 24
    }
}
