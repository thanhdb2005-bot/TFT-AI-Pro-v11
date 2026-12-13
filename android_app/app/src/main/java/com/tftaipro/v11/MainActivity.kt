package com.tftaipro.v11

import android.Manifest
import android.annotation.SuppressLint
import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import android.graphics.Color
import android.graphics.drawable.GradientDrawable
import android.media.projection.MediaProjectionManager
import android.net.Uri
import android.os.Build
import android.os.Bundle
import android.provider.Settings
import android.view.Gravity
import android.webkit.WebChromeClient
import android.webkit.WebView
import android.webkit.WebViewClient
import android.widget.Button
import android.widget.LinearLayout
import android.widget.TextView
import android.widget.Toast
import androidx.activity.result.contract.ActivityResultContracts
import androidx.appcompat.app.AppCompatActivity
import androidx.core.content.ContextCompat
import java.util.concurrent.Executors
import kotlin.math.roundToInt

class MainActivity : AppCompatActivity() {

    private lateinit var statusLabel: TextView
    private lateinit var webView: WebView
    private val worker = Executors.newSingleThreadExecutor()

    private val notifPermLauncher = registerForActivityResult(
        ActivityResultContracts.RequestPermission()
    ) { /* tùy chọn hiển thị notification nền */ }

    private val captureLauncher = registerForActivityResult(
        ActivityResultContracts.StartActivityForResult()
    ) { res ->
        if (res.resultCode == RESULT_OK && res.data != null) {
            val svcIntent = Intent(this, FloatingHudService::class.java).apply {
                putExtra(FloatingHudService.EXTRA_RESULT_CODE, res.resultCode)
                putExtra(FloatingHudService.EXTRA_RESULT_DATA, res.data)
            }
            ContextCompat.startForegroundService(this, svcIntent)
            Toast.makeText(this, "Đã bật HUD nổi! Giờ mở game TFT và bấm nút Soi Vision.", Toast.LENGTH_LONG).show()
            moveTaskToBack(true)
        } else {
            Toast.makeText(this, "Bạn đã từ chối quyền chụp màn hình. Vẫn có thể dùng Web HUD thủ công bên dưới.", Toast.LENGTH_LONG).show()
        }
    }

    private fun dp(v: Int): Int = (v * resources.displayMetrics.density).roundToInt()

    private fun makeBtn(label: String, bgHex: String, onClick: () -> Unit): Button {
        return Button(this).apply {
            text = label
            textSize = 12f
            isAllCaps = false
            setTextColor(Color.WHITE)
            setPadding(dp(10), dp(7), dp(10), dp(7))
            background = GradientDrawable().apply {
                setColor(Color.parseColor(bgHex))
                cornerRadius = dp(8).toFloat()
            }
            setOnClickListener { onClick() }
        }
    }

    @SuppressLint("SetJavaScriptEnabled")
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)

        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU) {
            if (ContextCompat.checkSelfPermission(this, Manifest.permission.POST_NOTIFICATIONS) != PackageManager.PERMISSION_GRANTED) {
                notifPermLauncher.launch(Manifest.permission.POST_NOTIFICATIONS)
            }
        }

        val root = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setBackgroundColor(Color.parseColor("#0B1120"))
        }

        val bar = LinearLayout(this).apply {
            orientation = LinearLayout.HORIZONTAL
            gravity = Gravity.CENTER_VERTICAL
            setPadding(dp(10), dp(8), dp(10), dp(8))
            setBackgroundColor(Color.parseColor("#131C31"))
        }

        val btnStartHud = makeBtn("Bật HUD nổi + Soi game", "#16A34A") { startOverlayFlow() }
        val btnStopHud = makeBtn("Tắt HUD", "#B91C1C") {
            stopService(Intent(this, FloatingHudService::class.java))
            Toast.makeText(this, "Đã tắt HUD nổi.", Toast.LENGTH_SHORT).show()
        }
        val btnReload = makeBtn("Tải lại", "#0284C7") { webView.loadUrl(PythonBackend.currentUrl()) }

        bar.addView(btnStartHud, LinearLayout.LayoutParams(0, LinearLayout.LayoutParams.WRAP_CONTENT, 1.8f).apply { marginEnd = dp(6) })
        bar.addView(btnStopHud, LinearLayout.LayoutParams(0, LinearLayout.LayoutParams.WRAP_CONTENT, 0.9f).apply { marginEnd = dp(6) })
        bar.addView(btnReload, LinearLayout.LayoutParams(0, LinearLayout.LayoutParams.WRAP_CONTENT, 0.8f))

        statusLabel = TextView(this).apply {
            text = "Đang khởi động lõi Python TFT-AI-Pro v11..."
            textSize = 11f
            setTextColor(Color.parseColor("#94A3B8"))
            setPadding(dp(12), dp(4), dp(12), dp(4))
        }

        webView = WebView(this).apply {
            setBackgroundColor(Color.parseColor("#0B1120"))
            settings.javaScriptEnabled = true
            settings.domStorageEnabled = true
            webViewClient = WebViewClient()
            webChromeClient = WebChromeClient()
        }

        root.addView(bar)
        root.addView(statusLabel)
        root.addView(webView, LinearLayout.LayoutParams(LinearLayout.LayoutParams.MATCH_PARENT, 0, 1f))
        setContentView(root)

        worker.execute {
            val url = PythonBackend.ensureStarted(this)
            runOnUiThread {
                statusLabel.text = "Sẵn sàng ($url) · Dán API Key ở Tab 5, rồi bấm Bật HUD nổi"
                webView.loadUrl(url)
            }
        }
    }

    private fun startOverlayFlow() {
        if (!Settings.canDrawOverlays(this)) {
            Toast.makeText(this, "Hãy bật quyền 'Hiển thị trên ứng dụng khác' cho TFT-AI-Pro v11 rồi quay lại.", Toast.LENGTH_LONG).show()
            val intent = Intent(Settings.ACTION_MANAGE_OVERLAY_PERMISSION, Uri.parse("package:$packageName"))
            startActivity(intent)
            return
        }
        val mgr = getSystemService(Context.MEDIA_PROJECTION_SERVICE) as MediaProjectionManager
        captureLauncher.launch(mgr.createScreenCaptureIntent())
    }

    override fun onDestroy() {
        worker.shutdownNow()
        super.onDestroy()
    }
}
