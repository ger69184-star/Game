package com.vspace.gamehub.data

import android.content.Context
import org.json.JSONArray

/** Хранилище списка игр виртуального пространства (SharedPreferences + JSON). */
object GameRepository {

    private const val PREFS = "virtual_space"
    private const val KEY = "profiles"

    fun load(context: Context): MutableList<GameProfile> {
        val raw = context.getSharedPreferences(PREFS, Context.MODE_PRIVATE)
            .getString(KEY, null) ?: return mutableListOf()
        return try {
            val arr = JSONArray(raw)
            (0 until arr.length())
                .map { GameProfile.fromJson(arr.getJSONObject(it)) }
                .toMutableList()
        } catch (e: Exception) {
            mutableListOf()
        }
    }

    private fun persist(context: Context, list: List<GameProfile>) {
        val arr = JSONArray()
        list.forEach { arr.put(it.toJson()) }
        context.getSharedPreferences(PREFS, Context.MODE_PRIVATE)
            .edit()
            .putString(KEY, arr.toString())
            .apply()
    }

    fun get(context: Context, pkg: String): GameProfile? =
        load(context).find { it.pkg == pkg }

    fun isAdded(context: Context, pkg: String): Boolean = get(context, pkg) != null

    fun add(context: Context, profile: GameProfile) {
        val list = load(context)
        if (list.none { it.pkg == profile.pkg }) {
            list.add(profile)
            persist(context, list)
        }
    }

    fun update(context: Context, profile: GameProfile) {
        val list = load(context)
        val index = list.indexOfFirst { it.pkg == profile.pkg }
        if (index >= 0) {
            list[index] = profile
            persist(context, list)
        }
    }

    fun remove(context: Context, pkg: String) {
        val list = load(context)
        list.removeAll { it.pkg == pkg }
        persist(context, list)
    }
}
