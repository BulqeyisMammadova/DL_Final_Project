package com.homesound.app

import android.graphics.Color
import android.os.Bundle
import android.widget.Button
import android.widget.ImageView
import android.widget.TextView
import androidx.activity.enableEdgeToEdge
import androidx.appcompat.app.AppCompatActivity
import androidx.core.view.ViewCompat
import androidx.core.view.WindowInsetsCompat

class EventActivity : AppCompatActivity() {

    companion object {
        const val EXTRA_LABEL = "label"
        const val EXTRA_EVENT_ID = "event_id"
        const val EXTRA_TIME = "time"
    }

    private data class Look(val title: String, val icon: Int, val bg: String, val ink: String)

    private fun lookFor(label: String): Look = when (label) {
        "door_knock" -> Look("Qapı döyülür", R.drawable.door_knock, "#E1EDFF", "#1C3C83")
        "doorbell" -> Look("Qapı zəngi çalır", R.drawable.doorbell, "#FFEDC6", "#814400")
        "alarm" -> Look("Siqnal səslənir", R.drawable.alarm, "#FFE3DC", "#8F1C1C")
        "baby_cry" -> Look("Körpə ağlayır", R.drawable.baby_cry, "#EFE8FF", "#563695")
        else -> Look("Fon səsi", R.drawable.other, "#E7EDF1", "#405266")
    }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        enableEdgeToEdge()
        setContentView(R.layout.activity_event)

        val root = findViewById<android.view.View>(R.id.eventRoot)
        ViewCompat.setOnApplyWindowInsetsListener(root) { v, insets ->
            val bars = insets.getInsets(WindowInsetsCompat.Type.systemBars())
            v.setPadding(
                bars.left + 24.dp(),
                bars.top + 24.dp(),
                bars.right + 24.dp(),
                bars.bottom + 24.dp()
            )
            insets
        }

        val label = intent.getStringExtra(EXTRA_LABEL).orEmpty()
        val eventId = intent.getStringExtra(EXTRA_EVENT_ID).orEmpty()
        val time = intent.getStringExtra(EXTRA_TIME).orEmpty()
        val look = lookFor(label)

        root.setBackgroundColor(Color.parseColor(look.bg))
        findViewById<ImageView>(R.id.eventIcon).setImageResource(look.icon)
        findViewById<TextView>(R.id.eventTitle).apply {
            text = look.title
            setTextColor(Color.parseColor(look.ink))
        }
        findViewById<TextView>(R.id.eventTime).text =
            if (time.isBlank()) "" else "Bu gün · $time"
        findViewById<TextView>(R.id.eventId).text =
            if (eventId.isBlank()) "" else "Hadisə: $eventId"

        findViewById<Button>(R.id.btnSeen).setOnClickListener { finish() }
    }

    private fun Int.dp(): Int = (this * resources.displayMetrics.density).toInt()
}