package com.vspace.gamehub.util

import android.app.ActivityManager
import android.content.Context
import android.content.Intent
import android.content.pm.ApplicationInfo

/** Память, «буст» фоновых процессов и запуск игр. */
object BoostHelper {

    data class Memory(val total: Long, val avail: Long) {
        val freePercent: Int
            get() = if (total <= 0) 0 else ((avail * 100) / total).toInt()
    }

    fun memory(context: Context): Memory {
        val am = context.getSystemService(Context.ACTIVITY_SERVICE) as ActivityManager
        val info = ActivityManager.MemoryInfo()
        am.getMemoryInfo(info)
        return Memory(info.totalMem, info.availMem)
    }

    private fun homePackage(context: Context): String? {
        val intent = Intent(Intent.ACTION_MAIN).addCategory(Intent.CATEGORY_HOME)
        return try {
            context.packageManager.resolveActivity(intent, 0)?.activityInfo?.packageName
        } catch (e: Exception) {
            null
        }
    }

    /**
     * Закрывает фоновые (кэшированные) процессы сторонних приложений.
     * Возвращает количество закрытых пакетов. Системные и persistent не трогаем.
     */
    fun killBackground(context: Context): Int {
        val am = context.getSystemService(Context.ACTIVITY_SERVICE) as ActivityManager
        val home = homePackage(context)
        var closed = 0
        for (ai in context.packageManager.getInstalledApplications(0)) {
            val pkg = ai.packageName
            if (pkg == context.packageName || pkg == home) continue
            if (ai.packageName == "com.android.systemui") continue
            if ((ai.flags and ApplicationInfo.FLAG_PERSISTENT) != 0) continue
            if ((ai.flags and ApplicationInfo.FLAG_SYSTEM) != 0) continue
            try {
                am.killBackgroundProcesses(pkg)
                closed++
            } catch (e: Exception) {
                // игнорируем отдельные сбои
            }
        }
        return closed
    }

    fun launchIntent(context: Context, pkg: String): Intent? =
        try {
            context.packageManager.getLaunchIntentForPackage(pkg)
        } catch (e: Exception) {
            null
        }
}
