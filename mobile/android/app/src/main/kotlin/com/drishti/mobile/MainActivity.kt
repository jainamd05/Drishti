package com.drishti.mobile

import android.content.ActivityNotFoundException
import android.content.Intent
import android.net.Uri
import android.os.Build
import android.os.Bundle
import android.provider.AlarmClock
import android.provider.Settings
import io.flutter.embedding.android.FlutterActivity
import io.flutter.embedding.engine.FlutterEngine
import io.flutter.plugin.common.MethodChannel

class MainActivity : FlutterActivity() {
    private var channel: MethodChannel? = null
    private var voiceRequested = false

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        readIntent(intent)
    }

    override fun onNewIntent(intent: Intent) {
        super.onNewIntent(intent)
        readIntent(intent)
        if (voiceRequested) channel?.invokeMethod("voiceRequested", null)
    }

    private fun readIntent(intent: Intent) {
        if (intent.getBooleanExtra(BubbleService.EXTRA_VOICE, false)) {
            voiceRequested = true
            intent.removeExtra(BubbleService.EXTRA_VOICE)
        }
    }

    // The system bubble is only needed while the app itself is off screen.
    override fun onStart() {
        super.onStart()
        BubbleService.setAppVisible(true)
    }

    override fun onStop() {
        super.onStop()
        BubbleService.setAppVisible(false)
    }

    override fun configureFlutterEngine(flutterEngine: FlutterEngine) {
        super.configureFlutterEngine(flutterEngine)
        channel = MethodChannel(flutterEngine.dartExecutor.binaryMessenger, "drishti/device").also {
            it.setMethodCallHandler { call, result ->
                when (call.method) {
                    "canOverlay" -> result.success(Settings.canDrawOverlays(this))
                    "requestOverlay" -> {
                        startActivity(Intent(Settings.ACTION_MANAGE_OVERLAY_PERMISSION, Uri.parse("package:$packageName")))
                        result.success(null)
                    }
                    "startBubble" -> {
                        if (Settings.canDrawOverlays(this)) {
                            val service = Intent(this, BubbleService::class.java)
                            if (Build.VERSION.SDK_INT >= 26) startForegroundService(service) else startService(service)
                        }
                        result.success(null)
                    }
                    "stopBubble" -> {
                        stopService(Intent(this, BubbleService::class.java))
                        result.success(null)
                    }
                    "consumeVoiceRequest" -> {
                        result.success(voiceRequested)
                        voiceRequested = false
                    }
                    "openUrl" -> result.success(openUrl(call.arguments as String))
                    else -> result.notImplemented()
                }
            }
        }
    }

    // URLs come from the server, so only phone, message, web and set-alarm intents are allowed.
    private fun openUrl(url: String): Boolean {
        val intent = try {
            when {
                url.startsWith("tel:") -> Intent(Intent.ACTION_DIAL, Uri.parse(url))
                url.startsWith("sms:") -> Intent(Intent.ACTION_SENDTO, Uri.parse(url))
                url.startsWith("https://") -> Intent(Intent.ACTION_VIEW, Uri.parse(url))
                url.startsWith("intent:") -> {
                    val parsed = Intent.parseUri(url, Intent.URI_INTENT_SCHEME)
                    if (parsed.action != AlarmClock.ACTION_SET_ALARM) return false
                    Intent(AlarmClock.ACTION_SET_ALARM).apply { parsed.extras?.let { putExtras(it) } }
                }
                else -> return false
            }
        } catch (e: java.net.URISyntaxException) {
            return false
        }
        return try {
            startActivity(intent)
            true
        } catch (e: ActivityNotFoundException) {
            false
        } catch (e: SecurityException) {
            false
        }
    }
}
