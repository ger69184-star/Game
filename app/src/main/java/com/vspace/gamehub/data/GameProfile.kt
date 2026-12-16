package com.vspace.gamehub.data

import org.json.JSONObject

/**
 * Профиль игры внутри виртуального пространства.
 * Чувствительность хранится здесь: выставь такое же значение в настройках самой игры.
 */
data class GameProfile(
    val pkg: String,
    var label: String,
    var sensX: Int = 50,
    var sensY: Int = 50,
    var boostBefore: Boolean = true,
    var dndOnLaunch: Boolean = false,
    var launchCount: Int = 0,
    var lastPlayed: Long = 0L,
    var addedAt: Long = System.currentTimeMillis(),
    var panelOnLaunch: Boolean = true
) {

    fun toJson(): JSONObject = JSONObject().apply {
        put("pkg", pkg)
        put("label", label)
        put("sensX", sensX)
        put("sensY", sensY)
        put("boost", boostBefore)
        put("dnd", dndOnLaunch)
        put("count", launchCount)
        put("last", lastPlayed)
        put("added", addedAt)
        put("panel", panelOnLaunch)
    }

    companion object {
        fun fromJson(o: JSONObject): GameProfile = GameProfile(
            pkg = o.getString("pkg"),
            label = o.optString("label", o.getString("pkg")),
            // coerceIn защищает от битых значений из SharedPreferences
            sensX = o.optInt("sensX", 50).coerceIn(0, 100),
            sensY = o.optInt("sensY", 50).coerceIn(0, 100),
            boostBefore = o.optBoolean("boost", true),
            dndOnLaunch = o.optBoolean("dnd", false),
            launchCount = o.optInt("count", 0),
            lastPlayed = o.optLong("last", 0L),
            addedAt = o.optLong("added", System.currentTimeMillis()),
            panelOnLaunch = o.optBoolean("panel", true)
        )
    }
}
