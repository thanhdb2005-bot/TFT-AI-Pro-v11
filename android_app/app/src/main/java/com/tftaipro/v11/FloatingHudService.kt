package com.tftaipro.v11

import android.annotation.SuppressLint
import android.app.Activity
import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.Service
import android.content.Context
import android.content.Intent
import android.content.pm.ServiceInfo
import android.content.res.Configuration
import android.graphics.Bitmap
import android.graphics.Color
import android.graphics.PixelFormat
import android.graphics.drawable.GradientDrawable
import android.hardware.display.DisplayManager
import android.hardware.display.VirtualDisplay
import android.media.ImageReader
import android.media.projection.MediaProjection
import android.media.projection.MediaProjectionManager
import android.os.Build
import android.os.Handler
import android.os.IBinder
import android.os.Looper
import android.util.DisplayMetrics
import android.view.Gravity
import android.view.MotionEvent
import android.view.View
import android.view.WindowManager
import android.webkit.WebChromeClient
import android.webkit.WebView
import android.webkit.WebViewClient
import android.widget.Button
import android.widget.LinearLayout
import android.widget.TextView
import androidx.core.app.NotificationCompat
import org.json.JSONObject
import java.io.ByteArrayOutputStream
import java.util.concurrent.Executors
import kotlin.math.abs
import kotlin.math.max
import kotlin.math.roundToInt

class FloatingHudService : Service() {

    companion object {
        const val EXTRA_RESULT_CODE = "result_code"
        const val EXTRA_RESULT_DATA = "result_data"
        private const val CHANNEL_ID = "tft_ai_hud_channel"
        private const val NOTIF_ID = 11087
    }

    private lateinit var windowManager: WindowManager
    private lateinit var rootLayout: LinearLayout
    private lateinit var hudParams: WindowManager.LayoutParams
    private lateinit var miniStatus: TextView
    private lateinit var webPanel: WebView
    private var hudExpanded = false

    private val handler = Handler(Looper.getMainLooper())
    private val worker = Executors.newSingleThreadExecutor()

    private var mediaProjection: MediaProjection? = null
    private var virtualDisplay: VirtualDisplay? = null
    private var imageReader: ImageReader? = null
    private var capWidth = 1280
    private var capHeight = 720
    private var capDpi = 320
    @Volatile
    private var busyScanning = false

    override fun onBind(intent: Intent?): IBinder? = null

    override fun onCreate() {
        super.onCreate()
        windowManager = getSystemService(Context.WINDOW_SERVICE) as WindowManager
        createFloatingView()
    }

    override fun onStartCommand(intent: Intent?, flags: Int, startId: Int): Int {
        startForegroundMediaProjection()

        val resultCode = intent?.getIntExtra(EXTRA_RESULT_CODE, Activity.RESULT_CANCELED) ?: Activity.RESULT_CANCELED
        val resultData: Intent? = if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU) {
            intent?.getParcelableExtra(EXTRA_RESULT_DATA, Intent::class.java)
        } else {
            @Suppress("DEPRECATION")
            intent?.getParcelableExtra(EXTRA_RESULT_DATA)
        }

        if (resultCode != Activity.RESULT_OK || resultData == null) {
            stopSelf()
            return START_NOT_STICKY
        }

        worker.execute {
            val url = PythonBackend.ensureStarted(this)
            handler.post {
                webPanel.loadUrl(url)
                miniStatus.text = "Sẵn sàng · Bấm Soi khi vào TFT"
            }
        }

        setupMediaProjection(resultCode, resultData)
        return START_NOT_STICKY
    }

    private fun startForegroundMediaProjection() {
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
            val ch = NotificationChannel(
                CHANNEL_ID,
                "TFT-AI-Pro HUD nổi & Soi màn hình",
                NotificationManager.IMPORTANCE_LOW
            )
            val nm = getSystemService(NotificationManager::class.java)
            nm.createNotificationChannel(ch)
        }
        val notif: Notification = NotificationCompat.Builder(this, CHANNEL_ID)
            .setContentTitle("TFT-AI-Pro v11 đang chạy nền")
            .setContentText("Chỉ đọc màn hình khi bạn bấm nút Soi (an toàn)")
            .setSmallIcon(R.drawable.ic_launcher_tft)
            .setOngoing(true)
            .build()

        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.Q) {
            startForeground(NOTIF_ID, notif, ServiceInfo.FOREGROUND_SERVICE_TYPE_MEDIA_PROJECTION)
        } else {
            startForeground(NOTIF_ID, notif)
        }
    }

    private fun computeCaptureSize() {
        val metrics = DisplayMetrics()
        @Suppress("DEPRECATION")
        windowManager.defaultDisplay.getRealMetrics(metrics)
        capDpi = metrics.densityDpi.coerceAtLeast(160)
        val w = max(1, metrics.widthPixels)
        val h = max(1, metrics.heightPixels)
        val longest = max(w, h).toFloat()
        val scale = if (longest > 1280f) 1280f / longest else 1f
        capWidth = max(2, (w * scale).roundToInt() and 0xFFFE)
        capHeight = max(2, (h * scale).roundToInt() and 0xFFFE)
    }

    private fun setupMediaProjection(resultCode: Int, resultData: Intent) {
        releaseProjection()
        val mgr = getSystemService(Context.MEDIA_PROJECTION_SERVICE) as MediaProjectionManager
        val proj = mgr.getMediaProjection(resultCode, resultData) ?: run {
            miniStatus.text = "Không lấy được quyền chụp màn hình"
            return
        }
        mediaProjection = proj
        proj.registerCallback(object : MediaProjection.Callback() {
            override fun onStop() {
                releaseVirtualDisplayOnly()
                handler.post {
                    miniStatus.text = "Đã tắt quyền chụp — mở lại app để bật"
                }
            }
        }, handler)
        createVirtualDisplay()
    }

    private fun createVirtualDisplay() {
        val proj = mediaProjection ?: return
        releaseVirtualDisplayOnly()
        computeCaptureSize()
        val reader = ImageReader.newInstance(capWidth, capHeight, PixelFormat.RGBA_8888, 2)
        imageReader = reader
        virtualDisplay = proj.createVirtualDisplay(
            "TFT_AI_Pro_Capture",
            capWidth,
            capHeight,
            capDpi,
            DisplayManager.VIRTUAL_DISPLAY_FLAG_AUTO_MIRROR,
            reader.surface,
            null,
            handler
        )
    }

    override fun onConfigurationChanged(newConfig: Configuration) {
        super.onConfigurationChanged(newConfig)
        if (mediaProjection != null) {
            createVirtualDisplay()
        }
    }

    private fun triggerVisionScan() {
        if (busyScanning) return
        val reader = imageReader
        if (reader == null) {
            miniStatus.text = "Chưa có khung hình — thử lại"
            return
        }
        busyScanning = true
        miniStatus.text = "Đang soi Vision Pro..."

        // Tạm ẩn cửa sổ nổi 120ms để ảnh chụp bàn đấu TFT sạch hoàn toàn không bị HUD che!
        val wasExpanded = hudExpanded
        rootLayout.visibility = View.INVISIBLE
        handler.postDelayed({
            worker.execute {
                try {
                    val img = reader.acquireLatestImage()
                    handler.post {
                        rootLayout.visibility = View.VISIBLE
                        if (wasExpanded) webPanel.visibility = View.VISIBLE
                    }
                    if (img == null) {
                        handler.post { miniStatus.text = "Chưa bắt được ảnh, bấm Soi lại" }
                        return@execute
                    }
                    val jpegBytes = img.use { image ->
                        val plane = image.planes[0]
                        val buf = plane.buffer
                        val pixelStride = plane.pixelStride
                        val rowStride = plane.rowStride
                        val rowPadding = rowStride - pixelStride * capWidth
                        val rawBmp = Bitmap.createBitmap(
                            capWidth + rowPadding / pixelStride,
                            capHeight,
                            Bitmap.Config.ARGB_8888
                        )
                        rawBmp.copyPixelsFromBuffer(buf)
                        val cleanBmp = if (rowPadding == 0) {
                            rawBmp
                        } else {
                            Bitmap.createBitmap(rawBmp, 0, 0, capWidth, capHeight)
                        }
                        val out = ByteArrayOutputStream()
                        cleanBmp.compress(Bitmap.CompressFormat.JPEG, 76, out)
                        if (cleanBmp !== rawBmp) cleanBmp.recycle()
                        rawBmp.recycle()
                        out.toByteArray()
                    }
                    val jsonStr = PythonBackend.submitFrame(jpegBytes, forceSmart = true)
                    val obj = JSONObject(jsonStr)
                    val displayLine = if (obj.optBoolean("ok")) {
                        val comp = obj.optString("comp", "-")
                        val act = obj.optString("action", "SAVE")
                        val buyArr = obj.optJSONArray("buy")
                        val buys = mutableListOf<String>()
                        if (buyArr != null) {
                            for (i in 0 until minOf(3, buyArr.length())) buys.add(buyArr.optString(i))
                        }
                        val buyStr = if (buys.isNotEmpty()) " · Mua: ${buys.joinToString(",")}" else ""
                        val ms = obj.optInt("latency_ms", 0)
                        "$comp [$act]$buyStr (${ms}ms)"
                    } else {
                        "Lỗi: ${obj.optString("error", "Không rõ")}"
                    }
                    handler.post {
                        miniStatus.text = displayLine
                        if (hudExpanded) webPanel.reload()
                    }
                } catch (e: Exception) {
                    handler.post {
                        rootLayout.visibility = View.VISIBLE
                        miniStatus.text = "Lỗi chụp: ${e.message?.take(42)}"
                    }
                } finally {
                    busyScanning = false
                }
            }
        }, 120L)
    }

    private fun dp(value: Int): Int = (value * resources.displayMetrics.density).roundToInt()

    private fun styledBtn(text: String, bgHex: String, onClick: () -> Unit): Button {
        return Button(this).apply {
            this.text = text
            textSize = 11f
            setTextColor(Color.WHITE)
            isAllCaps = false
            setPadding(dp(8), dp(4), dp(8), dp(4))
            minWidth = 0
            minimumWidth = 0
            minHeight = 0
            minimumHeight = 0
            background = GradientDrawable().apply {
                setColor(Color.parseColor(bgHex))
                cornerRadius = dp(8).toFloat()
            }
            setOnClickListener { onClick() }
        }
    }

    @SuppressLint("SetJavaScriptEnabled", "ClickableViewAccessibility")
    private fun createFloatingView() {
        rootLayout = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(dp(6), dp(5), dp(6), dp(5))
            background = GradientDrawable().apply {
                setColor(Color.parseColor("#E60F172A"))
                setStroke(dp(1), Color.parseColor("#38BDF8"))
                cornerRadius = dp(12).toFloat()
            }
        }

        val topBar = LinearLayout(this).apply {
            orientation = LinearLayout.HORIZONTAL
            gravity = Gravity.CENTER_VERTICAL
        }

        val dragHandle = TextView(this).apply {
            text = "≡ TFT"
            textSize = 12f
            setTextColor(Color.parseColor("#38BDF8"))
            setPadding(dp(4), dp(2), dp(8), dp(2))
        }

        val btnScan = styledBtn("Soi Vision", "#6D28D9") { triggerVisionScan() }
        val btnHud = styledBtn("HUD", "#0284C7") { toggleHudPanel() }
        val btnClose = styledBtn("✕", "#991B1B") { stopSelf() }

        val spacer = View(this)
        topBar.addView(dragHandle)
        topBar.addView(btnScan, LinearLayout.LayoutParams(LinearLayout.LayoutParams.WRAP_CONTENT, LinearLayout.LayoutParams.WRAP_CONTENT).apply { marginEnd = dp(4) })
        topBar.addView(btnHud, LinearLayout.LayoutParams(LinearLayout.LayoutParams.WRAP_CONTENT, LinearLayout.LayoutParams.WRAP_CONTENT).apply { marginEnd = dp(4) })
        topBar.addView(spacer, LinearLayout.LayoutParams(dp(4), 1))
        topBar.addView(btnClose)

        miniStatus = TextView(this).apply {
            text = "Đang khởi động lõi AI..."
            textSize = 11f
            setTextColor(Color.parseColor("#E2E8F0"))
            maxLines = 2
            setPadding(dp(4), dp(3), dp(4), dp(2))
        }

        webPanel = WebView(this).apply {
            visibility = View.GONE
            setBackgroundColor(Color.parseColor("#0B1120"))
            settings.javaScriptEnabled = true
            settings.domStorageEnabled = true
            webViewClient = WebViewClient()
            webChromeClient = WebChromeClient()
        }

        rootLayout.addView(topBar)
        rootLayout.addView(miniStatus)
        rootLayout.addView(webPanel, LinearLayout.LayoutParams(dp(340), dp(260)).apply { topMargin = dp(4) })

        val overlayType = if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
            WindowManager.LayoutParams.TYPE_APPLICATION_OVERLAY
        } else {
            @Suppress("DEPRECATION")
            WindowManager.LayoutParams.TYPE_PHONE
        }

        hudParams = WindowManager.LayoutParams(
            WindowManager.LayoutParams.WRAP_CONTENT,
            WindowManager.LayoutParams.WRAP_CONTENT,
            overlayType,
            WindowManager.LayoutParams.FLAG_NOT_FOCUSABLE or WindowManager.LayoutParams.FLAG_NOT_TOUCH_MODAL,
            PixelFormat.TRANSLUCENT
        ).apply {
            gravity = Gravity.TOP or Gravity.START
            x = dp(12)
            y = dp(42)
        }

        var initX = 0
        var initY = 0
        var touchX = 0f
        var touchY = 0f
        dragHandle.setOnTouchListener { _, ev ->
            when (ev.action) {
                MotionEvent.ACTION_DOWN -> {
                    initX = hudParams.x
                    initY = hudParams.y
                    touchX = ev.rawX
                    touchY = ev.rawY
                    true
                }
                MotionEvent.ACTION_MOVE -> {
                    val dx = (ev.rawX - touchX).roundToInt()
                    val dy = (ev.rawY - touchY).roundToInt()
                    if (abs(dx) > 2 || abs(dy) > 2) {
                        hudParams.x = initX + dx
                        hudParams.y = initY + dy
                        windowManager.updateViewLayout(rootLayout, hudParams)
                    }
                    true
                }
                else -> false
            }
        }

        windowManager.addView(rootLayout, hudParams)
    }

    private fun toggleHudPanel() {
        hudExpanded = !hudExpanded
        webPanel.visibility = if (hudExpanded) View.VISIBLE else View.GONE
        hudParams.flags = if (hudExpanded) {
            WindowManager.LayoutParams.FLAG_NOT_TOUCH_MODAL
        } else {
            WindowManager.LayoutParams.FLAG_NOT_FOCUSABLE or WindowManager.LayoutParams.FLAG_NOT_TOUCH_MODAL
        }
        windowManager.updateViewLayout(rootLayout, hudParams)
    }

    private fun releaseVirtualDisplayOnly() {
        try { virtualDisplay?.release() } catch (_: Exception) {}
        virtualDisplay = null
        try { imageReader?.close() } catch (_: Exception) {}
        imageReader = null
    }

    private fun releaseProjection() {
        releaseVirtualDisplayOnly()
        try { mediaProjection?.stop() } catch (_: Exception) {}
        mediaProjection = null
    }

    override fun onDestroy() {
        releaseProjection()
        try { windowManager.removeView(rootLayout) } catch (_: Exception) {}
        worker.shutdownNow()
        super.onDestroy()
    }
}
