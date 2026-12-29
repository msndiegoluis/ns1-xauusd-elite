package com.ns1.xauusdsignal

import android.os.Bundle
import android.widget.Toast
import androidx.activity.enableEdgeToEdge
import androidx.appcompat.app.AppCompatActivity
import androidx.core.view.ViewCompat
import androidx.core.view.WindowInsetsCompat
import com.ns1.xauusdsignal.databinding.ActivityImFeelingLuckyBinding

class ImFeelingLuckyActivity : AppCompatActivity() {

    private lateinit var binding: ActivityImFeelingLuckyBinding

    override fun onCreate(savedInstanceState: Bundle?) {
        enableEdgeToEdge()
        super.onCreate(savedInstanceState)
        binding = ActivityImFeelingLuckyBinding.inflate(layoutInflater)
        setContentView(binding.root)

        ViewCompat.setOnApplyWindowInsetsListener(binding.main) { v, insets ->
            val systemBars = insets.getInsets(WindowInsetsCompat.Type.systemBars())
            v.setPadding(systemBars.left, systemBars.top, systemBars.right, systemBars.bottom)
            insets
        }

        setSupportActionBar(binding.toolbar)
        supportActionBar?.setDisplayHomeAsUpEnabled(true)
        supportActionBar?.title = getString(R.string.premium_signal_title)

        binding.progressBar.visibility = android.view.View.GONE
        binding.tvStatus.text = getString(R.string.premium_signal_title)
        binding.tvDescription.text = getString(R.string.premium_unlocked_message)

        Toast.makeText(this, getString(R.string.premium_unlocked_message), Toast.LENGTH_LONG).show()
    }

    override fun onSupportNavigateUp(): Boolean {
        onBackPressedDispatcher.onBackPressed()
        return true
    }
}
