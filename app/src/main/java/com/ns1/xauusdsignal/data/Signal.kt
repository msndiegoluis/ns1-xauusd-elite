package com.ns1.xauusdsignal.data

import androidx.room.Entity
import androidx.room.PrimaryKey

@Entity(tableName = "signals")
data class Signal(
    @PrimaryKey(autoGenerate = true)
    val id: Int = 0,

    // Common fields
    val itemType: String, // "SIGNAL" or "MESSAGE"
    val timestamp: String, // ISO 8601 format, was openTimestamp

    // Message-specific fields
    val message: String? = null,

    // Signal-specific fields
    val signalId: String? = null, // Unique ID from the server
    val asset: String? = null,
    val action: String? = null,
    val entryPrice: String? = null,
    val takeProfit: String? = null,
    val stopLoss: String? = null,
    val score: Int? = null, // Score de 0 a 100 de confiabilidade
    val author: String? = null, // Nome fictício do trader/grupo
    var result: String? = null, // GAIN, LOSS, TP1 ATINGIDO, TP2 ATINGIDO, etc.
    var profitPips: String? = null,
    var profitUsd: String? = null,
    var profitPercent: String? = null,
    var closedTarget: String? = null, // "TP1", "TP2", "TP3", "TP4", "TP5", "SP"
    var closeTimestamp: String? = null // ISO 8601 format
)
