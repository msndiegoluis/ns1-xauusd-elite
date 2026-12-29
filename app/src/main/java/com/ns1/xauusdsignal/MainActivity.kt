package com.ns1.xauusdsignal

import android.Manifest
import android.content.Intent
import android.content.pm.PackageManager
import android.os.Build
import android.os.Bundle
import android.util.Log
import android.view.LayoutInflater
import android.view.Menu
import android.view.MenuItem
import android.view.View
import android.widget.LinearLayout
import android.widget.RadioButton
import android.widget.TextView
import com.google.android.material.button.MaterialButton
import androidx.activity.enableEdgeToEdge
import androidx.activity.result.contract.ActivityResultContracts
import androidx.appcompat.app.AlertDialog
import androidx.appcompat.app.AppCompatActivity
import androidx.appcompat.app.AppCompatDelegate
import androidx.appcompat.widget.PopupMenu
import androidx.core.content.ContextCompat
import androidx.core.net.toUri
import androidx.core.os.LocaleListCompat
import androidx.core.view.ViewCompat
import androidx.core.view.WindowInsetsCompat
import androidx.lifecycle.lifecycleScope
import androidx.recyclerview.widget.LinearLayoutManager
import com.google.android.play.core.appupdate.AppUpdateInfo
import com.google.android.play.core.appupdate.AppUpdateManager
import com.google.android.play.core.appupdate.AppUpdateManagerFactory
import com.google.android.play.core.appupdate.AppUpdateOptions
import com.google.android.play.core.install.model.AppUpdateType
import com.google.android.play.core.install.model.UpdateAvailability
import com.google.firebase.messaging.FirebaseMessaging
import com.ns1.xauusdsignal.data.Signal
import com.ns1.xauusdsignal.data.SignalDatabase
import com.ns1.xauusdsignal.databinding.ActivityMainBinding
import com.ns1.xauusdsignal.utils.AdManager
import com.ns1.xauusdsignal.utils.AppRatingManager
import com.ns1.xauusdsignal.utils.PriceFetcher
import com.ns1.xauusdsignal.utils.PriceFormatter
import com.ns1.xauusdsignal.utils.RateHelper
import kotlinx.coroutines.Job
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.collectLatest
import kotlinx.coroutines.launch

class MainActivity : AppCompatActivity() {

    private val tag = "MainActivity"
    private lateinit var binding: ActivityMainBinding
    private lateinit var signalAdapter: SignalAdapter
    private val signalDao by lazy { SignalDatabase.getDatabase(this).signalDao() }
    private var goldPriceJob: Job? = null
    private var pendingNotificationAd = false
    private var pendingSignalId: String? = null
    private lateinit var appUpdateManager: AppUpdateManager
    private val updateLauncher = registerForActivityResult(
        ActivityResultContracts.StartIntentSenderForResult()
    ) { result ->
        if (result.resultCode != RESULT_OK) {
            Log.w(tag, "In-app update flow cancelled or failed. resultCode=${result.resultCode}")
        }
    }

    private val requestPermissionLauncher = registerForActivityResult(
        ActivityResultContracts.RequestPermission(),
    ) { isGranted: Boolean ->
        if (isGranted) {
            Log.d(tag, "POST_NOTIFICATIONS permission granted")
        } else {
            Log.w(tag, "POST_NOTIFICATIONS permission denied")
        }
    }

    override fun onCreate(savedInstanceState: Bundle?) {
        enableEdgeToEdge()
        super.onCreate(savedInstanceState)
        binding = ActivityMainBinding.inflate(layoutInflater)
        setContentView(binding.root)
        appUpdateManager = AppUpdateManagerFactory.create(this)

        ViewCompat.setOnApplyWindowInsetsListener(binding.main) { v, insets ->
            val systemBars = insets.getInsets(WindowInsetsCompat.Type.systemBars())
            v.setPadding(systemBars.left, systemBars.top, systemBars.right, systemBars.bottom)
            insets
        }

        setSupportActionBar(binding.toolbar)
        supportActionBar?.setDisplayHomeAsUpEnabled(true)

        setupRecyclerView()
        observeItems()
        setupFirebase()
        askNotificationPermission()
        RateHelper.appLaunched(this)
        checkForAppUpdates()
        handleIntent(intent)

        AdManager.initialize(this) {
            setupBannerAd()
            if (pendingNotificationAd) {
                pendingNotificationAd = false
                AdManager.showNotificationInterstitial(this) {
                    pendingSignalId?.let { scrollToSignal(it) }
                    pendingSignalId = null
                }
            }
        }
    }

    private fun checkForAppUpdates() {
        appUpdateManager.appUpdateInfo.addOnSuccessListener { appUpdateInfo ->
            startImmediateUpdateIfNeeded(appUpdateInfo)
        }.addOnFailureListener { e ->
            Log.w(tag, "Failed to check for app updates: ${e.message}")
        }
    }

    private fun startImmediateUpdateIfNeeded(appUpdateInfo: AppUpdateInfo) {
        val availability = appUpdateInfo.updateAvailability()
        val shouldUpdate = availability == UpdateAvailability.UPDATE_AVAILABLE ||
                availability == UpdateAvailability.DEVELOPER_TRIGGERED_UPDATE_IN_PROGRESS
        if (shouldUpdate && appUpdateInfo.isUpdateTypeAllowed(AppUpdateType.IMMEDIATE)) {
            try {
                appUpdateManager.startUpdateFlowForResult(
                    appUpdateInfo,
                    updateLauncher,
                    AppUpdateOptions.newBuilder(AppUpdateType.IMMEDIATE).build()
                )
            } catch (e: Exception) {
                Log.e(tag, "Failed to start update flow: ${e.message}")
            }
        }
    }

    override fun onResume() {
        super.onResume()
        // Retoma o fluxo de atualização obrigatória caso o usuário tenha saído do app durante o update
        appUpdateManager.appUpdateInfo.addOnSuccessListener { appUpdateInfo ->
            if (appUpdateInfo.updateAvailability() == UpdateAvailability.DEVELOPER_TRIGGERED_UPDATE_IN_PROGRESS) {
                startImmediateUpdateIfNeeded(appUpdateInfo)
            }
        }
    }

    private fun setupBannerAd() {
        // Banners are displayed between prices on waiting screen and between signals in RecyclerView
    }

    override fun onNewIntent(intent: Intent) {
        super.onNewIntent(intent)
        setIntent(intent)
        handleIntent(intent)
    }

    private fun handleIntent(intent: Intent) {
        val isFromNotification = intent.getBooleanExtra("from_notification", false)
                || intent.hasExtra("google.message_id")
                || intent.hasExtra("gcm.message_id")
        val signalId = intent.getStringExtra("signal_id")

        if (isFromNotification) {
            intent.removeExtra("from_notification")
            intent.removeExtra("google.message_id")
            intent.removeExtra("gcm.message_id")

            if (AdManager.isInitialized) {
                // Anúncio de abertura de app primeiro; se não estiver pronto, interstitial
                val finishAction = {
                    if (!signalId.isNullOrBlank()) {
                        scrollToSignal(signalId)
                    }
                }
                if (AdManager.hasAppOpenAd()) {
                    AdManager.showAppOpenIfAvailable(this, finishAction)
                } else {
                    AdManager.showNotificationInterstitial(this, finishAction)
                }
            } else {
                pendingNotificationAd = true
                pendingSignalId = signalId
            }
        } else if (!signalId.isNullOrBlank()) {
            scrollToSignal(signalId)
        }
    }

    private fun scrollToSignal(signalId: String) {
        lifecycleScope.launch {
            delay(400)
            val currentList = signalAdapter.currentList
            val index = currentList.indexOfFirst { it.signalId == signalId || it.id.toString() == signalId }
            if (index != -1) {
                binding.recyclerSignals.smoothScrollToPosition(index)
            }
        }
    }

    private fun askNotificationPermission() {
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU) {
            if (ContextCompat.checkSelfPermission(this, Manifest.permission.POST_NOTIFICATIONS) ==
                PackageManager.PERMISSION_GRANTED
            ) {
                // Permission is already granted
            } else {
                requestPermissionLauncher.launch(Manifest.permission.POST_NOTIFICATIONS)
            }
        }
    }

    override fun onCreateOptionsMenu(menu: Menu): Boolean {
        menuInflater.inflate(R.menu.main_menu, menu)
        return true
    }

    override fun onOptionsItemSelected(item: MenuItem): Boolean {
        return when (item.itemId) {
            android.R.id.home -> {
                val anchorView = findViewById<View>(R.id.toolbar)
                val popupMenu = PopupMenu(this, anchorView)
                popupMenu.menuInflater.inflate(R.menu.nav_drawer_menu, popupMenu.menu)

                // Forçar exibição de ícones usando reflexão
                try {
                    val fields = popupMenu.javaClass.declaredFields
                    for (field in fields) {
                        if ("mPopup" == field.name) {
                            field.isAccessible = true
                            val menuHelper = field.get(popupMenu)
                            val classPopupHelper = Class.forName(menuHelper.javaClass.name)
                            val setForceIcons = classPopupHelper.getMethod("setForceShowIcon", Boolean::class.javaPrimitiveType)
                            setForceIcons.invoke(menuHelper, true)
                            break
                        }
                    }
                } catch (e: Exception) {
                    Log.e(tag, "Erro ao forçar ícones no menu", e)
                }

                popupMenu.setOnMenuItemClickListener { menuItem ->
                    onOptionsItemSelected(menuItem)
                }
                popupMenu.show()
                true
            }
            R.id.action_tutorial -> {
                showTutorialDialog()
                true
            }
            R.id.action_clear -> {
                lifecycleScope.launch {
                    signalDao.clearAll()
                }
                true
            }
            R.id.action_share -> {
                val storeLink = "https://play.google.com/store/apps/details?id=${packageName}"
                val shareText = getString(R.string.share_app_text, storeLink)
                val shareIntent = Intent(Intent.ACTION_SEND).apply {
                    type = "text/plain"
                    putExtra(Intent.EXTRA_TEXT, shareText)
                }
                startActivity(Intent.createChooser(shareIntent, getString(R.string.share_app_title)))
                true
            }
            R.id.action_rate -> {
                AppRatingManager.launchPlayStore(this)
                true
            }
            R.id.action_language -> {
                showLanguageSelectionDialog()
                true
            }
            R.id.action_support -> {
                AdManager.showRewarded(this) {
                    // Rewarded successfully
                }
                true
            }
            else -> super.onOptionsItemSelected(item)
        }
    }

    private fun showTutorialDialog() {
        val dialogView = LayoutInflater.from(this).inflate(R.layout.dialog_tutorial, null)
        val dialog = AlertDialog.Builder(this)
            .setView(dialogView)
            .setCancelable(true)
            .create()

        dialog.window?.setBackgroundDrawableResource(android.R.color.transparent)
        dialogView.findViewById<View>(R.id.btn_tutorial_ok).setOnClickListener {
            dialog.dismiss()
        }
        dialog.show()
    }

    private fun showLanguageSelectionDialog() {
        val languages = arrayOf(
            getString(R.string.language_english),
            getString(R.string.language_portuguese)
        )
        val languageCodes = arrayOf("en", "pt")
        val flagCodes = arrayOf("EN", "PT")

        val currentAppLocale = AppCompatDelegate.getApplicationLocales().toLanguageTags()
        val currentLanguageIndex = languageCodes.indexOf(currentAppLocale.ifEmpty { "en" }).let { if (it == -1) 0 else it }

        val dialogView = LayoutInflater.from(this).inflate(R.layout.dialog_language, null)
        val container = dialogView.findViewById<LinearLayout>(R.id.language_list_container)

        val dialog = AlertDialog.Builder(this)
            .setView(dialogView)
            .setCancelable(true)
            .create()

        dialog.window?.setBackgroundDrawableResource(android.R.color.transparent)

        languages.forEachIndexed { index, langName ->
            val rowView = LayoutInflater.from(this).inflate(R.layout.item_language, container, false)
            val tvName = rowView.findViewById<TextView>(R.id.tv_language_name)
            val tvFlag = rowView.findViewById<TextView>(R.id.tv_flag_code)
            val radioButton = rowView.findViewById<RadioButton>(R.id.radio_language)
            val rowLayout = rowView.findViewById<LinearLayout>(R.id.row_language)

            tvName.text = langName
            tvFlag.text = flagCodes[index]

            val isSelected = (index == currentLanguageIndex)
            radioButton.isChecked = isSelected
            rowLayout.setBackgroundResource(
                if (isSelected) R.drawable.bg_language_item_selected
                else R.drawable.bg_language_item_unselected
            )

            rowLayout.setOnClickListener {
                val selectedLanguageCode = languageCodes[index]
                val newLocale = LocaleListCompat.forLanguageTags(selectedLanguageCode)
                AppCompatDelegate.setApplicationLocales(newLocale)
                dialog.dismiss()
                recreate()
            }

            container.addView(rowView)
        }

        dialogView.findViewById<MaterialButton>(R.id.btn_cancel_language).setOnClickListener {
            dialog.dismiss()
        }

        dialog.show()
    }

    private fun setupRecyclerView() {
        signalAdapter = SignalAdapter()
        binding.recyclerSignals.apply {
            layoutManager = LinearLayoutManager(this@MainActivity)
            adapter = signalAdapter
        }
    }

    private fun observeItems() {
        lifecycleScope.launch {
            signalDao.getAllItems().collectLatest { items ->
                if (items.isEmpty()) {
                    binding.recyclerSignals.visibility = View.GONE
                    binding.layoutWaiting.visibility = View.VISIBLE
                    signalAdapter.submitSignals(emptyList())
                    startGoldPriceUpdates()
                } else {
                    stopGoldPriceUpdates()
                    binding.recyclerSignals.visibility = View.VISIBLE
                    binding.layoutWaiting.visibility = View.GONE

                    signalAdapter.submitSignals(items)
                }
            }
        }
    }

    private fun startGoldPriceUpdates() {
        if (goldPriceJob != null && goldPriceJob?.isActive == true) return

        goldPriceJob = lifecycleScope.launch {
            while (true) {
                binding.priceProgress.visibility = View.VISIBLE
                val prices = PriceFetcher.fetchPrices()
                binding.priceProgress.visibility = View.GONE

                if (prices.isNotEmpty()) {
                    binding.pricesListContainer.removeAllViews()
                    prices.forEachIndexed { index, price ->
                        val cardView = layoutInflater.inflate(R.layout.price_card_item, binding.pricesListContainer, false)

                        val nameTv = cardView.findViewById<android.widget.TextView>(R.id.asset_name)
                        val bidTv = cardView.findViewById<android.widget.TextView>(R.id.bid_price)
                        val askTv = cardView.findViewById<android.widget.TextView>(R.id.ask_price)
                        val highTv = cardView.findViewById<android.widget.TextView>(R.id.high_price)
                        val lowTv = cardView.findViewById<android.widget.TextView>(R.id.low_price)

                        val assetName = if (price.code.contains("XAU", ignoreCase = true) || price.name.contains("Ouro", ignoreCase = true) || price.name.contains("Gold", ignoreCase = true)) {
                            getString(R.string.price_xau_name)
                        } else {
                            getString(R.string.price_btc_name)
                        }

                        nameTv.text = assetName
                        bidTv.text = PriceFormatter.format(price.bid, price.code)
                        askTv.text = PriceFormatter.format(price.ask, price.code)
                        highTv.text = getString(R.string.price_high, PriceFormatter.format(price.high, price.code))
                        lowTv.text = getString(R.string.price_low, PriceFormatter.format(price.low, price.code))

                        binding.pricesListContainer.addView(cardView)

                        // Inserir anúncio em banner exatamente no meio (após o primeiro item / XAUUSD)
                        if (index == 0 && AdManager.ADS_ENABLED) {
                            val adContainer = android.widget.FrameLayout(this@MainActivity).apply {
                                layoutParams = android.widget.LinearLayout.LayoutParams(
                                    android.widget.LinearLayout.LayoutParams.MATCH_PARENT,
                                    android.widget.LinearLayout.LayoutParams.WRAP_CONTENT
                                ).apply {
                                    setMargins(0, 16.dpToPx(), 0, 16.dpToPx())
                                }
                            }
                            binding.pricesListContainer.addView(adContainer)
                            AdManager.loadBanner(adContainer)
                        }
                    }
                }
                delay(60000)
            }
        }
    }

    private fun Int.dpToPx(): Int = (this * resources.displayMetrics.density).toInt()

    private fun stopGoldPriceUpdates() {
        goldPriceJob?.cancel()
        goldPriceJob = null
        binding.pricesListContainer.removeAllViews()
        binding.priceProgress.visibility = View.GONE
    }

    private fun setupFirebase() {
        FirebaseMessaging.getInstance().token.addOnCompleteListener { task ->
            if (!task.isSuccessful) {
                Log.w(tag, "Fetching FCM registration token failed", task.exception)
                return@addOnCompleteListener
            }
            val token = task.result
            Log.d(tag, getString(R.string.fcm_token_log, token))
        }

        FirebaseMessaging.getInstance().subscribeToTopic("signals")
            .addOnCompleteListener { task ->
                val msg = if (task.isSuccessful) getString(R.string.subscribed_topic_success) else getString(R.string.subscribed_topic_fail)
                Log.d(tag, msg)
            }
    }

    override fun onTrimMemory(level: Int) {
        super.onTrimMemory(level)
        when (level) {
            TRIM_MEMORY_RUNNING_MODERATE,
            TRIM_MEMORY_RUNNING_LOW,
            TRIM_MEMORY_RUNNING_CRITICAL -> {
                Log.d(tag, "System is under memory pressure. Trimming resources. Level: $level")
            }
            TRIM_MEMORY_UI_HIDDEN -> {
                Log.d(tag, "App went to background. Releasing UI resources.")
            }
            else -> {
                Log.d(tag, "High memory pressure. Level: $level")
            }
        }
    }
}
