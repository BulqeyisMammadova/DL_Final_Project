package com.homesound.app

import android.Manifest
import android.annotation.SuppressLint
import android.app.Activity
import android.content.Intent
import android.content.pm.PackageManager
import android.graphics.Color
import android.os.Build
import android.os.Bundle
import android.view.View
import android.view.WindowInsets
import android.view.WindowInsetsController
import android.webkit.JavascriptInterface
import android.webkit.WebResourceRequest
import android.webkit.WebResourceResponse
import android.webkit.WebSettings
import android.webkit.WebView
import android.webkit.WebViewClient
import android.window.OnBackInvokedDispatcher
import java.io.ByteArrayInputStream

private const val ORIGIN = "https://appassets.androidplatform.net/flow/"

// Nothing here is a URL, a filename or an arbitrary Android intent from the page.
internal class FlowBridge(private val receive: (String, String) -> Unit) {
    @JavascriptInterface fun send(action: String, value: String) {
        if (action.length <= 24 && value.length <= 64) receive(action, value)
    }
}

class MainActivity : Activity() {
    private lateinit var page: WebView
    private lateinit var alerts: FlowNotifications
    private lateinit var store: FlowStore
    private var connected = false
    private var ready = false
    private var pendingOpen = 0
    private var showing = 0

    @SuppressLint("SetJavaScriptEnabled")
    @Suppress("DEPRECATION")
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        setContentView(R.layout.activity_main)
        if (Build.VERSION.SDK_INT >= 30) {
            window.setDecorFitsSystemWindows(false)
            val light = WindowInsetsController.APPEARANCE_LIGHT_STATUS_BARS or WindowInsetsController.APPEARANCE_LIGHT_NAVIGATION_BARS
            window.insetsController?.setSystemBarsAppearance(light, light)
            val root = findViewById<View>(R.id.main)
            root.setOnApplyWindowInsetsListener { v, insets ->
                val pad = insets.getInsets(WindowInsets.Type.systemBars() or
                    WindowInsets.Type.displayCutout() or WindowInsets.Type.ime())
                v.setPadding(pad.left, pad.top, pad.right, pad.bottom)
                WindowInsets.CONSUMED
            }
            root.requestApplyInsets()
        } else {
            window.decorView.systemUiVisibility = View.SYSTEM_UI_FLAG_LIGHT_STATUS_BAR or
                View.SYSTEM_UI_FLAG_LIGHT_NAVIGATION_BAR
        }
        alerts = FlowNotifications(this)
        alerts.createChannels()
        store = FlowStore(getSharedPreferences("homesound_state", MODE_PRIVATE))
        pendingOpen = if (savedInstanceState != null) savedInstanceState.getInt("visible")
                      else readOpen(intent)
        page = findViewById(R.id.flow)
        page.setBackgroundColor(Color.rgb(239, 243, 248))
        page.settings.apply {
            javaScriptEnabled = true
            setGeolocationEnabled(false)
            allowContentAccess = false
            allowFileAccess = false
            javaScriptCanOpenWindowsAutomatically = false
            mixedContentMode = WebSettings.MIXED_CONTENT_NEVER_ALLOW
            setSupportMultipleWindows(false)
            setSupportZoom(false)
        }
        page.webViewClient = LocalAssets()
        page.addJavascriptInterface(FlowBridge { action, value ->
            runOnUiThread { if (!isFinishing && !isDestroyed) receive(action, value) }
        }, "HomeSoundNative")
        page.loadUrl(ORIGIN + "index.html")
        if (Build.VERSION.SDK_INT >= 33) {
            onBackInvokedDispatcher.registerOnBackInvokedCallback(
                OnBackInvokedDispatcher.PRIORITY_DEFAULT
            ) { backInPage() }
        }
        if (Build.VERSION.SDK_INT >= 33 &&
            checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS) != PackageManager.PERMISSION_GRANTED &&
            !getSharedPreferences("homesound_state", MODE_PRIVATE).getBoolean("permission_prompted", false)) {
            getSharedPreferences("homesound_state", MODE_PRIVATE).edit().putBoolean("permission_prompted", true).apply()
            requestPermissions(arrayOf(Manifest.permission.POST_NOTIFICATIONS), 83)
        }
    }

    private inner class LocalAssets : WebViewClient() {
        override fun shouldOverrideUrlLoading(view: WebView, request: WebResourceRequest) = true

        override fun shouldInterceptRequest(view: WebView, request: WebResourceRequest): WebResourceResponse {
            fun blocked() = WebResourceResponse("text/plain", "UTF-8", 403, "Blocked",
                emptyMap(), ByteArrayInputStream(byteArrayOf()))
            if (!request.isForMainFrame || request.method != "GET" ||
                request.url.toString() != ORIGIN + "index.html") return blocked()
            // The shared page is self-contained. No external code or frames can access the bridge.
            val policy = "default-src 'none'; img-src data:; font-src data:; " +
                "script-src 'unsafe-inline'; style-src 'unsafe-inline'; " +
                "base-uri 'none'; form-action 'none'; frame-src 'none'; worker-src 'none'"
            return try {
                WebResourceResponse("text/html", "UTF-8", 200, "OK",
                    mapOf("Content-Security-Policy" to policy, "Cache-Control" to "no-store"),
                    assets.open("flow/index.html"))
            } catch (_: java.io.IOException) { blocked() }
        }
    }

    private fun readOpen(source: Intent): Int {
        val id = source.getIntExtra("open_event", 0)
        source.removeExtra("open_event")
        return if (store.contains(id)) id else 0
    }

    override fun onNewIntent(intent: Intent) {
        super.onNewIntent(intent)
        setIntent(intent)
        pendingOpen = readOpen(intent)
        sync()
    }

    override fun onSaveInstanceState(out: Bundle) {
        out.putInt("visible", if (pendingOpen != 0) pendingOpen else showing)
        super.onSaveInstanceState(out)
    }

    override fun onResume() {
        super.onResume()
        page.onResume()
        sync()
    }

    override fun onPause() {
        page.onPause()
        super.onPause()
    }

    override fun onRequestPermissionsResult(code: Int, permissions: Array<out String>, result: IntArray) {
        super.onRequestPermissionsResult(code, permissions, result)
        sync()
    }

    override fun onDestroy() {
        ready = false
        page.removeJavascriptInterface("HomeSoundNative")
        (page.parent as? android.view.ViewGroup)?.removeView(page)
        page.destroy()
        super.onDestroy()
    }

    @Deprecated("API 26–32 back handling")
    override fun onBackPressed() = backInPage()

    private fun backInPage() {
        if (!ready) { finish(); return }
        page.evaluateJavascript("window.flowBack && window.flowBack()") {
            if (it != "true" && !isDestroyed) moveTaskToBack(true)
        }
    }

    // W4 entry points. The owner of the connection must unregister callbacks on destroy.
    fun setMqttConnected(connected: Boolean) = runOnUiThread {
        if (!isDestroyed) { this.connected = connected; sync() }
    }

    fun receiveEvent(event: HomeSoundEvent) = runOnUiThread {
        if (!isDestroyed && !isFinishing) accept(event, false)
    }

    // Keep callers of the earlier Flow preview compatible with the W5 API.
    fun handleEvent(event: HomeSoundEvent) = receiveEvent(event)

    private fun accept(event: HomeSoundEvent, demo: Boolean) {
        val (id, note) = store.accept(event, demo, alerts)
        if (id > 0) pendingOpen = id
        if (demo || id > 0) sync(note)
    }

    private fun receive(action: String, value: String) {
        when (action) {
            "ready" -> { ready = true; sync() }
            "test" -> store.sample(value)?.let { accept(it, true) }
            "duplicate" -> store.lastTest?.let { accept(it, true) } ?: sync("Əvvəl bir səsi sına.")
            "seen" -> value.toIntOrNull()?.takeIf { it > 0 && store.contains(it) }?.let {
                if (it == showing) showing = 0
                store.mark(it, alerts)
            }
            "read" -> { store.mark(0, alerts); showing = 0 }
            "clear" -> { store.clear(alerts); showing = 0; sync() }
            "toggle" -> {
                val options = value.split('=')
                if (options.size == 2 && options[1] in listOf("1", "0")) {
                    store.toggle(options[0], options[1] == "1")
                    if (options[0] == "vibration") sync()
                }
            }
            "settings" -> alerts.openSettings(store.vibrate)
        }
    }

    private fun sync(note: String = "") {
        if (!ready || isDestroyed || isFinishing) return
        val id = pendingOpen
        pendingOpen = 0
        if (id > 0) showing = id
        val data = store.snapshot()
            .put("connected", connected)
            .put("permitted", alerts.allowed(store.vibrate))
            .put("open", id).put("note", note)
        page.evaluateJavascript("window.flowUpdate(" + data.toString() + ")", null)
    }
}
