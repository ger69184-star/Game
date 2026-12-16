package com.vspace.gamehub

import android.os.Bundle
import android.view.View
import android.widget.Toast
import androidx.appcompat.app.AppCompatActivity
import androidx.core.content.ContextCompat
import androidx.lifecycle.lifecycleScope
import com.vspace.gamehub.databinding.ActivityRootBinding
import com.vspace.gamehub.util.RootHelper
import kotlinx.coroutines.launch

/**
 * Рут-центр: статус рута, продвинутые функции (только при наличии su)
 * и инструкция по получению рута. Виртуалка сама рут НЕ выдаёт.
 */
class RootActivity : AppCompatActivity() {

    private lateinit var binding: ActivityRootBinding
    private var busy = false

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        binding = ActivityRootBinding.inflate(layoutInflater)
        setContentView(binding.root)

        binding.toolbar.setNavigationOnClickListener { finish() }

        renderStatus(RootHelper.isRooted(), RootHelper.describe())

        binding.btnCheckRoot.setOnClickListener { checkRoot() }
        binding.btnDeepRam.setOnClickListener {
            runCommand("echo 3 > /proc/sys/vm/drop_caches", 10_000, getString(R.string.root_ok_toast))
        }
        binding.btnTrimCaches.setOnClickListener {
            runCommand("pm trim-caches 1M", 60_000, null)
        }
        binding.btnForceStop.setOnClickListener {
            runCommand(FORCE_STOP_CMD, 60_000, getString(R.string.root_ok_toast))
        }
    }

    private fun renderStatus(rooted: Boolean, details: String) {
        binding.txtRootStatus.setText(if (rooted) R.string.root_status_yes else R.string.root_status_no)
        binding.txtRootStatus.setTextColor(
            ContextCompat.getColor(this, if (rooted) R.color.status_green else R.color.accent_orange)
        )
        binding.txtRootDetails.text = details
        binding.txtRootHint.visibility = if (rooted) View.GONE else View.VISIBLE
        setButtonsEnabled(rooted && !busy)
    }

    private fun setButtonsEnabled(enabled: Boolean) {
        binding.btnCheckRoot.isEnabled = !busy
        binding.btnDeepRam.isEnabled = enabled
        binding.btnTrimCaches.isEnabled = enabled
        binding.btnForceStop.isEnabled = enabled
    }

    private fun checkRoot() {
        if (busy) return
        busy = true
        setButtonsEnabled(RootHelper.isRooted())
        binding.btnCheckRoot.isEnabled = false
        binding.txtRootStatus.setText(R.string.root_checking)
        binding.txtRootLog.text = getString(R.string.root_checking)

        lifecycleScope.launch {
            val (rooted, out) = RootHelper.testSu(8_000)
            busy = false
            val effective = rooted || RootHelper.isRooted()
            binding.txtRootLog.text = out
            renderStatus(effective, out)
            if (!rooted) {
                Toast.makeText(this@RootActivity, R.string.root_fail_toast, Toast.LENGTH_SHORT).show()
            }
        }
    }

    private fun runCommand(cmd: String, timeout: Long, successToast: String?) {
        if (busy) return
        if (!RootHelper.isRooted()) {
            Toast.makeText(this, R.string.root_hint, Toast.LENGTH_SHORT).show()
            return
        }
        busy = true
        setButtonsEnabled(false)
        binding.btnCheckRoot.isEnabled = false
        binding.txtRootLog.text = getString(R.string.root_run)

        lifecycleScope.launch {
            val (ok, out) = RootHelper.execSu(cmd, timeout)
            busy = false
            binding.txtRootLog.text = (if (ok) "✓ " else "✗ ") + out
            if (ok) {
                RootHelper.setCached(true)
                if (successToast != null) {
                    Toast.makeText(this@RootActivity, successToast, Toast.LENGTH_SHORT).show()
                }
            } else {
                Toast.makeText(this@RootActivity, R.string.root_fail_toast, Toast.LENGTH_SHORT).show()
            }
            renderStatus(RootHelper.isRooted(), RootHelper.describe())
        }
    }

    companion object {
        private const val FORCE_STOP_CMD =
            "pm list packages -3 | cut -d: -f2 | grep -v com.vspace.gamehub | while read p; do am force-stop \$p; done"
    }
}
