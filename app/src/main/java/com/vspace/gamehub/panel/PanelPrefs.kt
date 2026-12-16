package com.vspace.gamehub.panel

import android.content.Context
import android.graphics.Color
import org.json.JSONArray
import org.json.JSONObject

data class Marker(val name: String, val bearing: Int)

data class CheckItem(val name: String, val target: Int, var count: Int = 0)

data class TimerPreset(val minutes: Int)

data class ActiveTimer(val minutes: Int, val endAt: Long, var notified: Boolean = false)

/** Все настройки игровой панели в одном месте (SharedPreferences + JSON). */
object PanelPrefs {

    private const val PREFS = "panel_prefs"

    private const val K_AUTO_START = "auto_start"
    private const val K_CROSS_ON = "cross_on"
    private const val K_CROSS_STYLE = "cross_style"
    private const val K_CROSS_SIZE = "cross_size"
    private const val K_CROSS_COLOR = "cross_color"
    private const val K_DIMMER = "dimmer"
    private const val K_MARKERS = "markers"
    private const val K_CHECKS = "checks"
    private const val K_PRESETS = "presets"
    private const val K_ACTIVES = "actives"
    private const val K_BX = "bubble_x"
    private const val K_BY = "bubble_y"

    private fun sp(context: Context) =
        context.getSharedPreferences(PREFS, Context.MODE_PRIVATE)

    // --- общее ---

    fun autoStart(context: Context): Boolean = sp(context).getBoolean(K_AUTO_START, true)

    fun setAutoStart(context: Context, v: Boolean) {
        sp(context).edit().putBoolean(K_AUTO_START, v).apply()
    }

    // --- позиция пузырька ---

    fun bubblePos(context: Context): Pair<Int, Int> =
        Pair(sp(context).getInt(K_BX, -1), sp(context).getInt(K_BY, -1))

    fun saveBubblePos(context: Context, x: Int, y: Int) {
        sp(context).edit().putInt(K_BX, x).putInt(K_BY, y).apply()
    }

    // --- прицел ---

    fun crossOn(context: Context): Boolean = sp(context).getBoolean(K_CROSS_ON, false)

    fun setCrossOn(context: Context, v: Boolean) {
        sp(context).edit().putBoolean(K_CROSS_ON, v).apply()
    }

    fun crossStyle(context: Context): Int = sp(context).getInt(K_CROSS_STYLE, 1).coerceIn(0, 2)

    fun setCrossStyle(context: Context, v: Int) {
        sp(context).edit().putInt(K_CROSS_STYLE, v.coerceIn(0, 2)).apply()
    }

    /** Размер в dp (8..60). */
    fun crossSize(context: Context): Int = sp(context).getInt(K_CROSS_SIZE, 24).coerceIn(8, 60)

    fun setCrossSize(context: Context, v: Int) {
        sp(context).edit().putInt(K_CROSS_SIZE, v.coerceIn(8, 60)).apply()
    }

    fun crossColor(context: Context): Int = sp(context).getInt(K_CROSS_COLOR, Color.WHITE)

    fun setCrossColor(context: Context, v: Int) {
        sp(context).edit().putInt(K_CROSS_COLOR, v).apply()
    }

    // --- диммер (процент затемнения 0..70) ---

    fun dimmer(context: Context): Int = sp(context).getInt(K_DIMMER, 0).coerceIn(0, 70)

    fun setDimmer(context: Context, v: Int) {
        sp(context).edit().putInt(K_DIMMER, v.coerceIn(0, 70)).apply()
    }

    // --- метки (мини-карта) ---

    fun markers(context: Context): List<Marker> = readList(context, K_MARKERS) {
        Marker(it.getString("name"), it.getInt("bearing").coerceIn(0, 359))
    }

    fun addMarker(context: Context, marker: Marker) {
        val list = markers(context).toMutableList()
        list.add(marker)
        writeMarkers(context, list)
    }

    fun removeMarker(context: Context, index: Int) {
        val list = markers(context).toMutableList()
        if (index in list.indices) list.removeAt(index)
        writeMarkers(context, list)
    }

    private fun writeMarkers(context: Context, list: List<Marker>) {
        val arr = JSONArray()
        list.forEach {
            arr.put(JSONObject().apply {
                put("name", it.name)
                put("bearing", it.bearing)
            })
        }
        sp(context).edit().putString(K_MARKERS, arr.toString()).apply()
    }

    // --- цели добычи ---

    fun checks(context: Context): List<CheckItem> = readList(context, K_CHECKS) {
        CheckItem(
            it.getString("name"),
            it.getInt("target").coerceIn(1, 1_000_000),
            it.optInt("count", 0).coerceIn(0, 1_000_000)
        )
    }

    fun addCheck(context: Context, item: CheckItem) {
        val list = checks(context).toMutableList()
        list.add(item)
        writeChecks(context, list)
    }

    fun removeCheck(context: Context, index: Int) {
        val list = checks(context).toMutableList()
        if (index in list.indices) list.removeAt(index)
        writeChecks(context, list)
    }

    fun bumpCheck(context: Context, index: Int, delta: Int) {
        val list = checks(context).toMutableList()
        if (index in list.indices) {
            list[index].count = (list[index].count + delta).coerceIn(0, list[index].target)
            writeChecks(context, list)
        }
    }

    fun resetChecks(context: Context) {
        val list = checks(context).map { CheckItem(it.name, it.target, 0) }
        writeChecks(context, list)
    }

    private fun writeChecks(context: Context, list: List<CheckItem>) {
        val arr = JSONArray()
        list.forEach {
            arr.put(JSONObject().apply {
                put("name", it.name)
                put("target", it.target)
                put("count", it.count)
            })
        }
        sp(context).edit().putString(K_CHECKS, arr.toString()).apply()
    }

    // --- таймеры ---

    fun presets(context: Context): List<TimerPreset> = readList(context, K_PRESETS) {
        TimerPreset(it.getInt("minutes").coerceIn(1, 720))
    }

    fun addPreset(context: Context, minutes: Int) {
        val list = presets(context).toMutableList()
        list.add(TimerPreset(minutes.coerceIn(1, 720)))
        writePresets(context, list)
    }

    fun removePreset(context: Context, index: Int) {
        val list = presets(context).toMutableList()
        if (index in list.indices) list.removeAt(index)
        writePresets(context, list)
    }

    private fun writePresets(context: Context, list: List<TimerPreset>) {
        val arr = JSONArray()
        list.forEach { arr.put(JSONObject().put("minutes", it.minutes)) }
        sp(context).edit().putString(K_PRESETS, arr.toString()).apply()
    }

    fun actives(context: Context): List<ActiveTimer> = readList(context, K_ACTIVES) {
        ActiveTimer(
            it.getInt("minutes").coerceIn(1, 720),
            it.getLong("endAt"),
            it.optBoolean("notified", false)
        )
    }

    fun startTimer(context: Context, minutes: Int) {
        val list = actives(context).toMutableList()
        list.add(ActiveTimer(minutes.coerceIn(1, 720), System.currentTimeMillis() + minutes * 60_000L))
        writeActives(context, list)
    }

    fun removeActive(context: Context, index: Int) {
        val list = actives(context).toMutableList()
        if (index in list.indices) list.removeAt(index)
        writeActives(context, list)
    }

    fun writeActives(context: Context, list: List<ActiveTimer>) {
        val arr = JSONArray()
        list.forEach {
            arr.put(JSONObject().apply {
                put("minutes", it.minutes)
                put("endAt", it.endAt)
                put("notified", it.notified)
            })
        }
        sp(context).edit().putString(K_ACTIVES, arr.toString()).apply()
    }

    // --- универсальный читатель JSON-списков ---

    private fun <T> readList(
        context: Context,
        key: String,
        mapper: (JSONObject) -> T
    ): List<T> {
        val raw = sp(context).getString(key, null) ?: return emptyList()
        return try {
            val arr = JSONArray(raw)
            (0 until arr.length()).mapNotNull { i ->
                try {
                    mapper(arr.getJSONObject(i))
                } catch (e: Exception) {
                    null
                }
            }
        } catch (e: Exception) {
            emptyList()
        }
    }
}
