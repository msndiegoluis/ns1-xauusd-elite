package com.ns1.xauusdsignal

import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.content.Context
import android.content.Intent
import android.media.RingtoneManager
import android.os.Build
import androidx.core.app.NotificationCompat
import androidx.core.content.ContextCompat
import com.google.firebase.messaging.FirebaseMessagingService
import com.google.firebase.messaging.RemoteMessage
import android.util.Log
import com.ns1.xauusdsignal.data.Signal
import com.ns1.xauusdsignal.data.SignalDatabase
import com.ns1.xauusdsignal.utils.PriceFormatter
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import org.json.JSONObject

class MyFirebaseMessagingService : FirebaseMessagingService() {

    private val TAG = "MyFirebaseMsgService"
    private val CHANNEL_ID = "fcm_default_channel"
    private val GROUP_KEY_SIGNALS = "com.ns1.xauusdsignal.SIGNALS"

    override fun onMessageReceived(remoteMessage: RemoteMessage) {
        Log.d(TAG, "---------- MESSAGE RECEIVED ----------")

        val data = remoteMessage.data
        if (data.isNotEmpty()) {
            val type = data["type"]
            val payloadStr = data["payload"]

            if (type == null || payloadStr == null) return

            try {
                val payload = JSONObject(payloadStr)
                when (type) {
                    "signal_open" -> handleSignalOpen(payload)
                    "signal_close" -> handleSignalClose(payload)
                    "message", "custom_message" -> handleCustomMessage(payload)
                    else -> Log.w(TAG, "Unknown message type: $type")
                }
            } catch (e: Exception) {
                Log.e(TAG, "Error parsing payload JSON", e)
            }
        }
    }

    override fun onNewToken(token: String) {
        Log.d(TAG, "Refreshed token: $token")
    }

    private fun handleSignalOpen(payload: JSONObject) {
        val timestamp = payload.optString("timestamp")
        val signalId = payload.optString("signal_id")
        val scoreVal = if (payload.has("score") && !payload.isNull("score")) payload.optInt("score") else null
        val authorVal = if (payload.has("author") && !payload.isNull("author")) payload.optString("author") else null
        val signal = Signal(
            itemType = "SIGNAL",
            timestamp = timestamp,
            signalId = signalId,
            asset = payload.optString("asset"),
            action = payload.optString("action"),
            entryPrice = payload.optString("entry_price"),
            takeProfit = payload.optString("take_profit"),
            stopLoss = payload.optString("stop_loss"),
            score = scoreVal,
            author = authorVal,
            result = null,
            profitPips = null,
            profitUsd = null,
            profitPercent = null,
            closedTarget = null,
            closeTimestamp = null
        )

        CoroutineScope(Dispatchers.IO).launch {
            SignalDatabase.getDatabase(applicationContext).signalDao().insertAndTrim(signal)
        }

        val rawEntry = payload.optString("entry_price")
        val formattedEntry = PriceFormatter.format(rawEntry, signal.asset)

        val scoreText = if (scoreVal != null) " [Score: $scoreVal%]" else ""
        val title = "🚨 NEW SIGNAL: ${signal.asset} ${signal.action}$scoreText"
        val body = "Entry: $formattedEntry | TP: ${signal.takeProfit} | SL: ${signal.stopLoss}"
        sendNotification(title, body, signalId)
    }

    private fun handleSignalClose(payload: JSONObject) {
        val signalId = payload.optString("signal_id")
        val result = payload.optString("result")
        val profitPips = payload.optString("profit_pips")
        val profitUsd = payload.optString("profit_usd")
        val profitPercent = payload.optString("profit_percent")
        val newTarget = payload.optString("closed_target")
        val closeTimestamp = if (payload.has("close_timestamp")) {
            payload.optString("close_timestamp")
        } else {
            payload.optString("timestamp")
        }

        CoroutineScope(Dispatchers.IO).launch {
            val dao = SignalDatabase.getDatabase(applicationContext).signalDao()
            val existing = dao.getSignalById(signalId)
            val currentTarget = existing?.closedTarget
            val mergedTarget = if (!currentTarget.isNullOrBlank()) {
                if (newTarget.isNotBlank() && !currentTarget.contains(newTarget)) {
                    "$currentTarget, $newTarget"
                } else currentTarget
            } else newTarget

            dao.updateSignalResult(
                signalId = signalId,
                result = result,
                profitPips = profitPips,
                profitUsd = profitUsd,
                profitPercent = profitPercent,
                closedTarget = mergedTarget,
                closeTimestamp = closeTimestamp
            )
        }

        val title = "🏁 SIGNAL CLOSED: $signalId"
        val body = "Result: $result | P/L: $profitPips pts ($profitPercent)"
        sendNotification(title, body, signalId)
    }

    private fun handleCustomMessage(payload: JSONObject) {
        val timestamp = payload.optString("timestamp")
        val message = payload.optString("message")

        val signalItem = Signal(
            itemType = "MESSAGE",
            timestamp = timestamp,
            message = message
        )

        CoroutineScope(Dispatchers.IO).launch {
            SignalDatabase.getDatabase(applicationContext).signalDao().insertAndTrim(signalItem)
        }

        val title = "📢 Announcement"
        sendNotification(title, message, null)
    }

    private fun sendNotification(title: String, body: String, signalId: String?) {
        val notificationManager = getSystemService(Context.NOTIFICATION_SERVICE) as NotificationManager

        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
            val channel = NotificationChannel(
                CHANNEL_ID,
                "Trading Signals",
                NotificationManager.IMPORTANCE_HIGH
            ).apply {
                description = "Notifications for new trading signals and updates"
                enableVibration(true)
                vibrationPattern = longArrayOf(0, 250, 250, 250)
            }
            notificationManager.createNotificationChannel(channel)
        }

        val intent = Intent(this, MainActivity::class.java).apply {
            flags = Intent.FLAG_ACTIVITY_CLEAR_TOP or Intent.FLAG_ACTIVITY_SINGLE_TOP
            putExtra("from_notification", true)
            if (!signalId.isNullOrBlank()) {
                putExtra("signal_id", signalId)
            }
        }
        val pendingIntent = PendingIntent.getActivity(
            this,
            System.currentTimeMillis().toInt(),
            intent,
            PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE
        )

        val defaultSoundUri = RingtoneManager.getDefaultUri(RingtoneManager.TYPE_NOTIFICATION)
        val notificationBuilder = NotificationCompat.Builder(this, CHANNEL_ID)
            .setSmallIcon(R.drawable.ic_notification_small)
            .setColor(ContextCompat.getColor(this, R.color.signal_primary))
            .setContentTitle(title)
            .setContentText(body)
            .setAutoCancel(true)
            .setSound(defaultSoundUri)
            .setVibrate(longArrayOf(0, 250, 250, 250))
            .setPriority(NotificationCompat.PRIORITY_HIGH)
            .setGroup(GROUP_KEY_SIGNALS)
            .setContentIntent(pendingIntent)

        val notificationId = (System.currentTimeMillis() % 100000).toInt()
        notificationManager.notify(notificationId, notificationBuilder.build())
    }
}
