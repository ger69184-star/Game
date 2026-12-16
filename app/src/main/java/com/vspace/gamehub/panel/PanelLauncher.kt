package com.vspace.gamehub.panel

import android.content.Context
import android.content.Intent
import android.os.Build
import android.provider.Settings
import android.widget.Toast
import androidx.core.content.ContextCompat
import com.vspace.gamehub.data.GameProfile

/** Запуск игровой панели перед стартом игры (если всё разрешено). */
object PanelLauncher {

    fun maybeStart(context: Context, profile: GameProfile) {
        PanelPrefs.init(context)
        if (!profile.panelOnLaunch) return
        if (!PanelPrefs.autoStart(context)) return
        if (!Settings.canDrawOverlays(context)) return
        try {
            ContextCompat.startForegroundService(
                context,
                Intent(context, PanelService::class.java)
            )
        } catch (e: Exception) {
            // панель не критична для игры
        }
    }

    /** Показать/спросить разрешение (вызывается из настроек). */
    fun requestOverlay(context: Context) {
        try {
            context.startActivity(
                Intent(
                    Settings.ACTION_MANAGE_OVERLAY_PERMISSION,
                    android.net.Uri.parse("package:${context.packageName}")
                ).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
            )
        } catch (e: Exception) {
            Toast.makeText(context, com.vspace.gamehub.R.string.err_fields, Toast.LENGTH_SHORT).show()
        }
    }
}
