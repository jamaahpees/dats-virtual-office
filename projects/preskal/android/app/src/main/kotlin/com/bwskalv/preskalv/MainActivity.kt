package com.bwskalv.preskalv

import android.provider.Settings
import io.flutter.embedding.android.FlutterActivity
import io.flutter.embedding.engine.FlutterEngine
import io.flutter.plugin.common.MethodChannel

class MainActivity : FlutterActivity() {
    override fun configureFlutterEngine(flutterEngine: FlutterEngine) {
        super.configureFlutterEngine(flutterEngine)

        MethodChannel(
            flutterEngine.dartExecutor.binaryMessenger,
            "com.bwskalv.preskalv/device_time_policy"
        ).setMethodCallHandler { call, result ->
            when (call.method) {
                "isAutoDateTimeEnabled" -> {
                    val isEnabled = Settings.Global.getInt(
                        contentResolver,
                        Settings.Global.AUTO_TIME,
                        0,
                    ) == 1
                    result.success(isEnabled)
                }
                else -> result.notImplemented()
            }
        }
    }
}
