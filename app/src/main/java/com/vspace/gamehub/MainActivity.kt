package com.vspace.gamehub

import android.content.Intent
import android.graphics.drawable.Drawable
import android.os.Build
import android.os.Bundle
import android.view.Menu
import android.view.MenuItem
import android.view.View
import android.widget.Toast
import androidx.appcompat.app.AppCompatActivity
import androidx.lifecycle.lifecycleScope
import androidx.recyclerview.widget.GridLayoutManager
import com.vspace.gamehub.data.GameProfile
import com.vspace.gamehub.data.GameRepository
import com.vspace.gamehub.databinding.ActivityMainBinding
import com.vspace.gamehub.panel.PanelLauncher
import com.vspace.gamehub.panel.PanelSettingsActivity
import com.vspace.gamehub.ui.SpaceAdapter
import com.vspace.gamehub.util.BoostHelper
import com.vspace.gamehub.util.DndHelper
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import java.util.Locale

/**
 * Главный экран: виртуальное пространство с играми,
 * буст памяти и советы под конкретный телефон (Techno POVA 5 / HiOS).
 */
class MainActivity : AppCompatActivity() {

    private lateinit var binding: ActivityMainBinding
    private lateinit var adapter: SpaceAdapter
    private val iconCache = mutableMapOf<String, Drawable?>()

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        binding = ActivityMainBinding.inflate(layoutInflater)
        setContentView(binding.root)

        binding.toolbar.subtitle = "${Build.MANUFACTURER.uppercase()} ${Build.MODEL}"

        adapter = SpaceAdapter(
            iconFor = { pkg -> iconCache.getOrPut(pkg) { iconOrNull(pkg) } },
            onLaunch = { profile -> launchGame(profile) },
            onOpenSettings = { profile -> openDetail(profile) }
        )
        binding.rvGames.layoutManager = GridLayoutManager(this, gridColumns())
        binding.rvGames.adapter = adapter

        binding.fabAdd.setOnClickListener {
            startActivity(Intent(this, AddGameActivity::class.java))
        }
        binding.btnBoost.setOnClickListener { runBoost() }

        setupTips()
    }

    override fun onResume() {
        super.onResume()
        DndHelper.restoreIfNeeded(this)
        refreshMemory()
        refreshGames()
    }

    private fun iconOrNull(pkg: String): Drawable? = try {
        packageManager.getApplicationIcon(pkg)
    } catch (e: Exception) {
        null
    }

    private fun gridColumns(): Int {
        val widthDp = (resources.displayMetrics.widthPixels / resources.displayMetrics.density).toInt()
        return (widthDp / 110).coerceIn(3, 6)
    }

    private fun refreshGames() {
        val list = GameRepository.load(this).sortedWith(
            compareByDescending<GameProfile> { it.lastPlayed }
                .thenByDescending { it.addedAt }
        )
        adapter.submitList(list)
        val empty = list.isEmpty()
        binding.txtEmpty.visibility = if (empty) View.VISIBLE else View.GONE
        binding.rvGames.visibility = if (empty) View.GONE else View.VISIBLE
        binding.txtGamesTitle.visibility = if (empty) View.GONE else View.VISIBLE
    }

    private fun refreshMemory() {
        val mem = BoostHelper.memory(this)
        binding.txtMemory.text = getString(
            R.string.memory_free,
            formatGb(mem.avail),
            formatGb(mem.total)
        )
        binding.memProgress.setProgressCompat(mem.freePercent, true)
    }

    private fun formatGb(bytes: Long): String =
        String.format(Locale.US, "%.1f", bytes / 1073741824.0)

    private fun runBoost() {
        binding.btnBoost.isEnabled = false
        binding.memProgress.isIndeterminate = true
        lifecycleScope.launch {
            val before = BoostHelper.memory(this@MainActivity)
            withContext(Dispatchers.IO) {
                BoostHelper.killBackground(this@MainActivity)
            }
            delay(600)
            val after = BoostHelper.memory(this@MainActivity)
            binding.memProgress.isIndeterminate = false
            refreshMemory()
            binding.btnBoost.isEnabled = true
            val freedMb = ((after.avail - before.avail) / 1048576L).toInt()
            val msg = if (freedMb >= 8) {
                getString(R.string.boost_freed, freedMb)
            } else {
                getString(R.string.boost_clean)
            }
            Toast.makeText(this@MainActivity, msg, Toast.LENGTH_SHORT).show()
        }
    }

    override fun onCreateOptionsMenu(menu: Menu): Boolean {
        menuInflater.inflate(R.menu.main_menu, menu)
        return true
    }

    override fun onOptionsItemSelected(item: MenuItem): Boolean =
        when (item.itemId) {
            R.id.menuPanel -> {
                startActivity(Intent(this, PanelSettingsActivity::class.java))
                true
            }
            R.id.menuRoot -> {
                startActivity(Intent(this, RootActivity::class.java))
                true
            }
            else -> super.onOptionsItemSelected(item)
        }

    private fun launchGame(profile: GameProfile) {
        val intent = BoostHelper.launchIntent(this, profile.pkg)
        if (intent == null) {
            Toast.makeText(this, R.string.launch_failed, Toast.LENGTH_SHORT).show()
            return
        }
        if (profile.dndOnLaunch) {
            DndHelper.enable(this)
        }
        profile.launchCount += 1
        profile.lastPlayed = System.currentTimeMillis()
        GameRepository.update(this, profile)
        PanelLauncher.maybeStart(this, profile)
        startActivity(intent)
    }

    private fun openDetail(profile: GameProfile) {
        startActivity(
            Intent(this, GameDetailActivity::class.java)
                .putExtra(GameDetailActivity.EXTRA_PKG, profile.pkg)
        )
    }

    private fun setupTips() {
        val manufacturer = Build.MANUFACTURER.uppercase(Locale.US)
        val model = Build.MODEL.uppercase(Locale.US)
        val isTecnoPova = manufacturer.contains("TECNO") || model.contains("POVA")
        binding.txtTipsTitle.text = if (isTecnoPova) {
            "Советы для Techno POVA 5 (HiOS)"
        } else {
            "Советы для вашего телефона"
        }
        binding.txtTips.setText(if (isTecnoPova) R.string.tips_tecno else R.string.tips_generic)
    }
}
