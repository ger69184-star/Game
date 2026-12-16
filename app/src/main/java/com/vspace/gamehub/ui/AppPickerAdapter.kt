package com.vspace.gamehub.ui

import android.view.LayoutInflater
import android.view.ViewGroup
import androidx.core.content.ContextCompat
import androidx.recyclerview.widget.DiffUtil
import androidx.recyclerview.widget.ListAdapter
import androidx.recyclerview.widget.RecyclerView
import com.vspace.gamehub.R
import com.vspace.gamehub.data.AppEntry
import com.vspace.gamehub.databinding.ItemAppBinding

/** Список приложений на экране «Добавить игру». Клик по строке — добавить/убрать. */
class AppPickerAdapter(
    private val onToggle: (AppEntry) -> Unit
) : ListAdapter<AppEntry, AppPickerAdapter.VH>(DIFF) {

    inner class VH(val binding: ItemAppBinding) : RecyclerView.ViewHolder(binding.root)

    override fun onCreateViewHolder(parent: ViewGroup, viewType: Int): VH =
        VH(ItemAppBinding.inflate(LayoutInflater.from(parent.context), parent, false))

    override fun onBindViewHolder(holder: VH, position: Int) {
        val item = getItem(position)
        val b = holder.binding
        val ctx = b.root.context
        val icon = item.icon
            ?: ContextCompat.getDrawable(ctx, R.drawable.ic_app_default)
        b.imgIcon.setImageDrawable(icon)
        b.txtName.text = item.label
        b.txtPkg.text = item.pkg
        if (item.inSpace) {
            b.txtStatus.text = ctx.getString(R.string.in_space)
            b.txtStatus.setTextColor(ContextCompat.getColor(ctx, R.color.status_green))
        } else {
            b.txtStatus.text = ctx.getString(R.string.add)
            b.txtStatus.setTextColor(ContextCompat.getColor(ctx, R.color.accent_orange))
        }
        b.root.setOnClickListener { onToggle(item) }
    }

    companion object {
        private val DIFF = object : DiffUtil.ItemCallback<AppEntry>() {
            override fun areItemsTheSame(oldItem: AppEntry, newItem: AppEntry): Boolean =
                oldItem.pkg == newItem.pkg

            override fun areContentsTheSame(oldItem: AppEntry, newItem: AppEntry): Boolean =
                oldItem == newItem
        }
    }
}
