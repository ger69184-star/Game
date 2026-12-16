package com.vspace.gamehub.util

import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import kotlinx.coroutines.withTimeoutOrNull
import java.io.File
import java.util.concurrent.TimeUnit

/**
 * Рут-утилиты:
 * - isRooted() — быстрая проверка БЕЗ запроса su (только наличие файлов);
 * - execSu() — выполнение команды через su (с явного действия пользователя).
 *
 * Виртуалка НЕ выдаёт рут и не изменяет систему — она только использует
 * уже существующий рут, если владелец телефона его получил.
 */
object RootHelper {

    private val SU_PATHS = arrayOf(
        "/system/bin/su",
        "/system/xbin/su",
        "/sbin/su",
        "/su/bin/su",
        "/vendor/bin/su",
        "/system/vendor/bin/su"
    )

    private val MAGISK_PATHS = arrayOf(
        "/data/adb/magisk",
        "/data/adb/magisk.db",
        "/sbin/magisk",
        "/debug_ramdisk/magisk"
    )

    @Volatile
    private var cachedRooted: Boolean? = null

    /** Быстрая эвристика без запроса su. */
    fun isRooted(): Boolean {
        cachedRooted?.let { return it }
        val found = SU_PATHS.any { File(it).exists() } ||
            MAGISK_PATHS.any { File(it).exists() } ||
            whichSu() != null
        cachedRooted = found
        return found
    }

    fun setCached(value: Boolean) {
        cachedRooted = value
    }

    fun describe(): String = when {
        MAGISK_PATHS.any { File(it).exists() } -> "Magisk обнаружен"
        SU_PATHS.any { File(it).exists() } -> "Бинарник su найден"
        whichSu() != null -> "su найден в PATH"
        cachedRooted == true -> "Подтверждено проверкой"
        else -> "Ничего не найдено"
    }

    private fun whichSu(): String? = try {
        val process = ProcessBuilder("which", "su")
            .redirectErrorStream(true)
            .start()
        val out = process.inputStream.bufferedReader().use { it.readText() }
        if (process.waitFor(2, TimeUnit.SECONDS) && process.exitValue() == 0) {
            out.trim().ifEmpty { null }
        } else {
            null
        }
    } catch (e: Exception) {
        null
    }

    /**
     * Выполняет команду через `su -c`.
     * Возвращает (успех, вывод). Если su не подтверждён за отведённое время — таймаут.
     */
    suspend fun execSu(command: String, timeoutMs: Long = 8_000): Pair<Boolean, String> =
        withContext(Dispatchers.IO) {
            try {
                val process = ProcessBuilder("su", "-c", command)
                    .redirectErrorStream(true)
                    .start()

                val out = StringBuilder()
                val job = launch {
                    process.inputStream.bufferedReader().useLines { lines ->
                        for (line in lines) {
                            out.append(line).append('\n')
                        }
                    }
                }

                val finished = withTimeoutOrNull(timeoutMs) {
                    while (process.isAlive) delay(120)
                    true
                }

                if (finished != true) {
                    process.destroyForcibly()
                    job.cancel()
                    return@withContext false to "Таймаут (${timeoutMs / 1000} с) — запрос su не подтверждён"
                }

                withTimeoutOrNull(2_000) { job.join() }
                val code = process.exitValue()
                val text = out.toString().trim()
                if (code == 0) {
                    true to text.ifEmpty { "OK" }
                } else {
                    false to text.ifEmpty { "Код ошибки $code" }
                }
            } catch (e: Exception) {
                false to "Ошибка: ${e.message}"
            }
        }

    /** Явная проверка наличия рута (идёт запрос su). */
    suspend fun testSu(timeoutMs: Long = 8_000): Pair<Boolean, String> {
        val (ok, out) = execSu("id", timeoutMs)
        val rooted = ok && out.contains("uid=0")
        if (rooted) setCached(true)
        return rooted to out
    }
}
