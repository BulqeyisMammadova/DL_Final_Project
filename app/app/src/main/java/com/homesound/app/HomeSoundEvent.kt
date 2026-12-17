package com.homesound.app

import android.util.Log
import org.json.JSONObject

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
            Log.w("HomeSound", "Yanlış hadisə formatı")
            null
        }
    }
}
