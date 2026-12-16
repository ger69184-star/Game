package com.vspace.gamehub.panel

import android.Manifest
import android.content.Intent
import android.content.pm.PackageManager
import android.graphics.Color
import android.net.Uri
import android.os.Build
import android.os.Bundle
import android.provider.Settings
import android.view.Gravity
import android.view.ViewGroup
import android.widget.Button
import android.widget.EditText
import android.widget.LinearLayout
import android.widget.RadioButton
import android.widget.SeekBar
import android.widget.TextView
import android.widget.Toast
import androidx.activity.result.contract.ActivityResultContracts
import androidx.appcompat.app.AppCompatActivity
import androidx.appcompat.widget.SwitchCompat
import androidx.core.content.ContextCompat
import com.vspace.gamehub.R
import com.vspace.gamehub.databinding.ActivityPanelSettingsBinding

/**
 * Настройки игровой панели: разрешения, прицел, метки (мини-карта),
 * цели добычи, таймеры, быстрый доступ к системным настройкам.
 */
class PanelSettingsActivity : AppCompatActivity() {

    private lateinit var binding: ActivityPanelSettingsBinding
    private var syncing = false

    private val colorPalette = intArrayOf(
        Color.WHITE,
        Color.RED,
        0xFF4ADE80.toInt(),
        0xFF38BDF8.toInt(),
        0xFFFF6D3B.toInt(),
        0xFFFACC15.toInt()
    )

    private val notifPermLauncher =
        registerForActivityResult(ActivityResultContracts.RequestPermission()) { }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        binding = ActivityPanelSettingsBinding.inflate(layoutInflater)
        setContentView(binding.root)

        binding.toolbar.setNavigationOnClickListener { finish() }

        // --- разрешения и запуск ---
        binding.swAuto.isChecked = PanelPrefs.autoStart(this)
        binding.swAuto.setOnCheckedChangeListener { _, checked ->
            PanelPrefs.setAutoStart(this, checked)
        }

        binding.swShowNow.setOnCheckedChangeListener { _, checked ->
            if (syncing) return@setOnCheckedChangeListener
            if (checked) {
                if (!Settings.canDrawOverlays(this)) {
                    syncing = true
                    binding.swShowNow.isChecked = false
                    syncing = false
                    Toast.makeText(this, R.string.need_overlay, Toast.LENGTH_SHORT).show()
                    PanelLauncher.requestOverlay(this)
                } else {
                    ContextCompat.startForegroundService(
                        this,
                        Intent(this, PanelService::class.java)
                    )
                }
            } else {
                stopService(Intent(this, PanelService::class.java))
            }
        }

        binding.btnOverlay.setOnClickListener { PanelLauncher.requestOverlay(this) }

        binding.btnNotifPerm.visibility =
            if (Build.VERSION.SDK_INT >= 33) android.view.View.VISIBLE else android.view.View.GONE
        binding.btnNotifPerm.setOnClickListener {
            if (Build.VERSION.SDK_INT >= 33 &&
                ContextCompat.checkSelfPermission(this, Manifest.permission.POST_NOTIFICATIONS)
                != PackageManager.PERMISSION_GRANTED
            ) {
                notifPermLauncher.launch(Manifest.permission.POST_NOTIFICATIONS)
            }
        }

        // --- прицел ---
        binding.swCross.isChecked = PanelPrefs.crossOn(this)
        binding.swCross.setOnCheckedChangeListener { _, checked ->
            PanelPrefs.setCrossOn(this, checked)
        }
        when (PanelPrefs.crossStyle(this)) {
            0 -> binding.rbDot.isChecked = true
            2 -> binding.rbCircle.isChecked = true
            else -> binding.rbCross.isChecked = true
        }
        binding.rgStyle.setOnCheckedChangeListener { _, checkedId ->
            val style = when (checkedId) {
                R.id.rbDot -> 0
                R.id.rbCircle -> 2
                else -> 1
            }
            PanelPrefs.setCrossStyle(this, style)
        }
        binding.skCrossSize.progress = PanelPrefs.crossSize(this) - 8
        binding.skCrossSize.setOnSeekBarChangeListener(object : SeekBar.OnSeekBarChangeListener {
            override fun onProgressChanged(sb: SeekBar?, progress: Int, fromUser: Boolean) {
                if (fromUser) PanelPrefs.setCrossSize(this@PanelSettingsActivity, progress + 8)
            }

            override fun onStartTrackingTouch(sb: SeekBar?) {}
            override fun onStopTrackingTouch(sb: SeekBar?) {}
        })
        buildColorRow()

        // --- добавление ---
        binding.btnAddMark.setOnClickListener { addMarker() }
        binding.btnAddCheck.setOnClickListener { addCheckItem() }
        binding.btnResetCounts.setOnClickListener {
            PanelPrefs.resetChecks(this)
            buildCheckRows()
            Toast.makeText(this, R.string.reset_done, Toast.LENGTH_SHORT).show()
        }
        binding.btnAddTimer.setOnClickListener { addTimerPreset() }

        // --- быстрый доступ ---
        binding.btnDisplay.setOnClickListener { openSafe(Intent(Settings.ACTION_DISPLAY_SETTINGS)) }
        binding.btnDev.setOnClickListener {
            openSafe(Intent(Settings.ACTION_APPLICATION_DEVELOPMENT_SETTINGS))
        }
        binding.btnBattery.setOnClickListener {
            openSafe(Intent(Settings.ACTION_BATTERY_SAVER_SETTINGS))
        }
    }

    override fun onResume() {
        super.onResume()
        syncing = true
        val granted = Settings.canDrawOverlays(this)
        binding.txtOverlayStatus.setText(if (granted) R.string.overlay_ok else R.string.overlay_missing)
        binding.txtOverlayStatus.setTextColor(
            ContextCompat.getColor(this, if (granted) R.color.status_green else R.color.accent_orange)
        )
        binding.swShowNow.isChecked = PanelService.isRunning
        syncing = false

        if (granted && !PanelService.isRunning && binding.swShowNow.isChecked) {
            // разрешение вернулось — если переключатель был включён, сервис поднимем
            ContextCompat.startForegroundService(
                this,
                Intent(this, PanelService::class.java)
            )
        }

        buildMarkerRows()
        buildCheckRows()
        buildTimerRows()
    }

    private fun openSafe(intent: Intent) {
        try {
            startActivity(intent)
        } catch (e: Exception) {
            try {
                startActivity(Intent(Settings.ACTION_SETTINGS))
            } catch (e2: Exception) {
            }
        }
    }

    // ---------- прицел: цвета ----------

    private fun buildColorRow() {
        val container = binding.llColors
        container.removeAllViews()
        val current = PanelPrefs.crossColor(this)
        val density = resources.displayMetrics.density
        val size = (36 * density).toInt()
        colorPalette.forEach { color ->
            val btn = TextView(this).apply {
                text = "⬤"
                textSize = 22f
                setTextColor(color)
                gravity = Gravity.CENTER
                layoutParams = LinearLayout.LayoutParams(size, size).apply {
                    marginEnd = (6 * density).toInt()
                }
                alpha = if (color == current) 1.0f else 0.35f
                isClickable = true
                setOnClickListener {
                    PanelPrefs.setCrossColor(this@PanelSettingsActivity, color)
                    buildColorRow()
                }
            }
            container.addView(btn)
        }
    }

    // ---------- метки ----------

    private fun addMarker() {
        val name = binding.etMarkName.text?.toString()?.trim().orEmpty()
        val bearing = binding.etMarkBearing.text?.toString()?.toIntOrNull()
        if (name.isEmpty() || bearing == null || bearing !in 0..359) {
            Toast.makeText(this, R.string.err_fields, Toast.LENGTH_SHORT).show()
            return
        }
        PanelPrefs.addMarker(this, Marker(name, bearing))
        binding.etMarkName.text?.clear()
        binding.etMarkBearing.text?.clear()
        buildMarkerRows()
    }

    private fun buildMarkerRows() {
        val container = binding.llMarkers
        container.removeAllViews()
        val markers = PanelPrefs.markers(this)
        markers.forEachIndexed { index, marker ->
            container.addView(
                infoRow("${marker.name} — ${marker.bearing}°") {
                    PanelPrefs.removeMarker(this@PanelSettingsActivity, index)
                    buildMarkerRows()
                }
            )
        }
    }

    // ---------- добыча ----------

    private fun addCheckItem() {
        val name = binding.etCheckName.text?.toString()?.trim().orEmpty()
        val target = binding.etCheckTarget.text?.toString()?.toIntOrNull()
        if (name.isEmpty() || target == null || target <= 0) {
            Toast.makeText(this, R.string.err_fields, Toast.LENGTH_SHORT).show()
            return
        }
        PanelPrefs.addCheck(this, CheckItem(name, target, 0))
        binding.etCheckName.text?.clear()
        binding.etCheckTarget.text?.clear()
        buildCheckRows()
    }

    private fun buildCheckRows() {
        val container = binding.llChecks
        container.removeAllViews()
        val items = PanelPrefs.checks(this)
        items.forEachIndexed { index, item ->
            container.addView(
                infoRow("${item.name} — ${item.count}/${item.target}") {
                    PanelPrefs.removeCheck(this@PanelSettingsActivity, index)
                    buildCheckRows()
                }
            )
        }
    }

    // ---------- таймеры ----------

    private fun addTimerPreset() {
        val minutes = binding.etTimerMin.text?.toString()?.toIntOrNull()
        if (minutes == null || minutes !in 1..720) {
            Toast.makeText(this, R.string.err_fields, Toast.LENGTH_SHORT).show()
            return
        }
        PanelPrefs.addPreset(this, minutes)
        binding.etTimerMin.text?.clear()
        buildTimerRows()
    }

    private fun buildTimerRows() {
        val container = binding.llTimers
        container.removeAllViews()
        val presets = PanelPrefs.presets(this)
        presets.forEachIndexed { index, preset ->
            container.addView(
                infoRow("${preset.minutes} мин") {
                    PanelPrefs.removePreset(this@PanelSettingsActivity, index)
                    buildTimerRows()
                }
            )
        }
    }

    // ---------- общая строка списка с кнопкой удаления ----------

    private fun infoRow(label: String, onDelete: () -> Unit): LinearLayout {
        val density = resources.displayMetrics.density
        val row = LinearLayout(this).apply {
            orientation = LinearLayout.HORIZONTAL
            gravity = Gravity.CENTER_VERTICAL
            layoutParams = LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT,
                ViewGroup.LayoutParams.WRAP_CONTENT
            ).apply { topMargin = (4 * density).toInt() }
        }
        val textTv = TextView(this).apply {
            text = label
            textSize = 14f
            setTextColor(ContextCompat.getColor(this@PanelSettingsActivity, R.color.white))
            layoutParams = LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f)
        }
        val del = Button(this).apply {
            text = "✕"
            minWidth = 0
            minHeight = 0
            setPadding((12 * density).toInt(), 0, (12 * density).toInt(), 0)
            setOnClickListener { onDelete() }
        }
        row.addView(textTv)
        row.addView(del)
        return row
    }
}
