package com.vspace.gamehub.util

import android.app.NotificationManager
import android.content.Context
import android.content.Intent
import android.provider.Settings

/**
 * Режим «Не беспокоить» на время игры.
 * При включении запоминаем текущий фильтр и восстанавливаем его,
 * когда игрок возвращается в виртуалку.
 */
object DndHelper {

    private const val PREFS = "virtual_space_dnd"
    private const val K_ACTIVE = "active"
    private const val K_FILTER = "prev_filter"

    private fun manager(context: Context): NotificationManager =
        context.getSystemService(Context.NOTIFICATION_SERVICE) as NotificationManager

    fun hasAccess(context: Context): Boolean = try {
        manager(context).isNotificationPolicyAccessGranted
    } catch (e: Exception) {
        false
    }

    /** Включает полную тишину. false — нет разрешения. */
    fun enable(context: Context): Boolean {
        val nm = manager(context)
        if (!nm.isNotificationPolicyAccessGranted) return false
        val sp = context.getSharedPreferences(PREFS, Context.MODE_PRIVATE)
        try {
            if (!sp.getBoolean(K_ACTIVE, false)) {
                sp.edit()
                    .putBoolean(K_ACTIVE, true)
                    .putInt(K_FILTER, nm.currentInterruptionFilter)
                    .apply()
            }
            nm.setInterruptionFilter(NotificationManager.INTERRUPTION_FILTER_NONE)
            return true
        } catch (e: Exception) {
            return false
        }
    }

    /** Восстанавливает прежний режим, если мы его включали. Вызывать в onResume. */
    fun restoreIfNeeded(context: Context) {
        val sp = context.getSharedPreferences(PREFS, Context.MODE_PRIVATE)
        if (!sp.getBoolean(K_ACTIVE, false)) return
        sp.edit().putBoolean(K_ACTIVE, false).apply()
        val nm = manager(context)
        if (!nm.isNotificationPolicyAccessGranted) return
        try {
            val prev = sp.getInt(K_FILTER, NotificationManager.INTERRUPTION_FILTER_ALL)
            nm.setInterruptionFilter(prev)
        } catch (e: Exception) {
            // не критично
        }
    }

    /** Активен ли режим, включённый виртуалкой. */
    fun isActive(context: Context): Boolean = try {
        context.getSharedPreferences(PREFS, Context.MODE_PRIVATE).getBoolean(K_ACTIVE, false)
    } catch (e: Exception) {
        false
    }

    fun openAccessSettings(context: Context) {
        // NEW_TASK обязателен, когда вызывается из сервиса/оверлея
        val flags = Intent.FLAG_ACTIVITY_NEW_TASK
        try {
            context.startActivity(
                Intent(Settings.ACTION_NOTIFICATION_POLICY_ACCESS_SETTINGS).addFlags(flags)
            )
        } catch (e: Exception) {
            try {
                context.startActivity(Intent(Settings.ACTION_SETTINGS).addFlags(flags))
            } catch (e2: Exception) {
                // ничего не поделать
            }
        }
    }
}
