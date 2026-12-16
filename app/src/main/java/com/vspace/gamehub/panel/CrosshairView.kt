package com.vspace.gamehub.panel

import android.content.Context
import android.graphics.Canvas
import android.graphics.Color
import android.graphics.Paint
import android.view.View

/**
 * Виджет прицела: точка / крест / круг.
 * Рисуется поверх игры — честная «помощь в стрельбе» (эквивалент наклейки на экран).
 */
class CrosshairView(context: Context) : View(context) {

    var color: Int = Color.WHITE
        set(value) {
            field = value
            invalidate()
        }

    /** 0 — точка, 1 — крест, 2 — круг. */
    var style: Int = 1
        set(value) {
            field = value
            invalidate()
        }

    /** Размер в пикселях (вычисляется из dp). */
    var sizePx: Float = 0f
        set(value) {
            field = value
            invalidate()
        }

    private val fill = Paint(Paint.ANTI_ALIAS_FLAG).apply {
        style = Paint.Style.FILL
        color = this@CrosshairView.color
    }

    private val stroke = Paint(Paint.ANTI_ALIAS_FLAG).apply {
        style = Paint.Style.STROKE
        strokeWidth = 3f
        color = this@CrosshairView.color
    }

    override fun onDraw(canvas: Canvas) {
        super.onDraw(canvas)
        fill.color = color
        stroke.color = color
        val s = if (sizePx > 0f) sizePx else 24f * resources.displayMetrics.density
        val cx = width / 2f
        val cy = height / 2f
        when (style) {
            0 -> { // точка
                stroke.strokeWidth = 0f
                canvas.drawCircle(cx, cy, (s / 5f).coerceAtLeast(3f), fill)
            }
            2 -> { // круг
                stroke.strokeWidth = (s / 10f).coerceAtLeast(2f)
                canvas.drawCircle(cx, cy, s / 2f, stroke)
            }
            else -> { // крест с вырезом в центре
                stroke.strokeWidth = (s / 9f).coerceAtLeast(2f)
                val half = s / 2f
                val gap = s / 5f
                canvas.drawLine(cx - half, cy, cx - gap, cy, stroke)
                canvas.drawLine(cx + gap, cy, cx + half, cy, stroke)
                canvas.drawLine(cx, cy - half, cx, cy - gap, stroke)
                canvas.drawLine(cx, cy + gap, cx, cy + half, stroke)
            }
        }
    }
}
