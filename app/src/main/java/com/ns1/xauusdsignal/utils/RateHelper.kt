package com.ns1.xauusdsignal.utils

import android.app.Activity
import android.content.Context
import android.content.Intent
import android.net.Uri
import com.google.android.play.core.review.ReviewManagerFactory

object RateHelper {

    private const val PREFS_NAME = "rate_prefs"
    private const val KEY_LAUNCH_COUNT = "launch_count"
    private const val LAUNCH_THRESHOLD = 3

    fun appLaunched(context: Context) {
        val prefs = context.getSharedPreferences(PREFS_NAME, Context.MODE_PRIVATE)
        val count = prefs.getInt(KEY_LAUNCH_COUNT, 0) + 1
        prefs.edit().putInt(KEY_LAUNCH_COUNT, count).apply()

        if (count >= LAUNCH_THRESHOLD) {
            launchInAppReview(context)
            prefs.edit().putInt(KEY_LAUNCH_COUNT, 0).apply()
        }
    }

    fun launchInAppReview(context: Context) {
        val manager = ReviewManagerFactory.create(context)
        val request = manager.requestReviewFlow()
        request.addOnCompleteListener { task ->
            if (task.isSuccessful) {
                val reviewInfo = task.result
                if (context is Activity) {
                    val flow = manager.launchReviewFlow(context, reviewInfo)
                    flow.addOnCompleteListener { _ ->
                        // Review flow finished
                    }
                } else {
                    openPlayStoreFallback(context)
                }
            } else {
                openPlayStoreFallback(context)
            }
        }
    }

    private fun openPlayStoreFallback(context: Context) {
        try {
            val intent = Intent(Intent.ACTION_VIEW, Uri.parse("https://play.google.com/store/apps/details?id=${context.packageName}"))
            context.startActivity(intent)
        } catch (e: Exception) {
            e.printStackTrace()
        }
    }
}
