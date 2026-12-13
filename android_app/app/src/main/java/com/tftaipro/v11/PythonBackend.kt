package com.tftaipro.v11

import android.content.Context
import com.chaquo.python.Python
import com.chaquo.python.android.AndroidPlatform
import java.io.File

object PythonBackend {
    @Volatile
    private var serverUrl: String = ""

    @Synchronized
    fun ensureStarted(context: Context, port: Int = 8787): String {
        if (serverUrl.isNotEmpty()) return serverUrl
        val appCtx = context.applicationContext
        val dataDir = File(appCtx.filesDir, "tft_data").apply { mkdirs() }
        val bundleDir = File(appCtx.filesDir, "tft_default_data").apply { mkdirs() }
        seedAssets(appCtx, "default_data", bundleDir)

        if (!Python.isStarted()) {
            Python.start(AndroidPlatform(appCtx))
        }
        val bridge = Python.getInstance().getModule("android_bridge")
        serverUrl = bridge.callAttr(
            "start_server",
            dataDir.absolutePath,
            bundleDir.absolutePath,
            port
        ).toString()
        return serverUrl
    }

    fun submitFrame(jpegBytes: ByteArray, forceSmart: Boolean = true): String {
        if (!Python.isStarted()) {
            return """{"ok":false,"error":"Python chưa khởi động"}"""
        }
        return try {
            val bridge = Python.getInstance().getModule("android_bridge")
            bridge.callAttr("submit_frame_jpeg", jpegBytes, forceSmart).toString()
        } catch (e: Exception) {
            val msg = (e.message ?: "Lỗi gọi Python").replace("\"", "'")
            """{"ok":false,"error":"$msg"}"""
        }
    }

    fun currentUrl(): String = serverUrl.ifEmpty { "http://127.0.0.1:8787" }

    private fun seedAssets(context: Context, assetDir: String, outDir: File) {
        val list = context.assets.list(assetDir) ?: return
        for (name in list) {
            val outFile = File(outDir, name)
            if (outFile.exists()) continue
            try {
                context.assets.open("$assetDir/$name").use { input ->
                    outFile.outputStream().use { output ->
                        input.copyTo(output)
                    }
                }
            } catch (_: Exception) {
                // Bỏ qua thư mục con hoặc file không đọc được
            }
        }
    }
}
