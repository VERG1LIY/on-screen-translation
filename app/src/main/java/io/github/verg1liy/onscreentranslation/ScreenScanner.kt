package io.github.verg1liy.onscreentranslation

import android.annotation.SuppressLint
import android.content.Context
import android.graphics.*
import android.graphics.drawable.GradientDrawable
import android.hardware.display.DisplayManager
import android.hardware.display.VirtualDisplay
import android.media.Image
import android.media.ImageReader
import android.media.projection.MediaProjection
import android.os.*
import android.text.Layout
import android.text.StaticLayout
import android.text.TextPaint
import android.view.*
import android.widget.TextView
import android.widget.Toast
import com.google.mlkit.vision.common.InputImage
import com.google.mlkit.vision.text.TextRecognition
import com.google.mlkit.vision.text.latin.TextRecognizerOptions
import java.util.concurrent.Executors
import kotlin.math.*

/** A single projection token per foreground session. No image surface between taps. */
internal class ScreenScanner(private val ctx: Context, private val projection: MediaProjection,
                             private val stop: () -> Unit) {
    private val main = Handler(Looper.getMainLooper())
    private val wm = ctx.getSystemService(WindowManager::class.java)
    private val recognizer = TextRecognition.getClient(TextRecognizerOptions.DEFAULT_OPTIONS)
    private val pool = Executors.newSingleThreadExecutor()
    private val settings = TranslationSettings.read(ctx)
    private var display: VirtualDisplay? = null
    private var reader: ImageReader? = null
    private var result: Reading? = null
    private var client: ModelClient? = null
    @Volatile private var generation = 0
    private var closed = false
    private val size = ctx.dp(54)
    private val bubble = TextView(ctx).apply {
        text = "Ая"
        textSize = 19f
        gravity = Gravity.CENTER
        setTypeface(Typeface.DEFAULT, Typeface.BOLD)
        setTextColor(Palette.onAccent)
        background = GradientDrawable().apply {
            shape = GradientDrawable.OVAL
            setColor(Palette.accent)
            setStroke(ctx.dp(2), Palette.highlight)
        }
        elevation = ctx.dp(6).toFloat()
        contentDescription = "Сканировать экран"
        setOnClickListener { scan() }
        setOnLongClickListener { stop(); true }
    }
    private fun params(w: Int, h: Int) = WindowManager.LayoutParams(w, h,
        WindowManager.LayoutParams.TYPE_APPLICATION_OVERLAY,
        WindowManager.LayoutParams.FLAG_NOT_FOCUSABLE,
        PixelFormat.TRANSLUCENT).apply { gravity = Gravity.TOP or Gravity.START }
    private val pos = params(size, size)

    @Suppress("DEPRECATION")
    private fun bounds(): Rect {
        if (Build.VERSION.SDK_INT >= 30) return wm.maximumWindowMetrics.bounds
        val point = Point()
        wm.defaultDisplay.getRealSize(point)
        return Rect(0, 0, point.x, point.y)
    }

    @SuppressLint("ClickableViewAccessibility")
    fun show() {
        val slop = ViewConfiguration.get(ctx).scaledTouchSlop
        var sx = 0f
        var sy = 0f
        var x = 0
        var y = 0
        var drag = false
        var held = false
        val hold = Runnable { held = true; bubble.performLongClick() }
        bubble.setOnTouchListener { _, e ->
            when (e.actionMasked) {
                MotionEvent.ACTION_DOWN -> {
                    sx = e.rawX; sy = e.rawY; x = pos.x; y = pos.y
                    drag = false; held = false
                    main.postDelayed(hold, 800)
                }
                MotionEvent.ACTION_MOVE -> {
                    val dx = e.rawX - sx
                    val dy = e.rawY - sy
                    if (!held && (drag || abs(dx) + abs(dy) > slop)) {
                        drag = true
                        main.removeCallbacks(hold)
                        val area = bounds()
                        pos.x = (x + dx).roundToInt().coerceIn(0, max(0, area.width()-size))
                        pos.y = (y + dy).roundToInt().coerceIn(0, max(0, area.height()-size))
                        wm.updateViewLayout(bubble, pos)
                    }
                }
                MotionEvent.ACTION_UP, MotionEvent.ACTION_CANCEL -> {
                    main.removeCallbacks(hold)
                    if (!drag && !held && e.actionMasked == MotionEvent.ACTION_UP) bubble.performClick()
                }
            }
            true
        }
        pos.x = bounds().width() - size - ctx.dp(14)
        pos.y = bounds().height() / 3
        wm.addView(bubble, pos)
    }

    private fun scan() {
        if (closed || result != null || bubble.visibility != View.VISIBLE) return
        val id = ++generation
        bubble.visibility = View.INVISIBLE
        main.postDelayed({
            if (id != generation) return@postDelayed
            try {
                val area = bounds()
                val w = area.width()
                val h = area.height()
                val dpi = ctx.resources.displayMetrics.densityDpi
                val source = ImageReader.newInstance(w, h, PixelFormat.RGBA_8888, 2)
                reader = source
                source.setOnImageAvailableListener({ stream ->
                    if (id == generation && reader === stream) {
                        try {
                            val frame = stream.acquireLatestImage()?.use { copy(it) }
                            if (frame != null) {
                                detach()
                                read(id, frame)
                            }
                        } catch (_: RuntimeException) { failed(id, "Не удалось прочитать экран") }
                    }
                }, main)
                val existing = display
                if (existing == null) {
                    display = requireNotNull(projection.createVirtualDisplay("OST", w, h, dpi,
                        DisplayManager.VIRTUAL_DISPLAY_FLAG_AUTO_MIRROR, source.surface, null, main))
                } else {
                    existing.resize(w, h, dpi)
                    existing.surface = source.surface
                }
                main.postDelayed({
                    if (reader === source) failed(id, "Нет кадра. Проверьте разрешение на захват.")
                }, 4000)
            } catch (_: RuntimeException) { failed(id, "Захват недоступен. Перезапустите перевод экрана.") }
        }, 160)
    }

    private fun copy(image: Image): Bitmap {
        val plane = image.planes.first()
        val stride = plane.rowStride / plane.pixelStride
        val bitmap = Bitmap.createBitmap(stride, image.height, Bitmap.Config.ARGB_8888)
        val buffer = plane.buffer
        // Some devices omit the final scanline's trailing padding.
        if (buffer.remaining() < bitmap.byteCount) {
            val padded = java.nio.ByteBuffer.allocateDirect(bitmap.byteCount)
            padded.put(buffer).rewind()
            bitmap.copyPixelsFromBuffer(padded)
        } else bitmap.copyPixelsFromBuffer(buffer)
        if (stride == image.width) return bitmap
        return Bitmap.createBitmap(bitmap, 0, 0, image.width, image.height).also { bitmap.recycle() }
    }

    private fun read(id: Int, frame: Bitmap) {
        val view = Reading(ctx, frame)
        view.setOnClickListener { reset() }
        val lp = params(-1, -1)
        lp.flags = lp.flags or WindowManager.LayoutParams.FLAG_LAYOUT_IN_SCREEN or WindowManager.LayoutParams.FLAG_SECURE
        wm.addView(view, lp)
        result = view
        recognizer.process(InputImage.fromBitmap(frame, 0)).addOnSuccessListener { data ->
            if (id != generation) return@addOnSuccessListener
            val blocks = data.textBlocks.flatMap { block ->
                // Keep neighbouring labels separate if the detector grouped them into a tall column.
                val pieces = if (block.lines.size > 5 || block.text.length > 300)
                    block.lines.map { it.text to it.boundingBox } else listOf(block.text to block.boundingBox)
                pieces.mapNotNull { (raw, box) ->
                    val text = raw.replace(Regex("\\s+"), " ").trim()
                    if (box == null || box.isEmpty || text.none { it in 'A'..'Z' || it in 'a'..'z' }) null
                    else text to Rect(box)
                }
            }.sortedBy { it.second.top }
            if (blocks.isEmpty()) {
                failed(id, "Нет английского текста или экран защищён")
                return@addOnSuccessListener
            }
            val connection = ModelClient(settings.lan)
            client = connection
            pool.execute {
                val cache = mutableMapOf<String, String>()
                for ((i, block) in blocks.withIndex()) {
                    if (generation != id) break
                    val (source, box) = block
                    try {
                        val translated = cache.getOrPut(source) {
                            val lan = settings.lan
                            val text = if (lan != null) connection.translateOnPc(lan, source) {}
                                       else connection.translate(settings.translation, source)
                            text.trim().also { check(it.isNotBlank()) }
                        }
                        main.post { if (id == generation) view.add(box, translated, i+1, blocks.size) }
                    } catch (_: Exception) {
                        main.post { if (id == generation) view.status("Нет перевода · проверьте сервер") }
                        break
                    }
                }
            }
        }.addOnFailureListener { failed(id, "Не удалось распознать текст") }
    }

    private fun failed(id: Int, message: String) {
        if (generation != id) return
        reset()
        Toast.makeText(ctx, message, Toast.LENGTH_LONG).show()
    }

    private fun detach() {
        runCatching { display?.surface = null }
        reader?.setOnImageAvailableListener(null, null)
        reader?.close()
        reader = null
    }

    private fun reset() {
        generation++
        main.removeCallbacksAndMessages(null)
        detach()
        client?.close()
        client = null
        result?.let { wm.removeViewImmediate(it) }
        result = null
        if (!closed) bubble.visibility = View.VISIBLE
    }

    fun resize() {
        reset()
        val area = bounds()
        pos.x = pos.x.coerceIn(0, max(0, area.width()-size))
        pos.y = pos.y.coerceIn(0, max(0, area.height()-size))
        if (bubble.isAttachedToWindow) wm.updateViewLayout(bubble, pos)
    }

    fun close() {
        closed = true
        reset()
        display?.release()
        recognizer.close()
        pool.shutdownNow()
        if (bubble.isAttachedToWindow) wm.removeViewImmediate(bubble)
    }
}

private class Reading(ctx: Context, private val frame: Bitmap) : View(ctx) {
    private val tiles = mutableListOf<Pair<Rect, StaticLayout>>()
    private val shade = Paint().apply { color = 0x85070a11.toInt() }
    private val base = Paint().apply { color = 0xe1202430.toInt() }
    private val info = Paint(Paint.ANTI_ALIAS_FLAG).apply {
        color = Color.WHITE
        textSize = ctx.dp(13).toFloat()
        textAlign = Paint.Align.CENTER
    }
    private var drawn = false
    private var hint = "Распознавание…"
    init { contentDescription = "Перевод экрана · коснитесь для закрытия" }
    fun status(value: String) {
        hint = value
        contentDescription = "Перевод экрана · $value"
        invalidate()
    }
    fun add(box: Rect, text: String, index: Int, count: Int) {
        val paint = TextPaint(Paint.ANTI_ALIAS_FLAG).apply {
            color = Color.WHITE
            typeface = Typeface.DEFAULT_BOLD
            setShadowLayer(4f, 0f, 2f, Color.BLACK)
        }
        val w = max(1, box.width())
        var size = min(box.height().toFloat(), context.dp(40).toFloat())
        var layout: StaticLayout
        do {
            paint.textSize = size
            layout = StaticLayout.Builder.obtain(text, 0, text.length, paint, w)
                .setAlignment(Layout.Alignment.ALIGN_CENTER).setIncludePad(false).build()
            size *= .93f
        } while (layout.height > box.height() && size > 4)
        tiles.add(box to layout)
        status(if (index == count) "Готово · коснитесь для закрытия" else "Перевод · $index из $count")
    }
    override fun onDraw(canvas: Canvas) {
        val offset = IntArray(2)
        getLocationOnScreen(offset)
        canvas.save()
        canvas.translate(-offset[0].toFloat(), -offset[1].toFloat())
        canvas.drawBitmap(frame, null, Rect(0, 0, frame.width, frame.height), null)
        canvas.drawPaint(shade)
        for ((box, layout) in tiles) {
            val x = box.left.toFloat()
            val y = box.exactCenterY() - layout.height / 2f
            canvas.drawRoundRect(x-4, box.top-3f, box.right+4f, box.bottom+3f, 6f, 6f, base)
            canvas.save()
            canvas.clipRect(box)
            canvas.translate(x, y)
            layout.draw(canvas)
            canvas.restore()
        }
        canvas.restore()
        if (tiles.isEmpty() || !hint.startsWith("Готово")) {
            val x = width / 2f
            val y = height - context.dp(48).toFloat()
            val r = info.measureText(hint) / 2 + context.dp(14)
            val h = context.dp(18).toFloat()
            canvas.drawRoundRect(x-r, y-h, x+r, y+h, h, h, base)
            canvas.drawText(hint, x, y-(info.ascent()+info.descent())/2, info)
        } else if (!drawn) {
            drawn = true
            android.util.Log.i("OST.Screen", "Overlay drawn")
        }
    }
}
