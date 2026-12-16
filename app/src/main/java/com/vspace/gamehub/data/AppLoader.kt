package com.vspace.gamehub.data

import android.content.Context
import android.content.pm.ApplicationInfo
import android.os.Build

/** Приложение, которое можно добавить в виртуальное пространство. */
data class AppEntry(
    val pkg: String,
    val label: String,
    val icon: android.graphics.drawable.Drawable?,
    val isGame: Boolean,
    var inSpace: Boolean
)

object AppLoader {

    /** Загружает запускаемые приложения, помечая игры и уже добавленные в пространство. */
    fun loadInstalled(context: Context, spacePkgs: Set<String>): List<AppEntry> {
        val pm = context.packageManager
        return pm.getInstalledApplications(0)
            .asSequence()
            .filter { it.packageName != context.packageName }
            .filter { pm.getLaunchIntentForPackage(it.packageName) != null }
            .map { ai ->
                val isGame = Build.VERSION.SDK_INT >= Build.VERSION_CODES.O &&
                    ai.category == ApplicationInfo.CATEGORY_GAME
                AppEntry(
                    pkg = ai.packageName,
                    label = ai.loadLabel(pm).toString(),
                    icon = try {
                        ai.loadIcon(pm)
                    } catch (e: Exception) {
                        null
                    },
                    isGame = isGame,
                    inSpace = spacePkgs.contains(ai.packageName)
                )
            }
            .sortedWith(compareByDescending<AppEntry> { it.isGame }.thenBy { it.label.lowercase() })
            .toList()
    }
}
