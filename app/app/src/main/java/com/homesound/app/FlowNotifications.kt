package com.homesound.app

import android.Manifest
import android.app.Activity
import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.content.ActivityNotFoundException
import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import android.graphics.Bitmap
import android.graphics.BitmapFactory
import android.graphics.Canvas
import android.graphics.Paint
import android.graphics.Rect
import android.net.Uri
import android.os.Build
import android.provider.Settings
import android.util.Log

class FlowNotifications(private val activity: Activity) {
    private val manager = activity.getSystemService(Context.NOTIFICATION_SERVICE) as NotificationManager

    private fun channelId(vibrate: Boolean) =
        if (vibrate) "homesound_events" else "homesound_events_no_vibration"

    fun createChannels() {
        // Android preserves user choices when an existing channel is registered again.
        val channels = listOf(true, false).map { vibrate ->
            val name = if (vibrate) "HomeSound hadisələri" else "HomeSound hadisələri (titrəyişsiz)"
            NotificationChannel(channelId(vibrate), name, NotificationManager.IMPORTANCE_HIGH).apply {
                description = "Evdəki hədəf səslər barədə bildirişlər"
                enableVibration(vibrate)
                if (vibrate) vibrationPattern = longArrayOf(0, 400, 200, 400)
            }
        }
        try {
            manager.createNotificationChannels(channels)
        } catch (error: SecurityException) {
            Log.w("HomeSound", "Cannot register notification channels", error)
        }
    }

    private fun appAllowed(): Boolean =
        (Build.VERSION.SDK_INT < 33 ||
            activity.checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS) ==
            PackageManager.PERMISSION_GRANTED) && manager.areNotificationsEnabled()

    private fun accessibleChannel(vibrate: Boolean): NotificationChannel? = try {
        if (appAllowed()) manager.getNotificationChannel(channelId(vibrate)) else null
    } catch (_: SecurityException) {
        null
    }

    fun allowed(vibrate: Boolean): Boolean {
        val channel = accessibleChannel(vibrate) ?: return false
        return channel.importance != NotificationManager.IMPORTANCE_NONE
    }

    private data class Event(val message: String, val image: Int, val background: Int)

    fun post(id: Int, label: String, vibrate: Boolean): Boolean {
        val event = when (label) {
            "doorbell" -> Event("Qapı zəngi çalır", R.drawable.doorbell, 0xFFFFEDC6.toInt())
            "door_knock" -> Event("Qapı döyülür", R.drawable.door_knock, 0xFFE1EDFF.toInt())
            "alarm" -> Event("Siqnal səslənir", R.drawable.alarm, 0xFFFFE3DC.toInt())
            "baby_cry" -> Event("Körpə ağlayır", R.drawable.baby_cry, 0xFFEFE8FF.toInt())
            else -> return false
        }
        if (!allowed(vibrate)) return false

        return try {
            val tap = Intent(activity, MainActivity::class.java).apply {
                addFlags(Intent.FLAG_ACTIVITY_SINGLE_TOP or Intent.FLAG_ACTIVITY_CLEAR_TOP)
                putExtra("open_event", id)
            }
            val pending = PendingIntent.getActivity(
                activity, id, tap, PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT
            )
            val builder = Notification.Builder(activity, channelId(vibrate))
                .setSmallIcon(R.drawable.ic_notification)
                .setContentTitle("HomeSound")
                .setContentText(event.message)
                .setCategory(Notification.CATEGORY_ALARM)
                .setContentIntent(pending)
                .setAutoCancel(true)
            addPicture(builder, event)
            manager.notify(id, builder.build())
            true
        } catch (error: SecurityException) {
            // The permission may have changed between the check and notify().
            Log.w("HomeSound", "Cannot post notification", error)
            false
        }
    }

    private fun addPicture(builder: Notification.Builder, event: Event) {
        val options = BitmapFactory.Options().apply {
            inScaled = false
            inSampleSize = 2
        }
        val source = BitmapFactory.decodeResource(activity.resources, event.image, options) ?: return
        val thumbnail = Bitmap.createScaledBitmap(source, 128, 128, true)
        val picture = Bitmap.createBitmap(512, 240, Bitmap.Config.ARGB_8888)
        Canvas(picture).apply {
            drawColor(event.background)
            drawBitmap(source, null, Rect(156, 20, 356, 220), Paint(Paint.FILTER_BITMAP_FLAG))
        }
        builder.setLargeIcon(thumbnail).setStyle(
            Notification.BigPictureStyle()
                .bigPicture(picture)
                .bigLargeIcon(null as Bitmap?)
                .setSummaryText(event.message)
        )
    }

    fun cancel(id: Int) {
        try {
            manager.cancel(id)
        } catch (error: SecurityException) {
            Log.w("HomeSound", "Cannot cancel notification", error)
        }
    }

    fun openSettings(vibrate: Boolean) {
        val channel = accessibleChannel(vibrate)
        if (channel != null) {
            val settings = Intent(Settings.ACTION_CHANNEL_NOTIFICATION_SETTINGS)
                .putExtra(Settings.EXTRA_APP_PACKAGE, activity.packageName)
                .putExtra(Settings.EXTRA_CHANNEL_ID, channel.id)
            if (launchSettings(settings)) return
        }
        val appSettings = Intent(Settings.ACTION_APP_NOTIFICATION_SETTINGS)
            .putExtra(Settings.EXTRA_APP_PACKAGE, activity.packageName)
        if (launchSettings(appSettings)) return
        val uri = Uri.fromParts("package", activity.packageName, null)
        launchSettings(Intent(Settings.ACTION_APPLICATION_DETAILS_SETTINGS, uri))
    }

    private fun launchSettings(intent: Intent): Boolean = try {
        activity.startActivity(intent)
        true
    } catch (_: ActivityNotFoundException) {
        false
    } catch (_: SecurityException) {
        false
    }
}
