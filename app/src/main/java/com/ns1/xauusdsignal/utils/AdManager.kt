package com.ns1.xauusdsignal.utils

import android.app.Activity
import android.content.Context
import android.util.Log
import android.view.View
import android.view.ViewGroup
import android.widget.Toast
import com.google.android.gms.ads.AdError
import com.google.android.gms.ads.AdListener
import com.google.android.gms.ads.AdRequest
import com.google.android.gms.ads.AdSize
import com.google.android.gms.ads.AdView
import com.google.android.gms.ads.FullScreenContentCallback
import com.google.android.gms.ads.LoadAdError
import com.google.android.gms.ads.MobileAds
import com.google.android.gms.ads.RequestConfiguration
import com.google.android.gms.ads.appopen.AppOpenAd
import com.google.android.gms.ads.interstitial.InterstitialAd
import com.google.android.gms.ads.interstitial.InterstitialAdLoadCallback
import com.google.android.gms.ads.rewarded.RewardedAd
import com.google.android.gms.ads.rewarded.RewardedAdLoadCallback
import com.google.android.ump.ConsentRequestParameters
import com.google.android.ump.UserMessagingPlatform
import java.util.Date

object AdManager {
    private const val TAG = "AdManager"

    // Waterfall Ad Unit IDs (Primary + Fallback rotation)
    // IDs diretos do SDK (Banner2, Intersticial2, etc.) têm prioridade.
    // IDs de mediação terceirizada ficam como fallback (retornam 403 quando chamados direto).
    val BANNER_IDS = listOf(
        "ca-app-pub-3380672599204117/6447678485",  // Banner Elite (novo, 29/12)
        "ca-app-pub-3380672599204117/9237241089",  // Banner2 - SDK direto
        "ca-app-pub-3380672599204117/6429594433"   // Banner - mediação (fallback)
    )
    val INTERSTITIAL_IDS = listOf(
        "ca-app-pub-3380672599204117/1691009978",  // Interstitial Elite (novo, 29/12)
        "ca-app-pub-3380672599204117/6611077747",  // Intersticial2 - SDK direto
        "ca-app-pub-3380672599204117/5982494570",  // Intersticial - SDK direto
        "ca-app-pub-3380672599204117/1177267756"   // Intersticial - mediação (fallback)
    )
    val REWARDED_IDS = listOf(
        "ca-app-pub-3380672599204117/6554179212",  // Premiado Elite (novo, 29/12)
        "ca-app-pub-3380672599204117/1177724607",  // Premiado2 - SDK direto
        "ca-app-pub-3380672599204117/8349180764"   // Premiado - mediação (fallback)
    )
    val REWARDED_INTERSTITIAL_IDS = listOf(
        "ca-app-pub-3380672599204117/9921739587",
        "ca-app-pub-3380672599204117/6294319916"
    )
    val NATIVE_IDS = listOf(
        "ca-app-pub-3380672599204117/8256418328",  // Nativo Elite (novo, 29/12)
        "ca-app-pub-3380672599204117/4462363491",  // Nativo avançado2 - SDK direto
        "ca-app-pub-3380672599204117/5711031837"   // Nativo avançado - mediação (fallback)
    )
    val APP_OPEN_IDS = listOf(
        "ca-app-pub-3380672599204117/3004091642"   // Abertura Elite (novo, 29/12)
    )

    const val AD_UNIT_BANNER = "ca-app-pub-3380672599204117/6447678485"
    const val AD_UNIT_NATIVE = "ca-app-pub-3380672599204117/8256418328"

    // Flag mestre para ativar/desativar anúncios no projeto
    const val ADS_ENABLED = true

    var isInitialized: Boolean = false
        private set

    private var interstitialAd: InterstitialAd? = null
    private var rewardedAd: RewardedAd? = null
    private var appOpenAd: AppOpenAd? = null
    private var appOpenLoadTime: Long = 0

    private var isInterstitialLoading = false
    private var isRewardedLoading = false
    private var isAppOpenLoading = false

    private var lastInterstitialTime: Long = 0
    private const val COOLDOWN_MS = 10 * 60 * 1000L // 10 minutes cooldown

    fun initialize(context: Context, onInitialized: () -> Unit) {
        if (!ADS_ENABLED) {
            Log.d(TAG, "Ads are disabled for this project.")
            onInitialized()
            return
        }

        val consentInformation = UserMessagingPlatform.getConsentInformation(context)
        val params = ConsentRequestParameters.Builder().setTagForUnderAgeOfConsent(false).build()

        consentInformation.requestConsentInfoUpdate(
            context as Activity,
            params,
            {
                UserMessagingPlatform.loadAndShowConsentFormIfRequired(context) { loadAndShowError ->
                    if (loadAndShowError != null) {
                        Log.w(TAG, "UMP consent error: ${loadAndShowError.message}")
                    }
                    if (consentInformation.canRequestAds()) {
                        initMobileAds(context, onInitialized)
                    } else {
                        onInitialized()
                    }
                }
            },
            { requestConsentError ->
                Log.w(TAG, "Consent info update error: ${requestConsentError.message}")
                initMobileAds(context, onInitialized)
            }
        )
    }

    private fun initMobileAds(context: Context, onInitialized: () -> Unit) {
        // Apenas o emulador fica como dispositivo de teste no código.
        // O celular físico do desenvolvedor pode ser cadastrado diretamente no console do AdMob.
        val testDeviceIds = listOf(
            AdRequest.DEVICE_ID_EMULATOR
        )
        val configuration = RequestConfiguration.Builder()
            .setTestDeviceIds(testDeviceIds)
            .build()
        MobileAds.setRequestConfiguration(configuration)

        MobileAds.initialize(context) {
            Log.d(TAG, "MobileAds initialized successfully.")
            isInitialized = true
            preloadInterstitial(context, 0)
            preloadRewarded(context, 0)
            preloadAppOpen(context, 0)
            onInitialized()
        }
    }

    fun loadBanner(container: ViewGroup, index: Int = 0) {
        if (!ADS_ENABLED) {
            container.visibility = View.GONE
            return
        }
        val context = container.context
        val adUnitToTry = when {
            index < BANNER_IDS.size -> BANNER_IDS[index]
            else -> {
                Log.w(TAG, "All banner IDs failed. Hiding container.")
                container.visibility = View.GONE
                return
            }
        }

        val adView = AdView(context).apply {
            adUnitId = adUnitToTry
            setAdSize(AdSize.BANNER)
            layoutParams = ViewGroup.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT,
                ViewGroup.LayoutParams.WRAP_CONTENT
            )
            adListener = object : AdListener() {
                override fun onAdLoaded() {
                    container.removeAllViews()
                    container.visibility = View.VISIBLE
                    container.addView(this@apply)
                    Log.d(TAG, "Banner loaded successfully with $adUnitToTry")
                }

                override fun onAdFailedToLoad(error: LoadAdError) {
                    Log.w(TAG, "Banner failed ($adUnitToTry) code ${error.code}: ${error.message}")
                    loadBanner(container, index + 1)
                }
            }
        }
        adView.loadAd(AdRequest.Builder().build())
    }

    private fun wasLoadTimeLessThanHoursAgo(numHours: Long): Boolean {
        val dateDifference: Long = Date().time - appOpenLoadTime
        val numMilliSecondsPerHour: Long = 3600 * 1000
        return dateDifference < numMilliSecondsPerHour * numHours
    }

    private fun isAppOpenAdAvailable(): Boolean {
        return appOpenAd != null && wasLoadTimeLessThanHoursAgo(4)
    }

    fun preloadAppOpen(context: Context, idIndex: Int) {
        if (!ADS_ENABLED) return
        if (isAppOpenLoading || idIndex >= APP_OPEN_IDS.size) return
        isAppOpenLoading = true
        val adRequest = AdRequest.Builder().build()
        AppOpenAd.load(
            context,
            APP_OPEN_IDS[idIndex],
            adRequest,
            object : AppOpenAd.AppOpenAdLoadCallback() {
                override fun onAdLoaded(ad: AppOpenAd) {
                    appOpenAd = ad
                    appOpenLoadTime = Date().time
                    isAppOpenLoading = false
                    Log.d(TAG, "App Open Ad loaded.")
                }

                override fun onAdFailedToLoad(error: LoadAdError) {
                    isAppOpenLoading = false
                    Log.w(TAG, "App Open Ad failed with ID index $idIndex: ${error.message}")
                    preloadAppOpen(context, idIndex + 1)
                }
            }
        )
    }

    fun hasAppOpenAd(): Boolean = isAppOpenAdAvailable()

    fun showAppOpenIfAvailable(activity: Activity, onAdClosed: () -> Unit = {}) {
        if (!ADS_ENABLED) { onAdClosed(); return }
        if (isAppOpenAdAvailable()) {
            appOpenAd?.show(activity)
            appOpenAd = null
            preloadAppOpen(activity.applicationContext, 0)
            onAdClosed()
        } else {
            preloadAppOpen(activity.applicationContext, 0)
            onAdClosed()
        }
    }

    private fun showAppOpenIfAvailableOriginal(activity: Activity) {
        if (isAppOpenAdAvailable()) {
            appOpenAd?.show(activity)
            appOpenAd = null
            preloadAppOpen(activity, 0)
        } else {
            preloadAppOpen(activity, 0)
        }
    }

    fun preloadInterstitial(context: Context, idIndex: Int) {
        if (!ADS_ENABLED) return
        if (interstitialAd != null || isInterstitialLoading) return
        val adUnitToTry = when {
            idIndex < INTERSTITIAL_IDS.size -> INTERSTITIAL_IDS[idIndex]
            else -> {
                isInterstitialLoading = false
                return
            }
        }

        isInterstitialLoading = true
        val adRequest = AdRequest.Builder().build()
        InterstitialAd.load(
            context,
            adUnitToTry,
            adRequest,
            object : InterstitialAdLoadCallback() {
                override fun onAdLoaded(ad: InterstitialAd) {
                    interstitialAd = ad
                    isInterstitialLoading = false
                    Log.d(TAG, "Interstitial loaded with $adUnitToTry")
                }

                override fun onAdFailedToLoad(error: LoadAdError) {
                    interstitialAd = null
                    isInterstitialLoading = false
                    Log.w(TAG, "Interstitial failed ($adUnitToTry) code ${error.code}: ${error.message}")
                    preloadInterstitial(context, idIndex + 1)
                }
            }
        )
    }

    fun showInterstitial(activity: Activity, force: Boolean = false, onAdClosed: () -> Unit = {}) {
        if (!ADS_ENABLED) {
            onAdClosed()
            return
        }
        val now = System.currentTimeMillis()
        val elapsed = now - lastInterstitialTime

        if (force || elapsed >= COOLDOWN_MS) {
            val ad = interstitialAd
            if (ad != null) {
                lastInterstitialTime = now
                interstitialAd = null
                ad.fullScreenContentCallback = object : FullScreenContentCallback() {
                    override fun onAdDismissedFullScreenContent() {
                        preloadInterstitial(activity.applicationContext, 0)
                        onAdClosed()
                    }

                    override fun onAdFailedToShowFullScreenContent(error: AdError) {
                        preloadInterstitial(activity.applicationContext, 0)
                        onAdClosed()
                    }
                }
                ad.show(activity)
            } else {
                preloadInterstitial(activity.applicationContext, 0)
                onAdClosed()
            }
        } else {
            onAdClosed()
        }
    }

    /**
     * Exibe anúncio intersticial em tela cheia (com botão pular/fechar)
     * sempre que o usuário toca em uma notificação de sinal ou resultado.
     */
    fun showNotificationInterstitial(activity: Activity, onFinished: () -> Unit = {}) {
        if (!ADS_ENABLED) {
            onFinished()
            return
        }
        val ad = interstitialAd
        if (ad != null) {
            interstitialAd = null
            lastInterstitialTime = System.currentTimeMillis()
            ad.fullScreenContentCallback = object : FullScreenContentCallback() {
                override fun onAdDismissedFullScreenContent() {
                    preloadInterstitial(activity.applicationContext, 0)
                    onFinished()
                }

                override fun onAdFailedToShowFullScreenContent(error: AdError) {
                    Log.w(TAG, "Notification interstitial failed to show: ${error.message}")
                    preloadInterstitial(activity.applicationContext, 0)
                    onFinished()
                }
            }
            ad.show(activity)
            return
        }

        // Se ainda não estiver carregado em cache, faz o carregamento rápido waterfall e exibe imediatamente
        loadAndShowNotificationInterstitial(activity, 0, onFinished)
    }

    private fun loadAndShowNotificationInterstitial(activity: Activity, idIndex: Int, onFinished: () -> Unit) {
        val adUnitToTry = when {
            idIndex < INTERSTITIAL_IDS.size -> INTERSTITIAL_IDS[idIndex]
            else -> {
                Log.w(TAG, "All interstitial IDs failed for notification ad.")
                onFinished()
                return
            }
        }

        val adRequest = AdRequest.Builder().build()
        InterstitialAd.load(
            activity,
            adUnitToTry,
            adRequest,
            object : InterstitialAdLoadCallback() {
                override fun onAdLoaded(ad: InterstitialAd) {
                    if (activity.isFinishing || activity.isDestroyed) {
                        interstitialAd = ad
                        return
                    }
                    lastInterstitialTime = System.currentTimeMillis()
                    ad.fullScreenContentCallback = object : FullScreenContentCallback() {
                        override fun onAdDismissedFullScreenContent() {
                            preloadInterstitial(activity.applicationContext, 0)
                            onFinished()
                        }

                        override fun onAdFailedToShowFullScreenContent(error: AdError) {
                            preloadInterstitial(activity.applicationContext, 0)
                            onFinished()
                        }
                    }
                    ad.show(activity)
                }

                override fun onAdFailedToLoad(error: LoadAdError) {
                    Log.w(TAG, "Notification interstitial failed ($adUnitToTry) code ${error.code}: ${error.message}")
                    loadAndShowNotificationInterstitial(activity, idIndex + 1, onFinished)
                }
            }
        )
    }

    fun preloadRewarded(context: Context, idIndex: Int) {
        if (!ADS_ENABLED) return
        if (rewardedAd != null || isRewardedLoading) return
        val adUnitToTry = when {
            idIndex < REWARDED_IDS.size -> REWARDED_IDS[idIndex]
            else -> {
                isRewardedLoading = false
                return
            }
        }

        isRewardedLoading = true
        val adRequest = AdRequest.Builder().build()
        RewardedAd.load(
            context,
            adUnitToTry,
            adRequest,
            object : RewardedAdLoadCallback() {
                override fun onAdLoaded(ad: RewardedAd) {
                    rewardedAd = ad
                    isRewardedLoading = false
                    Log.d(TAG, "Rewarded ad loaded with $adUnitToTry")
                }

                override fun onAdFailedToLoad(error: LoadAdError) {
                    rewardedAd = null
                    isRewardedLoading = false
                    Log.w(TAG, "Rewarded ad failed ($adUnitToTry) code ${error.code}: ${error.message}")
                    preloadRewarded(context, idIndex + 1)
                }
            }
        )
    }

    fun showRewarded(activity: Activity, onRewarded: () -> Unit) {
        if (!ADS_ENABLED) {
            onRewarded()
            return
        }
        if (rewardedAd != null) {
            rewardedAd?.show(activity) { _ ->
                Toast.makeText(activity, "Thank you for supporting us! Reward earned.", Toast.LENGTH_SHORT).show()
                onRewarded()
                preloadRewarded(activity, 0)
            }
        } else {
            Toast.makeText(activity, "Ad is still loading. Please try again in a moment.", Toast.LENGTH_SHORT).show()
            preloadRewarded(activity, 0)
        }
    }
}
