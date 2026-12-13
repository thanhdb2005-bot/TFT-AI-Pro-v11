# Hướng dẫn đóng gói ra `.exe` (Windows) & `.apk` (Android)

## Cách 1: Build tự động cả `.exe` và `.apk` bằng GitHub Actions (Khuyên dùng — không cần cài Android Studio)
1. Tạo 1 kho lưu trữ **Private** mới trên GitHub (ví dụ `tft-ai-pro`).
2. Giải nén toàn bộ thư mục `TFT-AI-Pro-v11/` và đẩy lên repo (nhớ **không** đẩy file `data/config.json` nếu bạn đã dán API Key thật vào đó!).
3. Mở repo trên trình duyệt → chọn tab **Actions** → chọn workflow **Build Windows EXE & Android APK** → bấm **Run workflow**.
4. Chờ khoảng 5–8 phút để hoàn tất, kéo xuống mục **Artifacts** tải về:
   - `TFT-AI-Pro-v11-Lite.exe` (siêu nhẹ ~25–35 MB, thuần Vision-LLM + Overlay + Giọng nói)
   - `TFT-AI-Pro-v11-Full.exe` (đầy đủ OpenCV + RapidOCR offline + Vision-LLM)
   - `TFT-AI-Pro-v11-Android-arm64.apk` (cài trực tiếp lên điện thoại Android, không cần Termux/ADB/Root)

## Cách 2: Tự build `.exe` ngay trên máy tính Windows (không cần GitHub)
1. Giải nén `TFT-AI-Pro-v11/`, chạy `1-Cai-dat.bat` (1 lần duy nhất).
2. Chạy `8-Dong-goi-EXE.bat` và chọn `1` (Lite), `2` (Full) hoặc `3` (Cả hai).
3. Lấy file `.exe` trong thư mục `dist\`.
4. *(Tùy chọn tạo file cài đặt `Setup.exe`)*: Mở `installer\TFT-AI-Pro-Setup.iss` bằng **Inno Setup 6** và bấm **Compile**.

### Mẹo dùng file `.exe` độc lập (Portable)
- Khi chạy `.exe`, thư mục `data\` (chứa API Key, cache MetaTFT, lịch sử ván đấu, tọa độ) được tự động tạo và lưu **bên cạnh file `.exe`**, không bị mất khi tắt app.
- Lệnh tích hợp sẵn bên trong `.exe`:
  - `TFT-AI-Pro-v11-Full.exe --paste-key` → dán nhanh API Key từ Clipboard.
  - `TFT-AI-Pro-v11-Full.exe --calibrate` → mở trình căn chỉnh tọa độ 10 điểm.
  - `TFT-AI-Pro-v11-Full.exe --profile vanguard_safe_pro --dry-run` → bật Overlay mũi tên 1→2→3 + Giọng nói.

## Cách 3: Tự build `.apk` bằng Android Studio trên PC
1. Cài **Python 3.13** và **Android Studio** (có Android SDK 35 + JDK 17).
2. Mở thư mục `android_app/` trong Android Studio → chờ Gradle đồng bộ (tự kéo Chaquopy 17.2.0 và sao chép mã nguồn Python từ thư mục cha).
3. Chọn **Build → Build Bundle(s) / APK(s) → Build APK(s)**.
4. Cài file `android_app/app/build/outputs/apk/debug/app-debug.apk` sang điện thoại (cho phép cài ứng dụng từ nguồn không xác định).
5. Mở app → sang **Tab 5** dán API Key Google AI Studio → bấm **Áp dụng Bộ não** → bấm nút **Bật HUD nổi + Soi game** trên thanh trên cùng → cấp quyền hiển thị trên ứng dụng khác + đồng ý chia sẻ màn hình → mở game **TFT Mobile** và bấm **Soi Vision** bất cứ lúc nào!
