package com.ns1.xauusdsignal

import android.content.ClipData
import android.content.ClipboardManager
import android.content.Context
import android.content.res.ColorStateList
import android.graphics.Color
import android.graphics.drawable.GradientDrawable
import android.view.LayoutInflater
import android.view.View
import android.view.ViewGroup
import android.widget.ImageButton
import android.widget.LinearLayout
import android.widget.TextView
import android.widget.Toast
import androidx.core.content.ContextCompat
import androidx.recyclerview.widget.DiffUtil
import androidx.recyclerview.widget.ListAdapter
import androidx.recyclerview.widget.RecyclerView
import com.ns1.xauusdsignal.data.Signal
import com.ns1.xauusdsignal.utils.AdManager
import com.ns1.xauusdsignal.utils.PriceFormatter
import java.time.OffsetDateTime
import java.time.ZoneId
import java.time.format.DateTimeFormatter
import java.util.Locale

class SignalAdapter : ListAdapter<Signal, RecyclerView.ViewHolder>(SignalDiffCallback()) {

    companion object {
        private const val VIEW_TYPE_SIGNAL = 1
        private const val VIEW_TYPE_MESSAGE = 2
        private const val VIEW_TYPE_BANNER_AD = 3
        private const val VIEW_TYPE_NATIVE_AD = 4

        fun formatTimestamp(isoTimestamp: String?): String {
            if (isoTimestamp.isNullOrBlank()) return ""
            return try {
                val odt = OffsetDateTime.parse(isoTimestamp)
                val localDateTime = odt.atZoneSameInstant(ZoneId.systemDefault())
                val formatter = DateTimeFormatter.ofPattern("dd/MM/yyyy HH:mm", Locale.getDefault())
                formatter.format(localDateTime)
            } catch (_: Exception) {
                try {
                    val ldt = java.time.LocalDateTime.parse(isoTimestamp)
                    val zdt = ldt.atZone(ZoneId.of("UTC")).withZoneSameInstant(ZoneId.systemDefault())
                    val formatter = DateTimeFormatter.ofPattern("dd/MM/yyyy HH:mm", Locale.getDefault())
                    formatter.format(zdt)
                } catch (_: Exception) {
                    isoTimestamp
                }
            }
        }
    }

    fun submitSignals(signals: List<Signal>) {
        if (!AdManager.ADS_ENABLED) {
            super.submitList(signals)
            return
        }
        // Banner antes do primeiro sinal (suave para novatos), depois intercalado:
        // sinal, sinal, grande, sinal, sinal, banner...
        val ordered = mutableListOf<Signal>()
        var signalCount = 0
        var adCount = 0
        val first = signals.firstOrNull { it.itemType == "SIGNAL" }
        if (first != null) {
            ordered.add(
                Signal(
                    id = -1000 - adCount,
                    itemType = "BANNER_AD",
                    timestamp = first.timestamp
                )
            )
            adCount++
        }
        for (signal in signals) {
            if (signal.itemType != "SIGNAL") {
                ordered.add(signal)
                continue
            }
            ordered.add(signal)
            signalCount++
            if (signalCount % 2 == 0) {
                // Alterna: grande (pares 2, 6, 10...) | banner (pares 4, 8, 12...)
                val adType = if ((signalCount / 2) % 2 == 1) "NATIVE_AD" else "BANNER_AD"
                ordered.add(
                    Signal(
                        id = -1000 - adCount,
                        itemType = adType,
                        timestamp = signal.timestamp
                    )
                )
                adCount++
            }
        }
        super.submitList(ordered)
    }

    override fun getItemViewType(position: Int): Int {
        val item = getItem(position)
        return when (item.itemType) {
            "SIGNAL" -> VIEW_TYPE_SIGNAL
            "MESSAGE" -> VIEW_TYPE_MESSAGE
            "BANNER_AD" -> VIEW_TYPE_BANNER_AD
            "NATIVE_AD" -> VIEW_TYPE_NATIVE_AD
            else -> VIEW_TYPE_SIGNAL
        }
    }

    override fun onCreateViewHolder(parent: ViewGroup, viewType: Int): RecyclerView.ViewHolder {
        val inflater = LayoutInflater.from(parent.context)
        return when (viewType) {
            VIEW_TYPE_SIGNAL -> SignalViewHolder(inflater.inflate(R.layout.signal_item, parent, false))
            VIEW_TYPE_MESSAGE -> MessageViewHolder(inflater.inflate(R.layout.message_item, parent, false))
            VIEW_TYPE_BANNER_AD -> BannerAdViewHolder(inflater.inflate(R.layout.ad_item, parent, false))
            VIEW_TYPE_NATIVE_AD -> NativeAdViewHolder(inflater.inflate(R.layout.native_ad_layout, parent, false))
            else -> throw IllegalArgumentException("Invalid view type")
        }
    }

    override fun onBindViewHolder(holder: RecyclerView.ViewHolder, position: Int) {
        val item = getItem(position)
        when (holder) {
            is SignalViewHolder -> holder.bind(item)
            is MessageViewHolder -> holder.bind(item)
            is BannerAdViewHolder -> {}
            is NativeAdViewHolder -> holder.bind()
        }
    }

    class BannerAdViewHolder(view: View) : RecyclerView.ViewHolder(view) {
        init {
            val container = itemView as ViewGroup
            if (container.childCount == 0) {
                AdManager.loadBanner(container)
            }
        }
    }

    class NativeAdViewHolder(view: View) : RecyclerView.ViewHolder(view) {
        private val nativeAdView: com.google.android.gms.ads.nativead.NativeAdView =
            view.findViewById(R.id.native_ad_view)

        fun bind() {
            loadNativeAdWithFallback(0)
        }

        private fun loadNativeAdWithFallback(index: Int) {
            val context = itemView.context
            val adUnitToTry = when {
                index < AdManager.NATIVE_IDS.size -> AdManager.NATIVE_IDS[index]
                else -> {
                    itemView.visibility = View.GONE
                    return
                }
            }

            val adLoader = com.google.android.gms.ads.AdLoader.Builder(context, adUnitToTry)
                .forNativeAd { nativeAd ->
                    itemView.visibility = View.VISIBLE
                    populateNativeAdView(nativeAd, nativeAdView)
                }
                .withAdListener(object : com.google.android.gms.ads.AdListener() {
                    override fun onAdFailedToLoad(error: com.google.android.gms.ads.LoadAdError) {
                        loadNativeAdWithFallback(index + 1)
                    }
                })
                .build()

            adLoader.loadAd(com.google.android.gms.ads.AdRequest.Builder().build())
        }

        private fun populateNativeAdView(nativeAd: com.google.android.gms.ads.nativead.NativeAd, adView: com.google.android.gms.ads.nativead.NativeAdView) {
            adView.headlineView = adView.findViewById(R.id.ad_headline)
            adView.bodyView = adView.findViewById(R.id.ad_body)
            adView.callToActionView = adView.findViewById(R.id.ad_call_to_action)
            adView.iconView = adView.findViewById(R.id.ad_app_icon)
            adView.mediaView = adView.findViewById(R.id.ad_media)
            adView.advertiserView = adView.findViewById(R.id.ad_advertiser)

            (adView.headlineView as? TextView)?.text = nativeAd.headline
            adView.bodyView?.let {
                it.visibility = if (nativeAd.body == null) View.GONE else View.VISIBLE
                (it as? TextView)?.text = nativeAd.body
            }
            adView.callToActionView?.let {
                it.visibility = if (nativeAd.callToAction == null) View.GONE else View.VISIBLE
                (it as? TextView)?.text = nativeAd.callToAction
            }
            adView.iconView?.let {
                if (nativeAd.icon == null) {
                    it.visibility = View.GONE
                } else {
                    (it as? android.widget.ImageView)?.setImageDrawable(nativeAd.icon?.drawable)
                    it.visibility = View.VISIBLE
                }
            }
            adView.advertiserView?.let {
                it.visibility = if (nativeAd.advertiser == null) View.GONE else View.VISIBLE
                (it as? TextView)?.text = nativeAd.advertiser
            }

            adView.setNativeAd(nativeAd)
        }
    }

    class SignalViewHolder(view: View) : RecyclerView.ViewHolder(view) {
        private val cardView: com.google.android.material.card.MaterialCardView = itemView.findViewById(R.id.signal_card)
        private val assetView: TextView = itemView.findViewById(R.id.tv_asset)
        private val actionBadge: TextView = itemView.findViewById(R.id.tv_action_badge)
        private val tvEntryValue: TextView = itemView.findViewById(R.id.tv_entry_value)
        private val tvTpValue: TextView = itemView.findViewById(R.id.tv_tp_value)
        private val tvSlValue: TextView = itemView.findViewById(R.id.tv_sl_value)
        private val btnCopy: ImageButton = itemView.findViewById(R.id.btn_copy)
        private val timestampView: TextView = itemView.findViewById(R.id.signal_timestamp)
        private val authorView: TextView = itemView.findViewById(R.id.tv_signal_author)

        // Score
        private val containerScore: LinearLayout = itemView.findViewById(R.id.container_score)
        private val tvScoreVal: TextView = itemView.findViewById(R.id.tv_score_val)
        private val tvQualityBadge: TextView = itemView.findViewById(R.id.tv_quality_badge)

        // Target Nodes
        private val nodeTp1Icon: TextView = itemView.findViewById(R.id.node_tp1_icon)
        private val nodeTp2Icon: TextView = itemView.findViewById(R.id.node_tp2_icon)
        private val nodeTp3Icon: TextView = itemView.findViewById(R.id.node_tp3_icon)
        private val nodeTp4Icon: TextView = itemView.findViewById(R.id.node_tp4_icon)
        private val nodeTp5Icon: TextView = itemView.findViewById(R.id.node_tp5_icon)
        private val nodeSpIcon: TextView = itemView.findViewById(R.id.node_sp_icon)

        private val tvTp1Val: TextView = itemView.findViewById(R.id.tv_tp1_val)
        private val tvTp2Val: TextView = itemView.findViewById(R.id.tv_tp2_val)
        private val tvTp3Val: TextView = itemView.findViewById(R.id.tv_tp3_val)
        private val tvTp4Val: TextView = itemView.findViewById(R.id.tv_tp4_val)
        private val tvTp5Val: TextView = itemView.findViewById(R.id.tv_tp5_val)
        private val tvSpVal: TextView = itemView.findViewById(R.id.tv_sp_val)

        // Colunas e Divisores para ocultar se não houver TP4 / TP5
        private val colTp4: LinearLayout = itemView.findViewById(R.id.col_tp4)
        private val divTp3: View = itemView.findViewById(R.id.div_tp3)
        private val colTp5: LinearLayout = itemView.findViewById(R.id.col_tp5)
        private val divTp4: View = itemView.findViewById(R.id.div_tp4)

        // Banner Status
        private val bannerStatusFilled: LinearLayout = itemView.findViewById(R.id.banner_status_filled)
        private val ivStatusIcon: TextView = itemView.findViewById(R.id.iv_status_icon)
        private val tvStatusTitle: TextView = itemView.findViewById(R.id.tv_status_title)
        private val tvStatusSubtitle: TextView = itemView.findViewById(R.id.tv_status_subtitle)

        private fun Int.dpToPx(): Int = (this * itemView.resources.displayMetrics.density).toInt()

        fun bind(signal: Signal) {
            val context = itemView.context

            val isBuy = signal.action.equals("BUY", ignoreCase = true)
            val actionColor = if (isBuy) Color.parseColor("#00E676") else Color.parseColor("#FF3B30")
            val actionArrow = if (isBuy) "▲" else "▼"
            val actionName = (signal.action ?: if (isBuy) "BUY" else "SELL").uppercase()

            assetView.text = (signal.asset ?: "XAUUSD").uppercase()
            actionBadge.text = "$actionArrow $actionName"
            actionBadge.setTextColor(actionColor)

            val badgeDrawable = GradientDrawable().apply {
                shape = GradientDrawable.RECTANGLE
                cornerRadius = 6.dpToPx().toFloat()
                setColor(Color.TRANSPARENT)
                setStroke(1.dpToPx(), actionColor)
            }
            actionBadge.background = badgeDrawable

            // Score e Qualidade do Sinal
            val score = signal.score ?: 95
            tvScoreVal.text = score.toString()

            val (scoreColor, qualityText) = when {
                score >= 90 -> Pair(Color.parseColor("#00E676"), "★ Excellent Quality")
                score >= 75 -> Pair(Color.parseColor("#FFD600"), "★ High Quality")
                score >= 60 -> Pair(Color.parseColor("#FF9100"), "★ Moderate Quality")
                else -> Pair(Color.parseColor("#FF3B30"), "★ Risky Quality")
            }
            tvScoreVal.setTextColor(scoreColor)
            tvQualityBadge.text = qualityText
            tvQualityBadge.setTextColor(scoreColor)

            val circleDrawable = GradientDrawable().apply {
                shape = GradientDrawable.OVAL
                setColor(Color.parseColor("#0D1F16"))
                setStroke(2.dpToPx(), scoreColor)
            }
            containerScore.background = circleDrawable

            timestampView.text = formatTimestamp(signal.timestamp)
            authorView.text = if (!signal.author.isNullOrBlank()) context.getString(R.string.trader_format, signal.author) else ""
            authorView.visibility = if (!signal.author.isNullOrBlank()) View.VISIBLE else View.GONE

            val entry = PriceFormatter.format(signal.entryPrice, signal.asset)
            val tps = signal.takeProfit?.split("|")?.map { PriceFormatter.format(it.trim(), signal.asset) } ?: emptyList()
            val sl = PriceFormatter.format(signal.stopLoss, signal.asset)

            tvEntryValue.text = entry
            val countTps = if (tps.isNotEmpty()) "${tps.size} Targets" else "1 Target"
            tvTpValue.text = countTps
            tvSlValue.text = sl

            tvTp1Val.text = tps.getOrNull(0) ?: "-"
            tvTp2Val.text = tps.getOrNull(1) ?: "-"
            tvTp3Val.text = tps.getOrNull(2) ?: "-"

            // Visibilidade dinâmica de TP4 e TP5
            if (tps.size >= 4) {
                colTp4.visibility = View.VISIBLE
                divTp3.visibility = View.VISIBLE
                tvTp4Val.text = tps[3]
            } else {
                colTp4.visibility = View.GONE
                divTp3.visibility = View.GONE
            }

            if (tps.size >= 5) {
                colTp5.visibility = View.VISIBLE
                divTp4.visibility = View.VISIBLE
                tvTp5Val.text = tps[4]
            } else {
                colTp5.visibility = View.GONE
                divTp4.visibility = View.GONE
            }

            tvSpVal.text = sl

            val goldBorder = Color.parseColor("#FFA000")
            cardView.setStrokeColor(ColorStateList.valueOf(goldBorder))

            val currentResult = signal.result
            val targets = signal.closedTarget?.uppercase() ?: ""
            val hitTpCount = listOf("TP1", "TP2", "TP3", "TP4", "TP5").count { targets.contains(it) }
            val hitSp = targets.contains("SP") || targets.contains("SL")

            if (!currentResult.isNullOrBlank() || hitTpCount > 0 || hitSp) {
                updateTimelineNodes(signal.closedTarget, tps.size)
            } else {
                resetTimelineNodes()
            }

            btnCopy.setOnClickListener {
                val tpFormatted = tps.joinToString(" | ")
                val signalText = context.getString(R.string.signal_copy_format,
                    signal.asset, signal.action, entry, tpFormatted, sl)
                val clipboard = context.getSystemService(Context.CLIPBOARD_SERVICE) as ClipboardManager
                val clip = ClipData.newPlainText("XAUUSD Elite", signalText)
                clipboard.setPrimaryClip(clip)
                Toast.makeText(context, R.string.signal_copied, Toast.LENGTH_SHORT).show()
            }
        }

        private fun updateTimelineNodes(closedTarget: String?, totalTps: Int) {
            val hitBg = ContextCompat.getDrawable(itemView.context, R.drawable.bg_node_hit)
            val missBg = ContextCompat.getDrawable(itemView.context, R.drawable.bg_node_miss)
            val pendingBg = ContextCompat.getDrawable(itemView.context, R.drawable.bg_node_pending)

            val targets = closedTarget?.uppercase() ?: ""
            val hitSp = targets.contains("SP") || targets.contains("SL")

            val hasTp5 = targets.contains("TP5")
            val hasTp4 = targets.contains("TP4") || hasTp5
            val hasTp3 = targets.contains("TP3") || hasTp4
            val hasTp2 = targets.contains("TP2") || hasTp3
            val hasTp1 = targets.contains("TP1") || hasTp2
            val hitTpCount = listOf(hasTp1, hasTp2, hasTp3, hasTp4, hasTp5).count { it }

            // TP1
            if (hasTp1) {
                nodeTp1Icon.background = hitBg; nodeTp1Icon.text = "✓"; nodeTp1Icon.setTextColor(Color.WHITE)
            } else {
                nodeTp1Icon.background = pendingBg; nodeTp1Icon.text = "○"; nodeTp1Icon.setTextColor(Color.parseColor("#888888"))
            }

            // TP2
            if (hasTp2) {
                nodeTp2Icon.background = hitBg; nodeTp2Icon.text = "✓"; nodeTp2Icon.setTextColor(Color.WHITE)
            } else {
                nodeTp2Icon.background = pendingBg; nodeTp2Icon.text = "○"; nodeTp2Icon.setTextColor(Color.parseColor("#888888"))
            }

            // TP3
            if (hasTp3) {
                nodeTp3Icon.background = hitBg; nodeTp3Icon.text = "✓"; nodeTp3Icon.setTextColor(Color.WHITE)
            } else {
                nodeTp3Icon.background = pendingBg; nodeTp3Icon.text = "○"; nodeTp3Icon.setTextColor(Color.parseColor("#888888"))
            }

            // TP4
            if (hasTp4) {
                nodeTp4Icon.background = hitBg; nodeTp4Icon.text = "✓"; nodeTp4Icon.setTextColor(Color.WHITE)
            } else {
                nodeTp4Icon.background = pendingBg; nodeTp4Icon.text = "○"; nodeTp4Icon.setTextColor(Color.parseColor("#888888"))
            }

            // TP5
            if (hasTp5) {
                nodeTp5Icon.background = hitBg; nodeTp5Icon.text = "✓"; nodeTp5Icon.setTextColor(Color.WHITE)
            } else {
                nodeTp5Icon.background = pendingBg; nodeTp5Icon.text = "○"; nodeTp5Icon.setTextColor(Color.parseColor("#888888"))
            }

            // SP
            if (hitSp) {
                if (hitTpCount > 0) {
                    nodeSpIcon.background = hitBg; nodeSpIcon.text = "✓"; nodeSpIcon.setTextColor(Color.WHITE)
                } else {
                    nodeSpIcon.background = missBg; nodeSpIcon.text = "✕"; nodeSpIcon.setTextColor(Color.WHITE)
                }
            } else {
                nodeSpIcon.background = pendingBg; nodeSpIcon.text = "○"; nodeSpIcon.setTextColor(Color.parseColor("#888888"))
            }

            // Banner de Status
            if (hitTpCount > 0) {
                bannerStatusFilled.visibility = View.VISIBLE
                val hitTpsList = mutableListOf<String>()
                if (hasTp1) hitTpsList.add("TP1")
                if (hasTp2) hitTpsList.add("TP2")
                if (hasTp3) hitTpsList.add("TP3")
                if (hasTp4) hitTpsList.add("TP4")
                if (hasTp5) hitTpsList.add("TP5")

                val titleText = "${hitTpsList.joinToString(" & ")} Filled!"
                tvStatusTitle.text = titleText
                if (hitTpCount >= totalTps && totalTps > 0) {
                    tvStatusSubtitle.text = "All targets completed successfully! 🚀"
                } else {
                    tvStatusSubtitle.text = "Waiting for remaining TPs..."
                }
            } else if (hitSp) {
                bannerStatusFilled.visibility = View.VISIBLE
                tvStatusTitle.text = "Stop Loss Hit"
                tvStatusSubtitle.text = "Position closed by protection"
                ivStatusIcon.background = missBg
                ivStatusIcon.text = "✕"
            } else {
                bannerStatusFilled.visibility = View.GONE
            }
        }

        private fun resetTimelineNodes() {
            val pendingDrawable = ContextCompat.getDrawable(itemView.context, R.drawable.bg_node_pending)
            val pendingColor = Color.parseColor("#888888")
            nodeTp1Icon.background = pendingDrawable; nodeTp1Icon.text = "○"; nodeTp1Icon.setTextColor(pendingColor)
            nodeTp2Icon.background = pendingDrawable; nodeTp2Icon.text = "○"; nodeTp2Icon.setTextColor(pendingColor)
            nodeTp3Icon.background = pendingDrawable; nodeTp3Icon.text = "○"; nodeTp3Icon.setTextColor(pendingColor)
            nodeTp4Icon.background = pendingDrawable; nodeTp4Icon.text = "○"; nodeTp4Icon.setTextColor(pendingColor)
            nodeTp5Icon.background = pendingDrawable; nodeTp5Icon.text = "○"; nodeTp5Icon.setTextColor(pendingColor)
            nodeSpIcon.background = pendingDrawable; nodeSpIcon.text = "○"; nodeSpIcon.setTextColor(pendingColor)
            bannerStatusFilled.visibility = View.GONE
        }
    }

    class MessageViewHolder(view: View) : RecyclerView.ViewHolder(view) {
        private val messageTextView: TextView = itemView.findViewById(R.id.message_text)
        private val timestampTextView: TextView = itemView.findViewById(R.id.message_timestamp)

        fun bind(signal: Signal) {
            messageTextView.text = signal.message
            timestampTextView.text = formatTimestamp(signal.timestamp)
        }
    }

    class SignalDiffCallback : DiffUtil.ItemCallback<Signal>() {
        override fun areItemsTheSame(oldItem: Signal, newItem: Signal): Boolean {
            return oldItem.id == newItem.id
        }

        override fun areContentsTheSame(oldItem: Signal, newItem: Signal): Boolean {
            return oldItem == newItem
        }
    }
}
