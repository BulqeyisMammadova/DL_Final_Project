package com.homesound.app

import android.Manifest
import android.annotation.SuppressLint
import android.app.NotificationChannel
import android.app.NotificationManager
import android.content.pm.PackageManager
import android.os.Build
import android.os.Bundle
import android.widget.Button
import android.widget.TextView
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
    private val handledEventIds = mutableSetOf<String>()
    private val historyLines = mutableListOf<String>()

    // label -> bildiriş mətni (other üçün bildiriş yoxdur)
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

        createNotificationChannel()
        requestNotificationPermissionIfNeeded()

        findViewById<Button>(R.id.btnOther).setOnClickListener { fireMockEvent("other", 0) }
        findViewById<Button>(R.id.btnKnock).setOnClickListener { fireMockEvent("door_knock", 1) }
        findViewById<Button>(R.id.btnDoorbell).setOnClickListener { fireMockEvent("doorbell", 2) }
        findViewById<Button>(R.id.btnAlarm).setOnClickListener { fireMockEvent("alarm", 3) }
        findViewById<Button>(R.id.btnBaby).setOnClickListener { fireMockEvent("baby_cry", 4) }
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

    // Sonradan MQTT-dən gələn hadisə də bu funksiyaya veriləcək
    private fun fireMockEvent(label: String, labelId: Int) {
        val event = HomeSoundEvent(
            eventId = "demo-%04d".format(eventCounter++),
            label = label,
            labelId = labelId,
            score = 0.90
        )
        handleEvent(event)
    }

    @SuppressLint("MissingPermission")
    private fun handleEvent(event: HomeSoundEvent) {
        // Hər event_id üçün yalnız bir bildiriş
        if (!handledEventIds.add(event.eventId)) return

        val time = SimpleDateFormat("HH:mm:ss", Locale.getDefault()).format(Date())
        val text = labelTexts[event.label]

        val statusView = findViewById<TextView>(R.id.statusText)
        val historyView = findViewById<TextView>(R.id.historyText)

        if (text == null) {
            // other: bildiriş və vibrasiya yoxdur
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
    }
}