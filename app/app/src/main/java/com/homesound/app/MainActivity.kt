package com.homesound.app

import android.Manifest
import android.annotation.SuppressLint
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.content.Intent
import android.content.pm.PackageManager
import android.os.Build
import android.os.Bundle
import android.provider.Settings
import android.util.Log
import android.view.View
import android.widget.Button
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
import org.json.JSONObject
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale

data class HomeSoundEvent(
    val eventId: String,
    val label: String,
    val labelId: Int,
    val score: Double
) {
    companion object {
        const val CLASS_MAP_VERSION = "5class-v1"

        /**
         * MQTT JSON-dan hadisə yaradır. Format səhvdirsə və ya class_map_version
         * uyğun gəlmirsə null qaytarır (köhnə etiketli hadisə səssiz işləməsin).
         */
        fun fromJson(json: String): HomeSoundEvent? = try {
            val o = JSONObject(json)
            val version = o.optString("class_map_version", CLASS_MAP_VERSION)
            if (version != CLASS_MAP_VERSION) {
                Log.w("HomeSound", "class_map_version uyğun deyil: $version")
                null
            } else {
                HomeSoundEvent(
                    eventId = o.getString("event_id"),
                    label = o.getString("label"),
                    labelId = o.getInt("label_id"),
                    score = o.optDouble("score", 0.0)
                )
            }
        } catch (e: Exception) {
            Log.w("HomeSound", "Yanlış hadisə formatı: $json", e)
            null
        }
    }
}

class MainActivity : AppCompatActivity() {

    private val channelId = "homesound_events"
    private var eventCounter = 1
    private var notificationCounter = 1
    private val handledEventIds = mutableSetOf<String>()   // əlavə olunma sırasını saxlayır
    private val historyLines = mutableListOf<String>()     // ən yenisi başda; yaddaşda saxlanır
    private var lastEvent: HomeSoundEvent? = null          // uzun basış üçün

    private val maxStoredIds = 200
    private val maxHistory = 50
    private val prefs by lazy { getSharedPreferences("homesound_state", MODE_PRIVATE) }

    // MQTT inteqrasiyasında (W4) bağlantı qurulanda setMqttConnected(true) çağırılır
    private var mqttConnected = false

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

        loadState()
        createNotificationChannel()
        requestNotificationPermissionIfNeeded()

        bindButton(R.id.btnOther, "other", 0)
        bindButton(R.id.btnKnock, "door_knock", 1)
        bindButton(R.id.btnDoorbell, "doorbell", 2)
        bindButton(R.id.btnAlarm, "alarm", 3)
        bindButton(R.id.btnBaby, "baby_cry", 4)

        findViewById<Button>(R.id.btnSettings).setOnClickListener { openNotificationSettings() }
        findViewById<View>(R.id.permissionBanner).setOnClickListener { openNotificationSettings() }

        val testSection = findViewById<View>(R.id.testSection)
        val toggle = findViewById<Button>(R.id.btnToggleTest)
        toggle.setOnClickListener {
            val show = testSection.visibility != View.VISIBLE
            testSection.visibility = if (show) View.VISIBLE else View.GONE
            toggle.text = if (show) "Sınaq bölməsini gizlət" else "Sınaq bölməsini aç"
        }

        renderHistory()
        updatePermissionBanner()
        updateConnectionStatus()
        updateIdleStatus()
    }

    override fun onResume() {
        super.onResume()
        updatePermissionBanner()
        updateConnectionStatus()
        if (lastEvent == null) updateIdleStatus()
    }

    override fun onRequestPermissionsResult(
        requestCode: Int,
        permissions: Array<out String>,
        grantResults: IntArray
    ) {
        super.onRequestPermissionsResult(requestCode, permissions, grantResults)
        updatePermissionBanner()
        if (lastEvent == null) updateIdleStatus()
    }

    /**
     * MQTT sinfi (W4) hadisəni buraya verir. İstənilən thread-dən çağırıla bilər.
     * Bildiriş, tarixçə və təkrar event_id qoruması handleEvent-də işləyir.
     */
    fun receiveEvent(event: HomeSoundEvent) {
        runOnUiThread {
            lastEvent = event
            handleEvent(event)
        }
    }

    // MQTT hissəsi bağlantı vəziyyətini bu funksiya ilə bildirir
    fun setMqttConnected(connected: Boolean) {
        runOnUiThread {
            mqttConnected = connected
            updateConnectionStatus()
            if (lastEvent == null) updateIdleStatus()
        }
    }

    private fun notificationsAllowed(): Boolean =
        NotificationManagerCompat.from(this).areNotificationsEnabled()

    private fun updatePermissionBanner() {
        findViewById<View>(R.id.permissionBanner).visibility =
            if (notificationsAllowed()) View.GONE else View.VISIBLE
    }

    private fun updateConnectionStatus() {
        findViewById<TextView>(R.id.connectionText).text =
            if (mqttConnected) "Bağlantı: MQTT qoşuludur"
            else "Demo rejimi: MQTT qoşulmayıb"
    }

    private fun updateIdleStatus() {
        findViewById<TextView>(R.id.statusText).text = when {
            !notificationsAllowed() -> "Bildirişlər bağlıdır"
            mqttConnected -> "Dinləmə aktivdir"
            else -> "Demo rejimi"
        }
    }

    private fun openNotificationSettings() {
        startActivity(
            Intent(Settings.ACTION_APP_NOTIFICATION_SETTINGS)
                .putExtra(Settings.EXTRA_APP_PACKAGE, packageName)
        )
    }

    // qısa basış = yeni hadisə, uzun basış = son hadisənin eyni event_id ilə təkrarı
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

    // saxlanmış id-ləri, sayğacı və tarixçəni oxu
    private fun loadState() {
        eventCounter = prefs.getInt("event_counter", 1)
        notificationCounter = prefs.getInt("notification_counter", 1)
        prefs.getString("handled_ids", "")
            .orEmpty()
            .split("\n")
            .filter { it.isNotBlank() }
            .forEach { handledEventIds.add(it) }
        prefs.getString("history", "")
            .orEmpty()
            .split("\n")
            .filter { it.isNotBlank() }
            .forEach { historyLines.add(it) }
    }

    // id-ləri, sayğacı və tarixçəni yaz
    private fun saveState() {
        val recent = handledEventIds.toList().takeLast(maxStoredIds)
        prefs.edit()
            .putString("handled_ids", recent.joinToString("\n"))
            .putInt("event_counter", eventCounter)
            .putInt("notification_counter", notificationCounter)
            .putString("history", historyLines.take(maxHistory).joinToString("\n"))
            .apply()
    }

    private fun renderHistory() {
        findViewById<TextView>(R.id.historyText).text =
            if (historyLines.isEmpty()) "Hələ hadisə yoxdur"
            else historyLines.take(maxHistory).joinToString("\n")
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

    // MQTT-dən gələn hadisə də handleEvent-ə veriləcək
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

    // true = işlənib, false = təkrar event_id idi
    @SuppressLint("MissingPermission")
    private fun handleEvent(event: HomeSoundEvent): Boolean {
        if (!handledEventIds.add(event.eventId)) return false

        val time = SimpleDateFormat("HH:mm:ss", Locale.getDefault()).format(Date())
        val text = labelTexts[event.label]
        val statusView = findViewById<TextView>(R.id.statusText)
        // bildiriş nömrəsi yenidən açılanda sıfırlanmasın deyə saxlanır
        val notificationId = if (text != null) notificationCounter++ else -1

        if (text == null) {
            statusView.text = "Hədəf olmayan səs"
            historyLines.add(0, "$time  ${event.eventId}  other  (bildiriş yoxdur)")
        } else {
            statusView.text = text
            historyLines.add(0, "$time  ${event.eventId}  ${event.label}  $text")
        }
        while (historyLines.size > maxHistory) historyLines.removeAt(historyLines.size - 1)
        saveState()
        renderHistory()

        if (text != null) {
            val tapIntent = Intent(this, EventActivity::class.java).apply {
                putExtra(EventActivity.EXTRA_LABEL, event.label)
                putExtra(EventActivity.EXTRA_EVENT_ID, event.eventId)
                putExtra(EventActivity.EXTRA_TIME, time)
            }
            val tapPending = PendingIntent.getActivity(
                this, notificationId, tapIntent,
                PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT
            )
            val notification = NotificationCompat.Builder(this, channelId)
                .setSmallIcon(android.R.drawable.ic_dialog_info)
                .setContentTitle("HomeSound")
                .setContentText(text)
                .setPriority(NotificationCompat.PRIORITY_HIGH)
                .setCategory(NotificationCompat.CATEGORY_ALARM)
                .setContentIntent(tapPending)
                .setAutoCancel(true)
                .build()
            NotificationManagerCompat.from(this).notify(notificationId, notification)
        }
        return true
    }
}