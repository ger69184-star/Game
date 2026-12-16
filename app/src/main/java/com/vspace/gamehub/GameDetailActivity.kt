package com.vspace.gamehub

import android.content.ClipData
import android.content.ClipboardManager
import android.content.Context
import android.content.Intent
import android.net.Uri
import android.os.Bundle
import android.provider.Settings
import android.widget.Toast
import androidx.appcompat.app.AppCompatActivity
import androidx.lifecycle.lifecycleScope
import com.google.android.material.dialog.MaterialAlertDialogBuilder
import com.vspace.gamehub.data.GameProfile
import com.vspace.gamehub.data.GameRepository
import com.vspace.gamehub.databinding.ActivityGameDetailBinding
import com.vspace.gamehub.panel.PanelLauncher
import com.vspace.gamehub.util.BoostHelper
import com.vspace.gamehub.util.DndHelper
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale

/**
 * Настройки игры внутри виртуалки: чувствительность, буст,
 * «Не беспокоить», статистика запусков.
 */
class GameDetailActivity : AppCompatActivity() {

    companion object {
        const val EXTRA_PKG = "extra_pkg"
    }

    private lateinit var binding: ActivityGameDetailBinding
    private var profile: GameProfile? = null
    private var pkg: String = ""

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        pkg = intent.getStringExtra(EXTRA_PKG) ?: ""
        val loaded = GameRepository.get(this, pkg)
        if (pkg.isEmpty() || loaded == null) {
            finish()
            return
        }
        profile = loaded

        binding = ActivityGameDetailBinding.inflate(layoutInflater)
        setContentView(binding.root)

        binding.toolbar.setNavigationOnClickListener { finish() }

        binding.imgIcon.setImageDrawable(
            try {
                packageManager.getApplicationIcon(pkg)
            } catch (e: Exception) {
                androidx.core.content.ContextCompat.getDrawable(
                    this,
                    R.drawable.ic_app_default
                )
            }
        )
        binding.txtName.text = loaded.label
        binding.txtPkg.text = pkg
        refreshStats(loaded)

        // Чувствительность
        binding.sliderX.value = loaded.sensX.toFloat()
        binding.sliderY.value = loaded.sensY.toFloat()
        refreshSensLabels(loaded)
        binding.sliderX.addOnChangeListener { _, value, _ ->
            profile?.sensX = value.toInt()
            refreshSensLabels(profile ?: return@addOnChangeListener)
        }
        binding.sliderY.addOnChangeListener { _, value, _ ->
            profile?.sensY = value.toInt()
            refreshSensLabels(profile ?: return@addOnChangeListener)
        }

        binding.btnCopy.setOnClickListener {
            val p = profile ?: return@setOnClickListener
            val text = "X: ${p.sensX} · Y: ${p.sensY}"
            val clipboard = getSystemService(Context.CLIPBOARD_SERVICE) as ClipboardManager
            clipboard.setPrimaryClip(ClipData.newPlainText("sensitivity", text))
            Toast.makeText(this, getString(R.string.sens_copied, text), Toast.LENGTH_SHORT).show()
        }

        // Переключатели
        binding.swBoost.isChecked = loaded.boostBefore
        binding.swBoost.setOnCheckedChangeListener { _, checked ->
            profile?.boostBefore = checked
        }
        binding.swDnd.isChecked = loaded.dndOnLaunch
        binding.swDnd.setOnCheckedChangeListener { _, checked ->
            profile?.dndOnLaunch = checked
            if (checked && !DndHelper.hasAccess(this)) {
                DndHelper.openAccessSettings(this)
            }
        }

        binding.swPanel.isChecked = loaded.panelOnLaunch
        binding.swPanel.setOnCheckedChangeListener { _, checked ->
            profile?.panelOnLaunch = checked
            if (checked && !Settings.canDrawOverlays(this)) {
                Toast.makeText(this, R.string.need_overlay, Toast.LENGTH_SHORT).show()
                PanelLauncher.requestOverlay(this)
            }
        }

        binding.btnPlay.setOnClickListener { playGame() }

        binding.btnAndroidSettings.setOnClickListener {
            try {
                startActivity(
                    Intent(
                        Settings.ACTION_APPLICATION_DETAILS_SETTINGS,
                        Uri.fromParts("package", pkg, null)
                    )
                )
            } catch (e: Exception) {
                Toast.makeText(this, R.string.launch_failed, Toast.LENGTH_SHORT).show()
            }
        }

        binding.btnRemove.setOnClickListener { confirmRemove() }
    }

    private fun refreshSensLabels(p: GameProfile) {
        binding.txtSensX.text = "${getString(R.string.sens_x)}: ${p.sensX}"
        binding.txtSensY.text = "${getString(R.string.sens_y)}: ${p.sensY}"
    }

    private fun refreshStats(p: GameProfile) {
        val date = if (p.lastPlayed == 0L) {
            getString(R.string.never)
        } else {
            SimpleDateFormat("dd.MM.yyyy HH:mm", Locale.getDefault())
                .format(Date(p.lastPlayed))
        }
        binding.txtStats.text = getString(R.string.stats, p.launchCount, date)
    }

    private fun playGame() {
        val p = profile ?: return
        val intent = BoostHelper.launchIntent(this, p.pkg)
        if (intent == null) {
            Toast.makeText(this, R.string.launch_failed, Toast.LENGTH_SHORT).show()
            return
        }
        lifecycleScope.launch {
            binding.btnPlay.isEnabled = false
            if (p.boostBefore) {
                withContext(Dispatchers.IO) { BoostHelper.killBackground(this@GameDetailActivity) }
                delay(400)
            }
            if (p.dndOnLaunch) {
                DndHelper.enable(this@GameDetailActivity)
            }
            p.launchCount += 1
            p.lastPlayed = System.currentTimeMillis()
            GameRepository.update(this@GameDetailActivity, p)
            refreshStats(p)
            binding.btnPlay.isEnabled = true
            PanelLauncher.maybeStart(this@GameDetailActivity, p)
            startActivity(intent)
        }
    }

    private fun confirmRemove() {
        val p = profile ?: return
        MaterialAlertDialogBuilder(this)
            .setTitle(R.string.remove_title)
            .setMessage(getString(R.string.remove_msg, p.label))
            .setPositiveButton(R.string.remove_from_space) { _, _ ->
                GameRepository.remove(this, p.pkg)
                Toast.makeText(this, R.string.removed_toast, Toast.LENGTH_SHORT).show()
                finish()
            }
            .setNegativeButton(R.string.cancel, null)
            .show()
    }

    override fun onResume() {
        super.onResume()
        DndHelper.restoreIfNeeded(this)
    }

    override fun onPause() {
        super.onPause()
        profile?.let { GameRepository.update(this, it) }
    }
}
