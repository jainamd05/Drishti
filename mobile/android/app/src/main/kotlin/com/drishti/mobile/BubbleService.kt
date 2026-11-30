package com.drishti.mobile

import android.animation.ValueAnimator
import android.annotation.SuppressLint
import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.app.Service
import android.content.Context
import android.content.Intent
import android.content.pm.ServiceInfo
import android.graphics.BlurMaskFilter
import android.graphics.Canvas
import android.graphics.Color
import android.graphics.Paint
import android.graphics.PixelFormat
import android.graphics.RadialGradient
import android.graphics.Shader
import android.os.Build
import android.os.IBinder
import android.view.Gravity
import android.view.MotionEvent
import android.view.View
import android.view.ViewConfiguration
import android.view.WindowManager
import kotlin.math.abs

/** Draggable orb shown over other apps. Tapping it opens Drishti already listening. */
class BubbleService : Service() {
    companion object {
        const val EXTRA_VOICE = "open_voice"
        private const val CHANNEL = "drishti_bubble"
        private var instance: BubbleService? = null
        private var appVisible = true

        fun setAppVisible(visible: Boolean) {
            appVisible = visible
            instance?.bubble?.visibility = if (visible) View.GONE else View.VISIBLE
        }
    }

    private var bubble: View? = null

    override fun onBind(intent: Intent?): IBinder? = null

    override fun onCreate() {
        super.onCreate()
        instance = this
        startAsForeground()
        addBubble()
    }

    override fun onDestroy() {
        bubble?.let { (getSystemService(Context.WINDOW_SERVICE) as WindowManager).removeView(it) }
        bubble = null
        instance = null
        super.onDestroy()
    }

    private fun openIntent() = Intent(this, MainActivity::class.java)
        .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK or Intent.FLAG_ACTIVITY_SINGLE_TOP)
        .putExtra(EXTRA_VOICE, true)

    private fun startAsForeground() {
        val builder = if (Build.VERSION.SDK_INT >= 26) {
            getSystemService(NotificationManager::class.java).createNotificationChannel(
                NotificationChannel(CHANNEL, "Floating bubble", NotificationManager.IMPORTANCE_MIN))
            Notification.Builder(this, CHANNEL)
        } else {
            @Suppress("DEPRECATION") Notification.Builder(this)
        }
        val notification = builder
            .setSmallIcon(R.mipmap.ic_launcher)
            .setContentTitle("Drishti")
            .setContentText("बोलने के लिए दबाएं")
            .setContentIntent(PendingIntent.getActivity(this, 0, openIntent(),
                PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT))
            .setOngoing(true)
            .build()
        if (Build.VERSION.SDK_INT >= 34) {
            startForeground(1, notification, ServiceInfo.FOREGROUND_SERVICE_TYPE_SPECIAL_USE)
        } else {
            startForeground(1, notification)
        }
    }

    @SuppressLint("ClickableViewAccessibility")
    private fun addBubble() {
        val windows = getSystemService(Context.WINDOW_SERVICE) as WindowManager
        val metrics = resources.displayMetrics
        val side = (68 * metrics.density).toInt()
        @Suppress("DEPRECATION")
        val type = if (Build.VERSION.SDK_INT >= 26) WindowManager.LayoutParams.TYPE_APPLICATION_OVERLAY
        else WindowManager.LayoutParams.TYPE_PHONE
        val params = WindowManager.LayoutParams(side, side, type,
            WindowManager.LayoutParams.FLAG_NOT_FOCUSABLE, PixelFormat.TRANSLUCENT).apply {
            gravity = Gravity.TOP or Gravity.START
            x = metrics.widthPixels - side
            y = (metrics.heightPixels * 0.6).toInt()
        }
        val view = OrbView(this)
        val slop = ViewConfiguration.get(this).scaledTouchSlop
        var startX = 0
        var startY = 0
        var downX = 0f
        var downY = 0f
        var moved = false

        view.setOnTouchListener { v, e ->
            when (e.action) {
                MotionEvent.ACTION_DOWN -> {
                    startX = params.x; startY = params.y
                    downX = e.rawX; downY = e.rawY
                    moved = false
                }
                MotionEvent.ACTION_MOVE -> {
                    val dx = e.rawX - downX
                    val dy = e.rawY - downY
                    if (abs(dx) > slop || abs(dy) > slop) moved = true
                    if (moved) {
                        params.x = startX + dx.toInt()
                        params.y = startY + dy.toInt()
                        windows.updateViewLayout(v, params)
                    }
                }
                MotionEvent.ACTION_UP -> {
                    if (!moved) {
                        startActivity(openIntent())
                    } else {
                        val width = resources.displayMetrics.widthPixels
                        val target = if (params.x + side / 2 < width / 2) 0 else width - side
                        ValueAnimator.ofInt(params.x, target).apply {
                            duration = 220
                            addUpdateListener {
                                if (v.isAttachedToWindow) {
                                    params.x = it.animatedValue as Int
                                    windows.updateViewLayout(v, params)
                                }
                            }
                        }.start()
                    }
                }
            }
            true
        }
        view.visibility = if (appVisible) View.GONE else View.VISIBLE
        windows.addView(view, params)
        bubble = view
    }

    /** Same orb as lib/widgets/orb.dart. */
    private class OrbView(context: Context) : View(context) {
        private val paint = Paint(Paint.ANTI_ALIAS_FLAG)

        init {
            setLayerType(LAYER_TYPE_SOFTWARE, null)
            contentDescription = "Drishti"
        }

        override fun onDraw(canvas: Canvas) {
            val c = width / 2f
            val r = width * 0.38f

            paint.reset(); paint.isAntiAlias = true
            paint.color = Color.argb(150, 0x4F, 0x7C, 0xFF)
            paint.maskFilter = BlurMaskFilter(width * 0.09f, BlurMaskFilter.Blur.NORMAL)
            canvas.drawCircle(c, c, r * 1.1f, paint)

            paint.reset(); paint.isAntiAlias = true
            paint.shader = RadialGradient(c - r * 0.45f, c - r * 0.5f, r * 2f,
                intArrayOf(0xFF67E8F9.toInt(), 0xFF4F7CFF.toInt(), 0xFF6D28D9.toInt()), null, Shader.TileMode.CLAMP)
            canvas.drawCircle(c, c, r, paint)

            paint.reset(); paint.isAntiAlias = true
            paint.style = Paint.Style.STROKE
            paint.strokeWidth = width * 0.018f
            paint.color = Color.argb(140, 255, 255, 255)
            canvas.drawCircle(c, c, r, paint)

            paint.color = Color.WHITE
            paint.strokeCap = Paint.Cap.ROUND
            paint.strokeWidth = r * 0.13f
            floatArrayOf(0.22f, 0.48f, 0.74f, 0.48f, 0.22f).forEachIndexed { i, height ->
                val x = c + (i - 2) * r * 0.26f
                val half = r * height / 2
                canvas.drawLine(x, c - half, x, c + half, paint)
            }
        }
    }
}
