package com.vspace.gamehub

import android.os.Bundle
import android.view.View
import android.widget.Toast
import androidx.appcompat.app.AppCompatActivity
import androidx.core.widget.doAfterTextChanged
import androidx.lifecycle.lifecycleScope
import androidx.recyclerview.widget.LinearLayoutManager
import com.vspace.gamehub.data.AppEntry
import com.vspace.gamehub.data.AppLoader
import com.vspace.gamehub.data.GameProfile
import com.vspace.gamehub.data.GameRepository
import com.vspace.gamehub.databinding.ActivityAddGameBinding
import com.vspace.gamehub.ui.AppPickerAdapter
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext

/**
 * Экран «Добавить игру»: все запускаемые приложения телефона,
 * игры — отдельной группой сверху. Тап по строке — добавить/убрать.
 */
class AddGameActivity : AppCompatActivity() {

    private lateinit var binding: ActivityAddGameBinding
    private lateinit var adapter: AppPickerAdapter
    private var allApps: List<AppEntry> = emptyList()
    private var gamesOnly = true
    private var query = ""

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        binding = ActivityAddGameBinding.inflate(layoutInflater)
        setContentView(binding.root)

        binding.toolbar.setNavigationOnClickListener { finish() }

        adapter = AppPickerAdapter { entry -> toggle(entry) }
        binding.rvApps.layoutManager = LinearLayoutManager(this)
        binding.rvApps.adapter = adapter

        binding.chipGroup.setOnCheckedChangeListener { _, checkedId ->
            gamesOnly = checkedId == R.id.chipGames
            applyFilter()
        }

        binding.editSearch.doAfterTextChanged { text ->
            query = text?.toString()?.trim() ?: ""
            applyFilter()
        }

        loadApps()
    }

    private fun loadApps() {
        lifecycleScope.launch {
            val spacePkgs = GameRepository.load(this@AddGameActivity)
                .map { it.pkg }
                .toSet()
            allApps = withContext(Dispatchers.IO) {
                AppLoader.loadInstalled(this@AddGameActivity, spacePkgs)
            }
            applyFilter()
        }
    }

    private fun applyFilter() {
        val filtered = allApps.filter { app ->
            (!gamesOnly || app.isGame) &&
                (query.isEmpty() ||
                    app.label.contains(query, ignoreCase = true) ||
                    app.pkg.contains(query, ignoreCase = true))
        }
        adapter.submitList(filtered)
        binding.txtEmpty.visibility = if (filtered.isEmpty()) View.VISIBLE else View.GONE
    }

    private fun toggle(entry: AppEntry) {
        if (entry.inSpace) {
            GameRepository.remove(this, entry.pkg)
            entry.inSpace = false
            Toast.makeText(this, R.string.removed_toast, Toast.LENGTH_SHORT).show()
        } else {
            GameRepository.add(
                this,
                GameProfile(pkg = entry.pkg, label = entry.label)
            )
            entry.inSpace = true
            Toast.makeText(this, R.string.added_toast, Toast.LENGTH_SHORT).show()
        }
        applyFilter()
    }
}
