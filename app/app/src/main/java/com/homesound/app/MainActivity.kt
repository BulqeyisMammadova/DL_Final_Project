package com.homesound.app

import android.content.Intent
import android.provider.Settings
import android.Manifest
import android.annotation.SuppressLint
import android.app.NotificationChannel
import android.app.NotificationManager
import android.content.pm.PackageManager
import android.os.Build
import android.os.Bundle
import android.widget.Button
import android.view.View
import android.widget.TextView
import android.widget.Toast
import androidx.activity.enableEdgeToEdge
import androidx.appcompat.app.AppCompatActivity
import androidx.core.app.ActivityCompat
import androidx.core.app.NotificationCompat
import androidx.core.app.NotificationManagerCompat
import androidx.core.content.ContextCompat
import androidx.core.view.ViewCompat
import androidx.core.view.WindowInsetsCompat
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale

data class HomeSoundEvent(
    val eventId: String,
    val label: String,
    val labelId: Int,
    val score: Double
)

class MainActivity : AppCompatActivity() {

    private val channelId = "homesound_events"
    private var eventCounter = 1
    private var notificationCounter = 1
    private val handledEventIds = mutableSetOf<String>()   // əlavə olunma sırasını saxlayır
    private val historyLines = mutableListOf<String>()
    private var lastEvent: HomeSoundEvent? = null           // YENİ: uzun basış üçün

    // YENİ: saxlanan id-lərin maksimum sayı (siyahı sonsuz böyüməsin)
    private val maxStoredIds = 200
    private val prefs by lazy { getSharedPreferences("homesound_state", MODE_PRIVATE) }

    private val labelTexts = mapOf(
        "door_knock" to "Qapı döyülür",
        "doorbell" to "Qapı zəngi",
        "alarm" to "Alarm səsi",
        "baby_cry" to "Uşaq ağlaması"
    )

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        enableEdgeToEdge()
        setContentView(R.layout.activity_main)
        ViewCompat.setOnApplyWindowInsetsListener(findViewById(R.id.main)) { v, insets ->
            val systemBars = insets.getInsets(WindowInsetsCompat.Type.systemBars())
            v.setPadding(systemBars.left, systemBars.top, systemBars.right, systemBars.bottom)
            insets
        }

        loadState()   // YENİ
        createNotificationChannel()
        requestNotificationPermissionIfNeeded()

        bindButton(R.id.btnOther, "other", 0)
        bindButton(R.id.btnKnock, "door_knock", 1)
        bindButton(R.id.btnDoorbell, "doorbell", 2)
        bindButton(R.id.btnAlarm, "alarm", 3)
        bindButton(R.id.btnBaby, "baby_cry", 4)
        findViewById<TextView>(R.id.connectionText).text =
            "Bağlantı: mock rejim (MQTT hələ qoşulmayıb)"
        findViewById<Button>(R.id.btnSettings).setOnClickListener {
            startActivity(
                Intent(Settings.ACTION_APP_NOTIFICATION_SETTINGS)
                    .putExtra(Settings.EXTRA_APP_PACKAGE, packageName)
            )
        }
    }

    // YENİ: qısa basış = yeni hadisə, uzun basış = son hadisənin eyni event_id ilə təkrarı
    private fun bindButton(viewId: Int, label: String, labelId: Int) {
        val button = findViewById<View>(viewId)
        button.setOnClickListener { fireMockEvent(label, labelId) }
        button.setOnLongClickListener {
            val last = lastEvent
            if (last == null) {
                Toast.makeText(this, "Hələ hadisə yoxdur", Toast.LENGTH_SHORT).show()
            } else if (!handleEvent(last)) {
                Toast.makeText(
                    this, "Təkrar event_id (${last.eventId}): bildiriş yaradılmadı",
                    Toast.LENGTH_SHORT
                ).show()
            }
            true
        }
    }

    // YENİ: saxlanmış id-ləri və sayğacı oxu
    private fun loadState() {
        eventCounter = prefs.getInt("event_counter", 1)
        prefs.getString("handled_ids", "")
            .orEmpty()
            .split("\n")
            .filter { it.isNotBlank() }
            .forEach { handledEventIds.add(it) }
    }

    // YENİ: id-ləri və sayğacı yaz (yalnız son maxStoredIds qədəri)
    private fun saveState() {
        val recent = handledEventIds.toList().takeLast(maxStoredIds)
        prefs.edit()
            .putString("handled_ids", recent.joinToString("\n"))
            .putInt("event_counter", eventCounter)
            .apply()
    }

    private fun requestNotificationPermissionIfNeeded() {
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU &&
            ContextCompat.checkSelfPermission(this, Manifest.permission.POST_NOTIFICATIONS)
            != PackageManager.PERMISSION_GRANTED
        ) {
            ActivityCompat.requestPermissions(
                this, arrayOf(Manifest.permission.POST_NOTIFICATIONS), 100
            )
        }
    }

    private fun createNotificationChannel() {
        val channel = NotificationChannel(
            channelId,
            "HomeSound hadisələri",
            NotificationManager.IMPORTANCE_HIGH
        ).apply {
            description = "Evdəki hədəf səslər barədə bildirişlər"
            enableVibration(true)
            vibrationPattern = longArrayOf(0, 400, 200, 400)
        }
        getSystemService(NotificationManager::class.java).createNotificationChannel(channel)
    }

    // Sonradan MQTT-dən gələn hadisə də handleEvent-ə veriləcək
    private fun fireMockEvent(label: String, labelId: Int) {
        val event = HomeSoundEvent(
            eventId = "mock-%04d".format(eventCounter++),
            label = label,
            labelId = labelId,
            score = 0.90
        )
        lastEvent = event
        handleEvent(event)
    }

    // DƏYİŞDİ: Boolean qaytarır. true = işlənib, false = təkrar event_id idi
    @SuppressLint("MissingPermission")
    private fun handleEvent(event: HomeSoundEvent): Boolean {
        if (!handledEventIds.add(event.eventId)) return false
        saveState()

        val time = SimpleDateFormat("HH:mm:ss", Locale.getDefault()).format(Date())
        val text = labelTexts[event.label]

        val statusView = findViewById<TextView>(R.id.statusText)
        val historyView = findViewById<TextView>(R.id.historyText)

        if (text == null) {
            statusView.text = "Hədəf olmayan səs"
            historyLines.add(0, "$time  ${event.eventId}  other  (bildiriş yoxdur)")
        } else {
            statusView.text = text
            historyLines.add(0, "$time  ${event.eventId}  ${event.label}  $text")

            val notification = NotificationCompat.Builder(this, channelId)
                .setSmallIcon(android.R.drawable.ic_dialog_info)
                .setContentTitle("HomeSound")
                .setContentText(text)
                .setPriority(NotificationCompat.PRIORITY_HIGH)
                .setCategory(NotificationCompat.CATEGORY_ALARM)
                .setAutoCancel(true)
                .build()
            NotificationManagerCompat.from(this).notify(notificationCounter++, notification)
        }
        historyView.text = historyLines.joinToString("\n")
        return true
    }
}