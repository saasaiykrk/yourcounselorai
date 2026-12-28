package com.yourcounselor.app

import android.provider.Settings
import android.view.WindowManager
import io.flutter.embedding.android.FlutterActivity
import io.flutter.embedding.engine.FlutterEngine
import io.flutter.plugin.common.MethodChannel

class MainActivity : FlutterActivity() {
    override fun configureFlutterEngine(flutterEngine: FlutterEngine) {
        super.configureFlutterEngine(flutterEngine)
        // Case screens switch FLAG_SECURE on: no screenshots, no screen recording,
        // and a blank preview in recent apps (lib/core/security/screen_protection.dart).
        MethodChannel(flutterEngine.dartExecutor.binaryMessenger, "yourcounselor/screen_protection")
            .setMethodCallHandler { call, result ->
                when (call.method) {
                    "enable" -> {
                        window.addFlags(WindowManager.LayoutParams.FLAG_SECURE)
                        result.success(null)
                    }
                    "disable" -> {
                        window.clearFlags(WindowManager.LayoutParams.FLAG_SECURE)
                        result.success(null)
                    }
                    else -> result.notImplemented()
                }
            }
        // One demo per phone (lib/core/security/device_id.dart): the system's ID for this app on this phone.
        // The server keeps only a one-way hash of it.
        MethodChannel(flutterEngine.dartExecutor.binaryMessenger, "yourcounselor/device")
            .setMethodCallHandler { call, result ->
                when (call.method) {
                    "id" -> result.success(Settings.Secure.getString(contentResolver, Settings.Secure.ANDROID_ID))
                    else -> result.notImplemented()
                }
            }
    }
}
