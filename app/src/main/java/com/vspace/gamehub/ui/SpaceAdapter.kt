package com.vspace.gamehub.ui

import android.graphics.drawable.Drawable
import android.view.LayoutInflater
import android.view.ViewGroup
import androidx.core.content.ContextCompat
import androidx.recyclerview.widget.DiffUtil
import androidx.recyclerview.widget.ListAdapter
import androidx.recyclerview.widget.RecyclerView
import com.vspace.gamehub.R
import com.vspace.gamehub.data.GameProfile
import com.vspace.gamehub.databinding.ItemGameBinding

/**
 * Сетка игр в главном экране.
 * Тап по карточке — запуск, шестерёнка — настройки профиля.
 */
class SpaceAdapter(
    private val iconFor: (String) -> Drawable?,
    private val onLaunch: (GameProfile) -> Unit,
    private val onOpenSettings: (GameProfile) -> Unit
) : ListAdapter<GameProfile, SpaceAdapter.VH>(DIFF) {

    inner class VH(val binding: ItemGameBinding) : RecyclerView.ViewHolder(binding.root)

    override fun onCreateViewHolder(parent: ViewGroup, viewType: Int): VH =
        VH(ItemGameBinding.inflate(LayoutInflater.from(parent.context), parent, false))

    override fun onBindViewHolder(holder: VH, position: Int) {
        val item = getItem(position)
        val b = holder.binding
        val icon = iconFor(item.pkg)
            ?: ContextCompat.getDrawable(b.root.context, R.drawable.ic_app_default)
        b.imgIcon.setImageDrawable(icon)
        b.txtName.text = item.label
        b.root.setOnClickListener { onLaunch(item) }
        b.btnGear.setOnClickListener { onOpenSettings(item) }
    }

    companion object {
        private val DIFF = object : DiffUtil.ItemCallback<GameProfile>() {
            override fun areItemsTheSame(oldItem: GameProfile, newItem: GameProfile): Boolean =
                oldItem.pkg == newItem.pkg

            override fun areContentsTheSame(oldItem: GameProfile, newItem: GameProfile): Boolean =
                oldItem == newItem
        }
    }
}
