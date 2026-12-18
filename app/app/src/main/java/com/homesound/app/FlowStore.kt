package com.homesound.app

import android.content.SharedPreferences
import org.json.JSONArray
import org.json.JSONObject

internal val keyLabels = mapOf(
    "other" to "other", "door" to "door_knock", "bell" to "doorbell",
    "alarm" to "alarm", "baby" to "baby_cry"
)

/** Only called on the main thread. Raw MQTT identifiers never enter the HTML page. */
internal class FlowStore(private val prefs: SharedPreferences) {
    private val handled = prefs.getString("handled_ids", "").orEmpty().lineSequence()
        .filter { it.isNotBlank() }.toList().takeLast(200).toCollection(linkedSetOf())
    private val entries = mutableListOf<JSONObject>()
    private var counter = prefs.getInt("flow_counter", 100000)
    private var mock = prefs.getInt("event_counter", 1)
    var lastTest: HomeSoundEvent? = null
        private set
    private val defaults = mapOf("listening" to true, "showWatch" to true, "vibration" to true,
        "masked" to false, "listView" to false, "reduce" to false)
    val vibrate get() = flag("vibration")
    val listening get() = flag("listening")
    fun flag(key: String) = prefs.getBoolean("flow_$key", defaults[key] ?: false)

    init {
        val json = prefs.getString("flow_history", null)
        if (json != null) {
            val rows = runCatching { JSONArray(json) }.getOrElse { JSONArray() }
            for (i in 0 until minOf(rows.length(), 50)) {
                val row = rows.optJSONObject(i) ?: continue
                if (row.optString("k") in keyLabels && row.optInt("id") > 0) {
                    entries.add(row)
                    counter = maxOf(counter, row.getInt("id"))
                }
            }
        } else {
            // The older W5 log contained a clock time but no date.
            prefs.getString("history", "").orEmpty().lineSequence().take(50).forEach { line ->
                val fields = line.trim().split(Regex("\\s+"), limit = 4)
                if (fields.size < 3 || !Regex("[0-9]{2}:[0-9]{2}:[0-9]{2}").matches(fields[0])) return@forEach
                val key = keyLabels.entries.find { it.value == fields[2] }?.key ?: return@forEach
                if (key != "other") entries.add(JSONObject().put("k", key).put("id", ++counter)
                    .put("oldTime", fields[0].take(5)).put("seen", true).put("v", true).put("w", true))
            }
            save()
        }
        val last = prefs.getString("flow_last_test", "").orEmpty().split('|')
        if (last.size == 2 && last[1] in keyLabels) {
            lastTest = HomeSoundEvent(last[0], keyLabels.getValue(last[1]), keyLabels.keys.indexOf(last[1]), .9)
        }
    }

    fun toggle(name: String, enabled: Boolean) {
        if (name in defaults || name in keyLabels && name != "other") {
            prefs.edit().putBoolean("flow_$name", enabled).apply()
        }
    }

    fun sample(key: String): HomeSoundEvent? {
        val label = keyLabels[key] ?: return null
        return HomeSoundEvent("mock-" + (mock++).toString().padStart(4, '0'), label, keyLabels.keys.indexOf(key), .9)
    }

    fun accept(event: HomeSoundEvent, demo: Boolean, notifications: FlowNotifications): Pair<Int, String> {
        val key = keyLabels.keys.elementAtOrNull(event.labelId)
        if (key == null || keyLabels[key] != event.label || event.eventId.isBlank() ||
            event.eventId.length > 256 || event.eventId.any { it.isISOControl() } ||
            event.score !in 0.0..1.0) return 0 to "Hadisə məlumatı düzgün deyil."
        if ((demo && event.eventId == lastTest?.eventId) || !handled.add(event.eventId))
            return 0 to "Təkrar hadisədir. Yeni bildiriş yaranmadı."
        if (handled.size > 200) handled.remove(handled.first())
        if (demo) lastTest = event
        val note = when {
            !listening -> "Dinləməyə fasilə verilib."
            key == "other" -> "Fon səsi üçün bildiriş verilmir."
            flag(key) -> "Bu səs üçün bildirişlər bağlıdır."
            else -> ""
        }
        if (note.isNotEmpty()) {
            save()
            return 0 to note
        }
        val id = ++counter
        entries.add(0, JSONObject().put("id", id).put("k", key).put("n", System.currentTimeMillis())
            .put("w", flag("showWatch")).put("v", vibrate).put("seen", false).put("demo", demo))
        if (entries.size > 50) notifications.cancel(entries.removeAt(50).getInt("id"))
        save()
        val posted = notifications.post(id, event.label, vibrate)
        return id to if (posted) "" else "Telefon bildirişi göndərilmədi. İcazəni yoxla."
    }

    fun mark(id: Int, notifications: FlowNotifications) {
        entries.filter { id == 0 || it.optInt("id") == id }.forEach {
            it.put("seen", true)
            notifications.cancel(it.getInt("id"))
        }
        save()
    }

    fun contains(id: Int) = entries.any { it.optInt("id") == id }

    fun clear(notifications: FlowNotifications) {
        entries.forEach { notifications.cancel(it.getInt("id")) }
        entries.clear()
        lastTest = null
        prefs.edit().remove("history").putBoolean("flow_cleared", true).apply()
        save()
    }

    private fun save() {
        prefs.edit().putInt("flow_counter", counter).putInt("event_counter", mock)
            .putString("handled_ids", handled.joinToString("\n"))
            .putString("flow_history", JSONArray(entries).toString())
            .putString("flow_last_test", lastTest?.let { it.eventId + "|" + keyLabels.keys.elementAt(it.labelId) })
            .apply()
    }

    fun snapshot(): JSONObject {
        val state = JSONObject().put("rows", JSONArray(entries))
            .put("last", lastTest?.let { keyLabels.keys.elementAt(it.labelId) } ?: "")
            .put("cleared", prefs.getBoolean("flow_cleared", false))
            .put("muted", JSONArray(keyLabels.keys.filter { flag(it) }))
        for (key in defaults.keys) {
            if (key != "reduce" || prefs.contains("flow_reduce")) state.put(key, flag(key))
        }
        return state
    }
}
