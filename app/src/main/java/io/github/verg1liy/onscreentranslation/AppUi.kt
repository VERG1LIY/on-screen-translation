package io.github.verg1liy.onscreentranslation

import android.app.Activity
import android.content.Context
import android.content.res.ColorStateList
import android.graphics.Color
import android.graphics.Typeface
import android.graphics.drawable.GradientDrawable
import android.graphics.drawable.RippleDrawable
import android.view.Gravity
import android.view.View
import android.view.ViewGroup
import android.widget.Button
import android.widget.LinearLayout
import android.widget.ScrollView
import android.widget.TextView

internal object Palette {
    val canvas = Color.rgb(17, 22, 34)
    val card = Color.rgb(26, 34, 50)
    val control = Color.rgb(38, 49, 68)
    val outline = Color.rgb(63, 76, 97)
    val ink = Color.rgb(248, 250, 255)
    val muted = Color.rgb(183, 197, 219)
    val accent = Color.rgb(197, 247, 129)
    val onAccent = Color.rgb(24, 42, 16)
}

internal fun Context.dp(value: Int): Int = (value * resources.displayMetrics.density + 0.5f).toInt()

internal class AppUi(private val activity: Activity) {
    fun page(): LinearLayout {
        val content = column()
        val margin = activity.dp(20 + (activity.resources.configuration.screenWidthDp - 580).coerceAtLeast(0) / 2)
        content.setPadding(margin, activity.dp(22), margin, activity.dp(28))
        val scroll = ScrollView(activity).apply {
            isFillViewport = true
            setBackgroundColor(Palette.canvas)
            clipToPadding = false
            isFocusableInTouchMode = true
            addView(content, ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT)
        }
        activity.setContentView(scroll)
        scroll.requestFocus()
        return content
    }

    fun column() = LinearLayout(activity).apply { orientation = LinearLayout.VERTICAL }

    fun card() = column().apply {
        val padding = activity.dp(16)
        setPadding(padding, padding, padding, padding)
        background = rounded(Palette.card, 20, Palette.outline)
    }

    fun text(value: String, size: Float, color: Int = Palette.ink, bold: Boolean = false) =
        TextView(activity).apply {
            text = value
            textSize = size
            setTextColor(color)
            if (bold) typeface = Typeface.create("sans-serif-medium", Typeface.NORMAL)
        }

    fun button(value: String, primary: Boolean = false, action: () -> Unit) =
        Button(activity).apply {
            text = value
            textSize = 15f
            isAllCaps = false
            minHeight = activity.dp(48)
            minimumHeight = activity.dp(48)
            gravity = Gravity.CENTER
            setPadding(activity.dp(12), activity.dp(8), activity.dp(12), activity.dp(8))
            setTextColor(if (primary) Palette.onAccent else Palette.ink)
            val fill = if (primary) Palette.accent else Palette.control
            background = RippleDrawable(
                ColorStateList.valueOf(if (primary) 0x24000000 else 0x24FFFFFF),
                rounded(fill, 14), rounded(Color.WHITE, 14)
            )
            stateListAnimator = null
            setOnClickListener { action() }
        }

    fun rounded(fill: Int, radius: Int, stroke: Int? = null) = GradientDrawable().apply {
        setColor(fill)
        cornerRadius = activity.dp(radius).toFloat()
        if (stroke != null) setStroke(activity.dp(1), stroke)
    }

    fun add(column: LinearLayout, view: View, top: Int = 0) {
        column.addView(view, LinearLayout.LayoutParams(
            ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT
        ).apply {
            topMargin = activity.dp(top)
        })
    }
}
