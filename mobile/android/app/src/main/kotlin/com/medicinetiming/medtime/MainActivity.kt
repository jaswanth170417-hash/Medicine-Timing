package com.medicinetiming.medtime

import android.os.Build
import android.os.Bundle
import io.flutter.embedding.android.FlutterActivity

class MainActivity : FlutterActivity() {
    override fun onResume() {
        super.onResume()
        ScheduleJob.foreground = true
        ScheduleJob.active?.finishSync()
    }

    override fun onPause() {
        ScheduleJob.foreground = false
        super.onPause()
    }

    override fun configureFlutterEngine(engine: io.flutter.embedding.engine.FlutterEngine) {
        super.configureFlutterEngine(engine)
        io.flutter.plugin.common.MethodChannel(engine.dartExecutor.binaryMessenger, "medicine/alarm_settings")
            .setMethodCallHandler { call, reply ->
                if (call.method != "open") {
                    reply.notImplemented()
                } else {
                    try {
                        val intent = if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
                            android.content.Intent(android.provider.Settings.ACTION_CHANNEL_NOTIFICATION_SETTINGS)
                                .putExtra(android.provider.Settings.EXTRA_APP_PACKAGE, packageName)
                                .putExtra(android.provider.Settings.EXTRA_CHANNEL_ID, "dose_alarms_v3")
                        } else {
                            android.content.Intent(android.provider.Settings.ACTION_SOUND_SETTINGS)
                        }
                        startActivity(intent)
                        reply.success(null)
                    } catch (e: Exception) {
                        reply.error("SETTINGS", "Unable to open alarm settings", null)
                    }
                }
            }
        io.flutter.plugin.common.MethodChannel(engine.dartExecutor.binaryMessenger, "medicine/schedule")
            .setMethodCallHandler { call, reply ->
                if (call.method == "enable") {
                    reply.success(ScheduleJob.configure(this, call.arguments == true))
                } else reply.notImplemented()
            }
    }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU) {
            setRecentsScreenshotEnabled(false)
        }
    }
}
