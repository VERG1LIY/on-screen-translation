package io.github.verg1liy.onscreentranslation

import android.animation.ObjectAnimator
import android.animation.PropertyValuesHolder
import android.animation.StateListAnimator
import android.animation.ValueAnimator
import android.app.Activity
import android.view.animation.PathInterpolator
import android.view.animation.OvershootInterpolator
import android.transition.AutoTransition
import android.transition.TransitionManager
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
    var canvas = 0
    var card = 0
    var control = 0
    var outline = 0
    var ink = 0
    var muted = 0
    var accent = 0
    var onAccent = 0
    var lilac = 0
    var highlight = 0
    var language = 0

    private fun mix(base: Int, tint: Int, amount: Float): Int {
        fun channel(a: Int, b: Int) = (a + (b - a) * amount + .5f).toInt()
        return Color.rgb(channel(Color.red(base), Color.red(tint)),
            channel(Color.green(base), Color.green(tint)),
            channel(Color.blue(base), Color.blue(tint)))
    }

    fun follow(activity: Activity) {
        val night = activity.resources.configuration.uiMode and
            android.content.res.Configuration.UI_MODE_NIGHT_MASK == android.content.res.Configuration.UI_MODE_NIGHT_YES
        if (android.os.Build.VERSION.SDK_INT >= 31) {
            fun tone(dark: Int, light: Int) = activity.getColor(if (night) dark else light)
            canvas = tone(android.R.color.system_neutral1_900, android.R.color.system_neutral1_50)
            card = tone(android.R.color.system_neutral2_800, android.R.color.system_neutral2_100)
            control = tone(android.R.color.system_neutral2_700, android.R.color.system_neutral2_200)
            outline = tone(android.R.color.system_neutral2_600, android.R.color.system_neutral2_300)
            ink = tone(android.R.color.system_neutral1_50, android.R.color.system_neutral1_900)
            muted = tone(android.R.color.system_neutral2_200, android.R.color.system_neutral2_700)
            accent = tone(android.R.color.system_accent1_200, android.R.color.system_accent1_700)
            lilac = tone(android.R.color.system_accent3_200, android.R.color.system_accent3_700)
        } else {
            fun tone(dark: String, light: String) = Color.parseColor(if (night) dark else light)
            canvas = tone("#101A1F", "#F5FAF7")
            card = tone("#243337", "#E1EDE6")
            control = tone("#34464B", "#D0E2D9")
            outline = tone("#4D6264", "#AAC0B3")
            ink = tone("#F3F8F9", "#14271F")
            muted = tone("#C0CFD0", "#39574B")
            accent = tone("#B4FBC5", "#146346")
            lilac = tone("#D8CAEF", "#624B82")
        }
        // Use the system accent as a tint on the card, keeping the foreground legible.
        val seed = accent
        val secondary = mix(seed, lilac, .35f)
        val neutral = card
        canvas = mix(canvas, neutral, if (night) .38f else .18f)
        card = mix(neutral, seed, if (night) .035f else .012f)
        control = mix(card, control, .72f)
        ink = mix(ink, canvas, .09f)
        muted = mix(muted, ink, .15f)
        highlight = mix(seed, ink, .25f)
        onAccent = mix(ink, if (night) Color.WHITE else Color.BLACK, .55f)
        accent = mix(card, seed, if (night) .33f else .25f)
        language = mix(card, seed, .15f)
        lilac = mix(card, secondary, if (night) .25f else .19f)
        @Suppress("DEPRECATION")
        with(activity.window) {
            statusBarColor = canvas
            navigationBarColor = canvas
            decorView.systemUiVisibility = if (night) 0 else View.SYSTEM_UI_FLAG_LIGHT_STATUS_BAR or
                View.SYSTEM_UI_FLAG_LIGHT_NAVIGATION_BAR
        }
    }
}

internal fun View.reveal(delay: Long = 0) {
    if (!ValueAnimator.areAnimatorsEnabled()) return
    animate().cancel()
    alpha = 0f
    translationY = context.dp(18).toFloat()
    animate().alpha(1f).translationY(0f).setStartDelay(delay).setDuration(380)
        .setInterpolator(PathInterpolator(.18f, .85f, .22f, 1f)).start()
}

private fun View.pressMotion() {
    fun scale(to: Float, time: Long) = ObjectAnimator.ofPropertyValuesHolder(
        this, PropertyValuesHolder.ofFloat("scaleX", to), PropertyValuesHolder.ofFloat("scaleY", to)
    ).apply {
        duration = time
        if (to == 1f) interpolator = OvershootInterpolator(1.35f)
    }
    stateListAnimator = StateListAnimator().apply {
        addState(intArrayOf(android.R.attr.state_pressed), scale(.974f, 95))
        addState(intArrayOf(), scale(1f, 320))
    }
}

internal fun Context.dp(value: Int): Int = (value * resources.displayMetrics.density + 0.5f).toInt()

internal class AppUi(private val activity: Activity) {
    init { Palette.follow(activity) }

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
        content.post {
            for (i in 0 until content.childCount) content.getChildAt(i).reveal(i.coerceAtMost(5) * 32L)
        }
        return content
    }

    fun column() = LinearLayout(activity).apply { orientation = LinearLayout.VERTICAL }

    fun card() = column().apply {
        val padding = activity.dp(20)
        setPadding(padding, padding, padding, padding)
        background = rounded(Palette.card, 30)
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
            minHeight = activity.dp(if (primary) 58 else 50)
            minimumHeight = activity.dp(if (primary) 58 else 50)
            gravity = Gravity.CENTER
            setPadding(activity.dp(12), activity.dp(8), activity.dp(12), activity.dp(8))
            setTextColor(if (primary) Palette.onAccent else Palette.ink)
            val fill = if (primary) Palette.accent else Palette.control
            background = RippleDrawable(
                ColorStateList.valueOf(if (primary) 0x24000000 else 0x24FFFFFF),
                rounded(fill, 32), rounded(Color.WHITE, 32)
            )
            pressMotion()
            setOnClickListener { action() }
        }

    fun row(title: String, icon: Int, tint: Int, first: Boolean = false, last: Boolean = false,
            action: () -> Unit): LinearLayout {
        val top = activity.dp(if (first) 28 else 6).toFloat()
        val bottom = activity.dp(if (last) 28 else 6).toFloat()
        fun shape(color: Int) = GradientDrawable().apply {
            setColor(color)
            cornerRadii = floatArrayOf(top,top,top,top,bottom,bottom,bottom,bottom)
        }
        return LinearLayout(activity).apply {
            orientation = LinearLayout.HORIZONTAL
            gravity = Gravity.CENTER_VERTICAL
            setPadding(activity.dp(16), activity.dp(13), activity.dp(18), activity.dp(13))
            background = RippleDrawable(ColorStateList.valueOf(0x24FFFFFF), shape(Palette.card), shape(Color.WHITE))
            isFocusable = true
            contentDescription = title
            setOnClickListener { action() }
            pressMotion()
            addView(android.widget.ImageView(activity).apply {
                background = rounded(tint, 24)
                setImageResource(icon)
                setColorFilter(Palette.onAccent)
                val space = activity.dp(10)
                setPadding(space, space, space, space)
                importantForAccessibility = View.IMPORTANT_FOR_ACCESSIBILITY_NO
            }, LinearLayout.LayoutParams(activity.dp(42),activity.dp(42)))
            addView(text(title, 17f, bold=true), LinearLayout.LayoutParams(0, -2, 1f).apply {
                marginStart = activity.dp(14)
            })
            addView(text("›", 26f, Palette.muted).apply {
                importantForAccessibility = View.IMPORTANT_FOR_ACCESSIBILITY_NO
            })
        }
    }

    fun expand(parent: LinearLayout, view: View) {
        if (ValueAnimator.areAnimatorsEnabled()) {
            TransitionManager.beginDelayedTransition(parent, AutoTransition().apply {
                duration = 145L
                interpolator = PathInterpolator(.2f, .8f, .25f, 1f)
            })
        }
        view.visibility = if (view.visibility == View.VISIBLE) View.GONE else View.VISIBLE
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
