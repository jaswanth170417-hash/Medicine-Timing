package com.medicinetiming.medtime

import android.app.job.JobInfo
import android.app.job.JobParameters
import android.app.job.JobScheduler
import android.app.job.JobService
import android.content.ComponentName
import android.content.Context
import io.flutter.FlutterInjector
import io.flutter.embedding.engine.FlutterEngine
import io.flutter.embedding.engine.dart.DartExecutor
import io.flutter.plugin.common.MethodChannel

class ScheduleJob : JobService() {
    companion object {
        private const val ID = 12410
        var foreground = false
        var active: ScheduleJob? = null

        fun configure(context: Context, enabled: Boolean): Boolean {
            val scheduler = context.getSystemService(Context.JOB_SCHEDULER_SERVICE) as JobScheduler
            if (!enabled) {
                scheduler.cancel(ID)
                return true
            }
            if (scheduler.allPendingJobs.any { it.id == ID }) return true
            val job = JobInfo.Builder(ID, ComponentName(context, ScheduleJob::class.java))
                .setRequiredNetworkType(JobInfo.NETWORK_TYPE_ANY)
                .setPeriodic(15 * 60 * 1000L)
                .setPersisted(true)
                .build()
            return scheduler.schedule(job) == JobScheduler.RESULT_SUCCESS
        }
    }

    private var engine: FlutterEngine? = null
    private var params: JobParameters? = null

    override fun onStartJob(job: JobParameters): Boolean {
        if (foreground || active != null) return false
        active = this
        params = job
        return try {
            val worker = FlutterEngine(applicationContext)
            engine = worker
            MethodChannel(worker.dartExecutor.binaryMessenger, "medicine/schedule")
                .setMethodCallHandler { _, reply ->
                    reply.success(null)
                    android.os.Handler(mainLooper).post { finishSync() }
                }
            val bundle = FlutterInjector.instance().flutterLoader().findAppBundlePath()
            worker.dartExecutor.executeDartEntrypoint(DartExecutor.DartEntrypoint(bundle, "refreshSchedule"))
            true
        } catch (_: Exception) {
            releaseEngine()
            false
        }
    }

    private fun releaseEngine() {
        active = null
        params = null
        engine?.destroy()
        engine = null
    }

    fun finishSync() {
        val job = params ?: return
        releaseEngine()
        jobFinished(job, false)
    }

    override fun onStopJob(job: JobParameters): Boolean {
        releaseEngine()
        return false
    }
}
