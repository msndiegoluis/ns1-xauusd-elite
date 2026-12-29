package com.ns1.xauusdsignal.utils

import java.text.DecimalFormat
import java.text.DecimalFormatSymbols
import java.util.Locale

object PriceFormatter {
    fun format(price: String?, asset: String?): String {
        if (price.isNullOrBlank()) return ""

        if (price.contains("|") || price.contains("\n")) {
            val separator = if (price.contains("|")) "|" else "\n"
            return price.split(separator)
                .filter { it.isNotBlank() }
                .joinToString(separator) { formatSingle(it.trim(), asset) }
        }

        return formatSingle(price, asset)
    }

    private fun formatSingle(price: String, asset: String?): String {
        val priceDouble = price.toDoubleOrNull() ?: return price

        val assetUpper = asset?.uppercase() ?: ""

        val decimalPlaces = when {
            assetUpper.contains("XAU") || assetUpper.contains("GOLD") -> 2
            assetUpper.contains("JPY") -> 3
            assetUpper.contains("BTC") || assetUpper.contains("ETH") -> 2
            assetUpper.contains("US30") || assetUpper.contains("NAS100") || assetUpper.contains("GER40") -> 2
            assetUpper.length == 6 -> 5
            else -> 2
        }

        return try {
            val symbols = DecimalFormatSymbols(Locale.US)
            symbols.groupingSeparator = ' '

            val pattern = buildString {
                append("#,##0.")
                repeat(decimalPlaces) { append("0") }
            }

            DecimalFormat(pattern, symbols).format(priceDouble)
        } catch (e: Exception) {
            price
        }
    }
}
