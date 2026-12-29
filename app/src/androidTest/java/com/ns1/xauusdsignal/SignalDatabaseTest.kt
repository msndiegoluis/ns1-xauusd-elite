package com.ns1.xauusdsignal

import android.content.Context
import androidx.room.Room
import androidx.test.core.app.ApplicationProvider
import androidx.test.ext.junit.runners.AndroidJUnit4
import com.ns1.xauusdsignal.data.Signal
import com.ns1.xauusdsignal.data.SignalDao
import com.ns1.xauusdsignal.data.SignalDatabase
import kotlinx.coroutines.flow.first
import kotlinx.coroutines.runBlocking
import org.junit.After
import org.junit.Assert.*
import org.junit.Before
import org.junit.Test
import org.junit.runner.RunWith
import java.io.IOException

@RunWith(AndroidJUnit4::class)
class SignalDatabaseTest {
    private lateinit var db: SignalDatabase
    private lateinit var signalDao: SignalDao

    @Before
    fun createDb() {
        val context = ApplicationProvider.getApplicationContext<Context>()
        db = Room.inMemoryDatabaseBuilder(context, SignalDatabase::class.java).build()
        signalDao = db.signalDao()
    }

    @After
    @Throws(IOException::class)
    fun closeDb() {
        db.close()
    }

    @Test
    @Throws(Exception::class)
    fun writeSignalAndReadInList() = runBlocking {
        val signal = Signal(
            itemType = "SIGNAL",
            timestamp = "2026-11-30T00:00:00Z",
            signalId = "XAUUSD_BUY_12345",
            asset = "XAUUSD",
            action = "BUY",
            entryPrice = "3788.20",
            takeProfit = "3795.00",
            stopLoss = "3775.00",
            score = 95,
            author = "Marcus Vance"
        )
        signalDao.insertAndTrim(signal)
        val signals = signalDao.getAllItems().first()
        assertTrue(signals.isNotEmpty())
        val retrieved = signals[0]
        assertEquals("XAUUSD", retrieved.asset)
        assertEquals(95, retrieved.score)
        assertEquals("Marcus Vance", retrieved.author)
    }
}
