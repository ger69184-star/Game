package com.vspace.gamehub.panel

import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.app.Service
import android.content.Context
import android.content.Intent
import android.content.IntentFilter
import android.content.pm.ServiceInfo
import android.graphics.PixelFormat
import android.hardware.Sensor
import android.hardware.SensorEvent
import android.hardware.SensorEventListener
import android.hardware.SensorManager
import android.os.BatteryManager
import android.os.Build
import android.os.Handler
import android.os.IBinder
import android.os.Looper
import android.os.SystemClock
import android.os.VibrationEffect
import android.os.Vibrator
import android.provider.Settings
import android.util.TypedValue
import android.view.Gravity
import android.view.LayoutInflater
import android.view.MotionEvent
import android.view.View
import android.view.ViewGroup
import android.view.WindowManager
import android.widget.Button
import android.widget.LinearLayout
import android.widget.SeekBar
import android.widget.TextView
import android.widget.Toast
import androidx.appcompat.view.ContextThemeWrapper
import androidx.appcompat.widget.SwitchCompat
import androidx.core.app.NotificationCompat
import com.vspace.gamehub.R
import com.vspace.gamehub.util.DndHelper
import kotlin.math.abs
import kotlin.math.roundToInt

/**
 * Игровая панель поверх запущенной игры:
 * пузырёк с курсом компаса, меню (прицел, метки-миникарта, счётчики добычи,
 * таймеры, диммер, DND, быстрый переход к настройкам «картошки»).
 */
class PanelService : Service() {

    companion object {
        const val ACTION_STOP = "com.vspace.gamehub.panel.STOP"
        @Volatile
        var isRunning: Boolean = false
        private val CARDINALS = arrayOf("С", "СВ", "В", "ЮВ", "Ю", "ЮЗ", "З", "СЗ")
    }

    private lateinit var wm: WindowManager
    private lateinit var themed: Context

    private var bubbleView: View? = null
    private var panelView: View? = null
    private var crossView: CrosshairView? = null
    private var dimView: View? = null

    private lateinit var bubbleLp: WindowManager.LayoutParams
    private lateinit var panelLp: WindowManager.LayoutParams
    private lateinit var crossLp: WindowManager.LayoutParams
    private lateinit var dimLp: WindowManager.LayoutParams

    private var crossAdded = false
    private var dimAdded = false
    private var panelAdded = false
    private var created = false

    private val handler = Handler(Looper.getMainLooper())
    private var sensorManager: SensorManager? = null

    @Volatile
    private var headingDeg: Float = 0f
    private var lastHeadingUiAt = 0L

    // строки активных таймеров в панели
    private val activeTimerViews = mutableListOf<TextView>()

    // пары «метка → стрелка» в панели
    private val markerArrowViews = mutableListOf<Pair<Marker, TextView>>()

    // ---------- жизненный цикл ----------

    override fun onCreate() {
        super.onCreate()
        isRunning = true

        wm = getSystemService(WINDOW_SERVICE) as WindowManager
        themed = ContextThemeWrapper(applicationContext, R.style.Theme_VirtualSpace)

        startPanelForeground()

        if (!Settings.canDrawOverlays(this)) {
            // разрешения нет — панель показать нельзя
            stopSelf()
            return
        }

        addBubble()
        addCrosshair()
        addDimmer()
        registerSensors()
        handler.post(tick)
        created = true
    }

    override fun onStartCommand(intent: Intent?, flags: Int, startId: Int): Int {
        if (intent?.action == ACTION_STOP) {
            stopSelf()
            return START_NOT_STICKY
        }
        return START_STICKY
    }

    override fun onDestroy() {
        isRunning = false
        handler.removeCallbacksAndMessages(null)
        sensorManager?.unregisterListener(rotListener)
        if (created) {
            removeWindow(panelView)
            removeWindow(crossView)
            removeWindow(dimView)
            removeWindow(bubbleView)
            if (this::bubbleLp.isInitialized) {
                PanelPrefs.saveBubblePos(this, bubbleLp.x, bubbleLp.y)
            }
        }
        super.onDestroy()
    }

    override fun onBind(intent: Intent?): IBinder? = null

    // ---------- уведомление службы ----------

    private fun startPanelForeground() {
        val channelId = "game_panel"
        if (Build.VERSION.SDK_INT >= 26) {
            val nm = getSystemService(NOTIFICATION_SERVICE) as NotificationManager
            if (nm.getNotificationChannel(channelId) == null) {
                nm.createNotificationChannel(
                    NotificationChannel(
                        channelId,
                        getString(R.string.panel_settings_title),
                        NotificationManager.IMPORTANCE_LOW
                    )
                )
            }
        }
        val stopIntent = PendingIntent.getService(
            this, 42,
            Intent(this, PanelService::class.java).setAction(ACTION_STOP),
            PendingIntent.FLAG_IMMUTABLE
        )
        val openIntent = PendingIntent.getActivity(
            this, 43,
            Intent(this, PanelSettingsActivity::class.java)
                .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK),
            PendingIntent.FLAG_IMMUTABLE
        )
        val notification: Notification = NotificationCompat.Builder(this, channelId)
            .setSmallIcon(R.drawable.ic_boost)
            .setContentTitle(getString(R.string.panel_notif_title))
            .setContentText(getString(R.string.panel_notif_text))
            .setPriority(NotificationCompat.PRIORITY_LOW)
            .setOngoing(true)
            .setContentIntent(openIntent)
            .addAction(0, getString(R.string.panel_notif_stop), stopIntent)
            .build()

        if (Build.VERSION.SDK_INT >= 34) {
            @Suppress("DEPRECATION")
            startForeground(1, notification, ServiceInfo.FOREGROUND_SERVICE_TYPE_SPECIAL_USE)
        } else {
            startForeground(1, notification)
        }
    }

    // ---------- окна оверлея ----------

    private fun overlayType(): Int =
        if (Build.VERSION.SDK_INT >= 26) {
            WindowManager.LayoutParams.TYPE_APPLICATION_OVERLAY
        } else {
            @Suppress("DEPRECATION")
            WindowManager.LayoutParams.TYPE_SYSTEM_ALERT
        }

    private fun dp(v: Int): Int = (v * resources.displayMetrics.density).toInt()

    private fun addWindow(view: View?, lp: WindowManager.LayoutParams): Boolean = try {
        wm.addView(view, lp)
        true
    } catch (e: Exception) {
        false
    }

    private fun removeWindow(view: View?) {
        try {
            if (view != null && view.isAttachedToWindow) wm.removeView(view)
        } catch (e: Exception) {
            // уже снято
        }
    }

    private fun addBubble() {
        val view = LayoutInflater.from(themed).inflate(R.layout.view_bubble, null)
        val dm = resources.displayMetrics
        val (sx, sy) = PanelPrefs.bubblePos(this)
        bubbleLp = WindowManager.LayoutParams(
            WindowManager.LayoutParams.WRAP_CONTENT,
            WindowManager.LayoutParams.WRAP_CONTENT,
            overlayType(),
            WindowManager.LayoutParams.FLAG_NOT_FOCUSABLE or
                WindowManager.LayoutParams.FLAG_NOT_TOUCH_MODAL,
            PixelFormat.TRANSLUCENT
        ).apply {
            gravity = Gravity.TOP or Gravity.START
            x = if (sx >= 0) sx else dm.widthPixels - dp(190)
            y = if (sy >= 0) sy else dm.heightPixels / 3
        }

        var downRawX = 0f
        var downRawY = 0f
        var startX = 0
        var startY = 0
        var dragging = false

        view.setOnTouchListener { v, event ->
            when (event.actionMasked) {
                MotionEvent.ACTION_DOWN -> {
                    downRawX = event.rawX
                    downRawY = event.rawY
                    startX = bubbleLp.x
                    startY = bubbleLp.y
                    dragging = false
                    true
                }
                MotionEvent.ACTION_MOVE -> {
                    val dx = (event.rawX - downRawX).toInt()
                    val dy = (event.rawY - downRawY).toInt()
                    if (!dragging && (abs(dx) > dp(6) || abs(dy) > dp(6))) dragging = true
                    if (dragging) {
                        bubbleLp.x = (startX + dx).coerceIn(0, dm.widthPixels - dp(90))
                        bubbleLp.y = (startY + dy).coerceIn(0, dm.heightPixels - dp(90))
                        try {
                            wm.updateViewLayout(view, bubbleLp)
                        } catch (e: Exception) {
                        }
                    }
                    true
                }
                MotionEvent.ACTION_UP -> {
                    if (dragging) {
                        PanelPrefs.saveBubblePos(this, bubbleLp.x, bubbleLp.y)
                    } else {
                        togglePanel()
                    }
                    v.performClick()
                    true
                }
                else -> false
            }
        }

        if (addWindow(view, bubbleLp)) bubbleView = view
    }

    private fun togglePanel() {
        if (panelAdded) closePanel() else openPanel()
    }

    private fun openPanel() {
        val view = LayoutInflater.from(themed).inflate(R.layout.view_panel, null)
        panelLp = WindowManager.LayoutParams(
            WindowManager.LayoutParams.WRAP_CONTENT,
            WindowManager.LayoutParams.WRAP_CONTENT,
            overlayType(),
            WindowManager.LayoutParams.FLAG_NOT_FOCUSABLE or
                WindowManager.LayoutParams.FLAG_NOT_TOUCH_MODAL,
            PixelFormat.TRANSLUCENT
        ).apply {
            gravity = Gravity.TOP or Gravity.START
            val dm = resources.displayMetrics
            x = bubbleLp.x.coerceIn(0, (dm.widthPixels - dp(330)).coerceAtLeast(0))
            y = bubbleLp.y.coerceIn(0, (dm.heightPixels - dp(400)).coerceAtLeast(0))
        }
        panelView = view
        buildSections(view)
        if (addWindow(view, panelLp)) {
            panelAdded = true
            applyCrosshairState()
            applyDimmerState()
        }
    }

    private fun closePanel() {
        removeWindow(panelView)
        panelPanelAddedReset()
    }

    private fun panelPanelAddedReset() {
        panelAdded = false
        activeTimerViews.clear()
        markerArrowViews.clear()
    }

    private fun stopPanel() = stopSelf()

    // ---------- сборка секций меню ----------

    private fun buildSections(root: View) {
        // прицел
        val swCross = root.findViewById<SwitchCompat>(R.id.swCross)
        val skSize = root.findViewById<SeekBar>(R.id.skCrossSize)
        swCross.isChecked = PanelPrefs.crossOn(this)
        swCross.setOnCheckedChangeListener { _, checked ->
            PanelPrefs.setCrossOn(this, checked)
            applyCrosshairState()
        }
        skSize.progress = PanelPrefs.crossSize(this) - 8
        skSize.setOnSeekBarChangeListener(object : SeekBar.OnSeekBarChangeListener {
            override fun onProgressChanged(sb: SeekBar?, progress: Int, fromUser: Boolean) {
                PanelPrefs.setCrossSize(this@PanelService, progress + 8)
                applyCrosshairState()
            }

            override fun onStartTrackingTouch(sb: SeekBar?) {}
            override fun onStopTrackingTouch(sb: SeekBar?) {}
        })
        root.findViewById<Button>(R.id.btnCDot).setOnClickListener {
            PanelPrefs.setCrossStyle(this, 0); applyCrosshairState()
        }
        root.findViewById<Button>(R.id.btnCCross).setOnClickListener {
            PanelPrefs.setCrossStyle(this, 1); applyCrosshairState()
        }
        root.findViewById<Button>(R.id.btnCCircle).setOnClickListener {
            PanelPrefs.setCrossStyle(this, 2); applyCrosshairState()
        }

        // метки
        buildMarkerRows(root.findViewById(R.id.llMarkers))

        // добыча
        buildCheckRows(root.findViewById(R.id.llChecks))

        // таймеры
        buildTimerRows(root.findViewById(R.id.llTimers))

        // диммер
        val skDim = root.findViewById<SeekBar>(R.id.skDimmer)
        skDim.progress = PanelPrefs.dimmer(this)
        skDim.setOnSeekBarChangeListener(object : SeekBar.OnSeekBarChangeListener {
            override fun onProgressChanged(sb: SeekBar?, progress: Int, fromUser: Boolean) {
                PanelPrefs.setDimmer(this@PanelService, progress)
                applyDimmerState()
            }

            override fun onStartTrackingTouch(sb: SeekBar?) {}
            override fun onStopTrackingTouch(sb: SeekBar?) {}
        })

        // DND
        val swDnd = root.findViewById<SwitchCompat>(R.id.swDnd)
        swDnd.isChecked = DndHelper.isActive(this)
        swDnd.setOnCheckedChangeListener { _, checked ->
            if (checked) {
                if (!DndHelper.enable(this)) {
                    swDnd.isChecked = false
                    DndHelper.openAccessSettings(this)
                }
            } else {
                DndHelper.restoreIfNeeded(this)
            }
        }

        // картошка
        root.findViewById<Button>(R.id.btnDisplay).setOnClickListener {
            openSettings(Intent(Settings.ACTION_DISPLAY_SETTINGS))
        }
        root.findViewById<Button>(R.id.btnDev).setOnClickListener {
            openSettings(Intent(Settings.ACTION_APPLICATION_DEVELOPMENT_SETTINGS))
        }

        // управление
        root.findViewById<Button>(R.id.btnClosePanel).setOnClickListener { closePanel() }
        root.findViewById<Button>(R.id.btnPanelOff).setOnClickListener { stopPanel() }
        root.findViewById<Button>(R.id.btnPanelSettings).setOnClickListener {
            try {
                startActivity(
                    Intent(this, PanelSettingsActivity::class.java)
                        .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
                )
            } catch (e: Exception) {
                Toast.makeText(this, R.string.need_overlay, Toast.LENGTH_SHORT).show()
            }
        }

        updateStatus()
        updateHeadingUi()
        updateMarkerArrows()
        updateTimersText()
    }

    private fun openSettings(intent: Intent) {
        try {
            startActivity(intent.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK))
        } catch (e: Exception) {
            try {
                startActivity(Intent(Settings.ACTION_SETTINGS).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK))
            } catch (e2: Exception) {
            }
        }
    }

    // ---------- строки: метки ----------

    private fun buildMarkerRows(container: LinearLayout) {
        container.removeAllViews()
        markerArrowViews.clear()
        val markers = PanelPrefs.markers(this)
        markers.forEachIndexed { index, marker ->
            val row = horizontalRow()
            val arrow = TextView(themed).apply {
                text = "•"
                textSize = 16f
                setPadding(0, 0, dp(8), 0)
                setTextColor(0xFF4ADE80.toInt())
            }
            val name = TextView(themed).apply {
                text = marker.name
                textSize = 14f
                setTextColor(0xFFE9EDF2.toInt())
                layoutParams = LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f)
            }
            val bearing = TextView(themed).apply {
                text = "${marker.bearing}°"
                textSize = 13f
                setTextColor(0xFF8A94A6.toInt())
                setPadding(dp(6), 0, dp(8), 0)
            }
            val del = smallButton("✕") { removeMarker(index, container) }
            row.addView(arrow)
            row.addView(name)
            row.addView(bearing)
            row.addView(del)
            container.addView(row)
            markerArrowViews.add(marker to arrow)
        }
        if (markers.isEmpty()) {
            container.addView(hintText(getString(R.string.panel_hint)))
        }
    }

    private fun removeMarker(index: Int, container: LinearLayout) {
        PanelPrefs.removeMarker(this, index)
        buildMarkerRows(container)
        updateMarkerArrows()
    }

    // ---------- строки: добыча ----------

    private fun buildCheckRows(container: LinearLayout) {
        container.removeAllViews()
        val items = PanelPrefs.checks(this)
        items.forEachIndexed { index, item ->
            val row = horizontalRow()
            val name = TextView(themed).apply {
                text = item.name
                textSize = 14f
                setTextColor(0xFFE9EDF2.toInt())
                layoutParams = LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f)
                maxLines = 1
            }
            val count = TextView(themed).apply {
                text = "${item.count}/${item.target}"
                textSize = 14f
                setTextColor(0xFFFF6D3B.toInt())
                tag = index
                setPadding(dp(4), 0, dp(4), 0)
            }
            val minus = smallButton("−10") {
                PanelPrefs.bumpCheck(this, index, -10)
                rebuildChecks(container)
            }
            val plus = smallButton("+10") {
                PanelPrefs.bumpCheck(this, index, 10)
                rebuildChecks(container)
            }
            val del = smallButton("✕") {
                PanelPrefs.removeCheck(this, index)
                rebuildChecks(container)
            }
            row.addView(name)
            row.addView(minus)
            row.addView(count)
            row.addView(plus)
            row.addView(del)
            container.addView(row)
        }
        if (items.isEmpty()) {
            container.addView(hintText(getString(R.string.et_check_name) + " — в настройках панели"))
        }
    }

    private fun rebuildChecks(container: LinearLayout) = buildCheckRows(container)

    // ---------- строки: таймеры ----------

    private fun buildTimerRows(container: LinearLayout) {
        container.removeAllViews()
        activeTimerViews.clear()

        val presets = PanelPrefs.presets(this)
        presets.forEachIndexed { index, preset ->
            val row = horizontalRow()
            val label = TextView(themed).apply {
                text = "${preset.minutes} мин"
                textSize = 14f
                setTextColor(0xFFE9EDF2.toInt())
                layoutParams = LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f)
            }
            val start = smallButton("▶") {
                PanelPrefs.startTimer(this, preset.minutes)
                buildTimerRows(container)
                updateTimersText()
            }
            val del = smallButton("✕") {
                PanelPrefs.removePreset(this, index)
                buildTimerRows(container)
            }
            row.addView(label)
            row.addView(start)
            row.addView(del)
            container.addView(row)
        }

        val actives = PanelPrefs.actives(this)
        actives.forEach { active ->
            val row = horizontalRow()
            val tv = TextView(themed).apply {
                textSize = 14f
                setTextColor(0xFF4ADE80.toInt())
                layoutParams = LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f)
                maxLines = 1
            }
            val del = smallButton("✕") {
                PanelPrefs.removeActive(this, actives.indexOf(active))
                buildTimerRows(container)
                updateTimersText()
            }
            row.addView(tv)
            row.addView(del)
            container.addView(row)
            activeTimerViews.add(tv)
        }

        if (presets.isEmpty() && actives.isEmpty()) {
            container.addView(hintText(getString(R.string.et_minutes) + " — в настройках панели"))
        }
    }

    // ---------- окна: прицел и диммер ----------

    private fun addCrosshair() {
        val view = CrosshairView(themed)
        crossLp = WindowManager.LayoutParams(
            dp(140), dp(140),
            overlayType(),
            WindowManager.LayoutParams.FLAG_NOT_FOCUSABLE or
                WindowManager.LayoutParams.FLAG_NOT_TOUCHABLE,
            PixelFormat.TRANSLUCENT
        ).apply {
            gravity = Gravity.CENTER
        }
        if (addWindow(view, crossLp)) {
            crossView = view
            crossAdded = true
            applyCrosshairState()
        }
    }

    private fun addDimmer() {
        val view = View(themed).apply { setBackgroundColor(0xFF000000.toInt()) }
        dimLp = WindowManager.LayoutParams(
            WindowManager.LayoutParams.MATCH_PARENT,
            WindowManager.LayoutParams.MATCH_PARENT,
            overlayType(),
            WindowManager.LayoutParams.FLAG_NOT_FOCUSABLE or
                WindowManager.LayoutParams.FLAG_NOT_TOUCHABLE,
            PixelFormat.TRANSLUCENT
        ).apply {
            gravity = Gravity.CENTER
        }
        if (addWindow(view, dimLp)) {
            dimView = view
            dimAdded = true
            applyDimmerState()
        }
    }

    private fun applyCrosshairState() {
        val view = crossView ?: return
        val on = PanelPrefs.crossOn(this)
        view.style = PanelPrefs.crossStyle(this)
        view.sizePx = PanelPrefs.crossSize(this) * resources.displayMetrics.density
        view.color = PanelPrefs.crossColor(this)
        if (on && !crossAdded) {
            crossAdded = addWindow(view, crossLp)
        } else if (!on && crossAdded) {
            removeWindow(view)
            crossAdded = false
        } else if (on) {
            view.invalidate()
        }
    }

    private fun applyDimmerState() {
        val view = dimView ?: return
        val pct = PanelPrefs.dimmer(this)
        if (pct > 0 && !dimAdded) {
            view.alpha = pct / 100f
            dimAdded = addWindow(view, dimLp)
        } else if (pct <= 0 && dimAdded) {
            removeWindow(view)
            dimAdded = false
        } else if (dimAdded) {
            view.alpha = pct / 100f
        }
    }

    // ---------- компас ----------

    private val rotListener = object : SensorEventListener {
        private val rotation = FloatArray(9)
        private val remapped = FloatArray(9)

        override fun onSensorChanged(event: SensorEvent) {
            SensorManager.getRotationMatrixFromVector(rotation, event.values)
            val display = (getSystemService(WINDOW_SERVICE) as WindowManager).defaultDisplay
            val (axisX, axisY) = when (display.rotation) {
                android.view.Surface.ROTATION_0 ->
                    SensorManager.AXIS_X to SensorManager.AXIS_Y
                android.view.Surface.ROTATION_90 ->
                    SensorManager.AXIS_Y to SensorManager.AXIS_MINUS_X
                android.view.Surface.ROTATION_180 ->
                    SensorManager.AXIS_MINUS_X to SensorManager.AXIS_MINUS_Y
                else ->
                    SensorManager.AXIS_MINUS_Y to SensorManager.AXIS_X
            }
            SensorManager.remapCoordinateSystem(rotation, axisX, axisY, remapped)
            val az = Math.toDegrees(
                Math.atan2(remapped[1].toDouble(), remapped[4].toDouble())
            ).let { ((it % 360.0) + 360.0) % 360.0 }.toFloat()

            // сглаживание по кратчайшей дуге
            val delta = ((az - headingDeg + 540f) % 360f) - 180f
            headingDeg = (headingDeg + delta * 0.18f + 360f) % 360f

            val now = SystemClock.elapsedRealtime()
            if (now - lastHeadingUiAt > 150) {
                lastHeadingUiAt = now
                handler.post { updateHeadingUi() }
            }
        }

        override fun onAccuracyChanged(sensor: Sensor?, accuracy: Int) {}
    }

    private fun registerSensors() {
        sensorManager = getSystemService(SENSOR_SERVICE) as SensorManager
        sensorManager?.getDefaultSensor(Sensor.TYPE_ROTATION_VECTOR)?.let { sensor ->
            sensorManager?.registerListener(rotListener, sensor, SensorManager.SENSOR_DELAY_UI)
        }
    }

    private fun updateHeadingUi() {
        val h = headingDeg.roundToInt() % 360
        val card = CARDINALS[((h + 22.5f) / 45f).toInt() % 8]
        val text = "$h° $card"
        bubbleView?.findViewById<TextView>(R.id.txtHeadingS)?.text = text
        panelView?.findViewById<TextView>(R.id.txtHeading)?.text = text
        updateMarkerArrows()
    }

    private fun updateMarkerArrows() {
        if (markerArrowViews.isEmpty()) return
        val heading = headingDeg
        markerArrowViews.forEach { (marker, arrow) ->
            val delta = ((marker.bearing - heading + 360f) % 360f)
            arrow.text = when {
                delta < 22.5f || delta >= 337.5f -> "↑"
                delta < 67.5f -> "↗"
                delta < 112.5f -> "→"
                delta < 157.5f -> "↘"
                delta < 202.5f -> "↓"
                delta < 247.5f -> "↙"
                delta < 292.5f -> "←"
                else -> "↖"
            }
        }
    }

    // ---------- статус и таймеры ----------

    private fun updateStatus() {
        val status = panelView?.findViewById<TextView>(R.id.txtStatus) ?: return
        var temp = -1
        var level = -1
        try {
            val bi = registerReceiver(null, IntentFilter(Intent.ACTION_BATTERY_CHANGED))
            if (bi != null) {
                val t = bi.getIntExtra(BatteryManager.EXTRA_TEMPERATURE, -999)
                if (t != -999) temp = t / 10
                val raw = bi.getIntExtra(BatteryManager.EXTRA_LEVEL, -1)
                val scale = bi.getIntExtra(BatteryManager.EXTRA_SCALE, 100)
                if (raw >= 0 && scale > 0) level = raw * 100 / scale
            }
        } catch (e: Exception) {
            // нет данных
        }
        status.text = if (temp >= 0 && level >= 0) {
            getString(R.string.temp_batt, temp, level)
        } else {
            getString(R.string.temp_unknown)
        }
    }

    private fun updateTimersText() {
        if (activeTimerViews.isEmpty()) return
        val actives = PanelPrefs.actives(this)
        var changed = false
        val now = System.currentTimeMillis()
        activeTimerViews.forEachIndexed { i, tv ->
            val timer = actives.getOrNull(i) ?: return@forEachIndexed
            val remaining = timer.endAt - now
            if (remaining <= 0) {
                if (!timer.notified) {
                    timer.notified = true
                    changed = true
                    vibrate()
                }
                tv.text = "⏱ ${timer.minutes} мин — ${getString(R.string.timer_ready)}"
                tv.setTextColor(0xFF4ADE80.toInt())
            } else {
                val totalSec = (remaining / 1000).toInt()
                val mm = totalSec / 60
                val ss = totalSec % 60
                tv.text = String.format("⏱ %d:%02d / %d мин", mm, ss, timer.minutes)
                tv.setTextColor(0xFFFFB59B.toInt())
            }
        }
        if (changed) PanelPrefs.writeActives(this, actives)
    }

    private fun vibrate() {
        try {
            val v = getSystemService(VIBRATOR_SERVICE) as Vibrator
            if (Build.VERSION.SDK_INT >= 26) {
                v.vibrate(VibrationEffect.createOneShot(350, VibrationEffect.DEFAULT_AMPLITUDE))
            } else {
                @Suppress("DEPRECATION")
                v.vibrate(350)
            }
        } catch (e: Exception) {
            // вибрация недоступна
        }
    }

    private val tick = object : Runnable {
        override fun run() {
            if (!created) return
            updateStatus()
            updateTimersText()
            updateHeadingUi()
            handler.postDelayed(this, 1000)
        }
    }

    // ---------- вспомогательные виды ----------

    private fun horizontalRow(): LinearLayout =
        LinearLayout(themed).apply {
            orientation = LinearLayout.HORIZONTAL
            gravity = Gravity.CENTER_VERTICAL
            layoutParams = LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.MATCH_PARENT,
                LinearLayout.LayoutParams.WRAP_CONTENT
            ).apply { topMargin = dp(3) }
        }

    private fun smallButton(label: String, onClick: () -> Unit): Button =
        Button(themed).apply {
            text = label
            minWidth = 0f
            minHeight = 0f
            setPadding(dp(10), dp(2), dp(10), dp(2))
            setTextSize(TypedValue.COMPLEX_UNIT_SP, 13f)
            layoutParams = LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.WRAP_CONTENT,
                dp(34)
            ).apply { marginStart = dp(4) }
            setOnClickListener { onClick() }
        }

    private fun hintText(text: String): TextView =
        TextView(themed).apply {
            this.text = text
            setTextSize(TypedValue.COMPLEX_UNIT_SP, 12f)
            setTextColor(0xFF8A94A6.toInt())
            setPadding(0, dp(4), 0, dp(4))
        }
}
