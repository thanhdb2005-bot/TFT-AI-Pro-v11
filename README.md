# TFT-AI-Pro v11 (Vanguard-Safe Ultimate) — Bộ não Chiến thuật Lai (Windows + Android | Cố vấn + Tự chơi Độc lập)

Nâng cấp toàn diện từ mô hình gốc `34306/LLM_TFT` (`TFT-Qwen3-0.6B`) bằng kiến trúc **4 tầng** để đạt độ thông minh tối đa, bám sát Meta sống và hoạt động mượt trên cả **Windows PC** lẫn **Android**:

1. **Tầng 1 — MetaHub (`core/meta_fetcher.py`):** Tự động kéo dữ liệu sống từ **MetaTFT API**, **TFTactics**, **Riot Data Dragon** (song ngữ Anh–Việt) kèm bảng công thức 36 món đồ và bộ dữ liệu chuẩn Set 19 dự phòng offline.
2. **Tầng 2 — TacticalEngine & MatchMemory (`core/tactical_engine.py`, `core/memory.py`):**
   - Chấm điểm đội hình theo tướng sở hữu (2★/3★), đồ sẵn + đồ ghép được từ mảnh chờ, lõi công nghệ và độ mạnh Meta.
   - Phát hiện bị tranh bài (`contested`) để tự động đề xuất xoay bài (pivot) sang đội hình chung khung đồ.
   - **Khóa Carry & khung bài xuyên suốt ván đấu**, chấm dứt hoàn toàn lỗi vòng trước mua, vòng sau bán của mô hình `0.6B`.
   - Tính toán kinh tế chính xác (mốc lãi 50v, Slow Roll 5/6/7, Fast 8/9, chế độ xả tiền cứu máu khi HP tụt sâu), tự ghép đồ BIS và xếp đội hình trên lưới lục giác **4×7**.
3. **Tầng 3 — Multi-Backend LLM + Meta-RAG (`core/llm_client.py`):** Tương thích trực tiếp với `TFT-Qwen3-0.6B`, nâng cấp dễ dàng lên **`Qwen3-4B` / `Qwen3-8B`** (Ollama / LM Studio / `llama-server`) hoặc API OpenAI-compatible (Gemini / DeepSeek). Vẫn chạy tốt 100% ở chế độ `Tactical-only` (<5ms) ngay cả khi tắt LLM.
4. **Tầng 4 — Strict Validator (`core/validator.py`):** Hậu kiểm mọi JSON AI trả về — chặn mua tướng không có trong shop, chặn bán nhầm carry/tướng 2★/tướng cầm đồ, chặn `save` khi máu sắp chết.











## Đóng gói `.exe` (Windows) & `.apk` (Android) dễ cài đặt
Xem hướng dẫn chi tiết từng bước tại **`installer/BUILD_GUIDE.md`**:
- **Lưu dữ liệu bền vững (`core/config.py`):** Hỗ trợ chế độ Portable cho PyInstaller `--onefile` (tự tạo `data/` cạnh file `.exe`, tự lùi về `%LOCALAPPDATA%\TFT-AI-Pro\data` nếu cài trong `Program Files`) và biến môi trường `TFT_AI_DATA_DIR` cho Android APK (tự chép file JSON mặc định, không ghi đè API Key).
- **Windows `.exe` (`tools/build_exe.py`, `8-Dong-goi-EXE.bat`, `installer/TFT-AI-Pro-Setup.iss`):** Hỗ trợ 2 bản **Lite** (~25–35 MB, thuần Vision-LLM) và **Full** (đầy đủ OpenCV + RapidOCR với `--collect-all rapidocr_onnxruntime`), loại trừ hoàn toàn `pyautogui` / `keyboard` / `pynput`. Tích hợp sẵn cờ `--paste-key`, `--calibrate` ngay trong file `.exe`.
- **Android `.apk` độc lập (`android_app/`, `android_bridge.py`):** Ứng dụng Kotlin nhúng Python 3.13 qua **Chaquopy 17.2.0** (chỉ cần `requests` thuần Python, tương thích trang nhớ 16 KB Android 15/16), chụp màn hình game TFT Mobile trực tiếp qua **MediaProjection API** và hiển thị **HUD WebView nổi** — **không cần Termux, không cần Root, không cần ADB**.
- **Build tự động trên mây (`.github/workflows/build-release.yml`):** Đẩy lên GitHub Private repo → bấm **Run workflow** ở tab Actions để nhận cả `Lite.exe`, `Full.exe` và `Android-arm64.apk`.

## Nâng cấp v11: Toàn bộ tính năng Pro (MetaTFT / Blitz / OP.GG) + Chuyên sâu Mùa 19 (100% Vanguard-Safe)
- **Matchmaking Tracker (`core/matchmaking.py`):** Theo dõi vòng xoay 7 đối thủ, tự khoanh đúng 3 nhà sắp gặp (loại 4 nhà gần nhất khi còn 8 người, tự reset khi có người bị loại) + ghi chú scout (`left/right`, `backline_jumper`, `aoe_cc`, `corner_beam`) dẫn hướng xếp bài khắc chế.
- **Shop 4 màu + Bể tướng cả 5 ô (`core/tactical_engine.py`, `core/odds_calc.py`, `ui/clickthrough_overlay.py`):** Vàng (`LÊN 2★/3★`), Xanh lá (`CORE`), Xanh ngọc (`+Mốc Tộc/Hệ`, tự ẩn từ cấp 9), Tím (`XOAY`), Cam vàng (`★ NHẠC CỤ` Baron Nashor) kèm nhãn số bản sao còn lại (`7/10`) trên góc cả 5 thẻ Shop. Hỗ trợ trần **Cấp 11** (*Gu Feng 4*).
- **Chốt lãi (Sell-to-Interest), Chuỗi thắng/thua & Bảng XP:** Tính chính xác số vàng thiếu tới mốc `10/20/30/40/50`, gợi ý tướng 1★ rác an toàn để bán, toán thưởng chuỗi `+1/+2/+3v` (bảo vệ Open Fort / chuỗi thua Stage 2) và tiến độ XP chuẩn tempo.
- **Lõi công nghệ theo vòng (`2-1`/`3-2`/`4-2`), Chống trùng hiệu ứng đồ & Item Delta (`core/items_intel.py`):** Ưu tiên kinh tế/Ấn ở 2-1, ép giao tranh ở 4-2 (phạt lõi kinh tế thứ 2–3); chống trùng Giảm hồi máu / Xuyên giáp / Xuyên kháng phép; gợi ý món thay thế linh hoạt theo Delta & Early Slam khi ôm ≥ 4 mảnh ở Stage 2–3.
- **Team Planner Code 1-click + Mã Kép Dual-Line + Team Builder (`core/team_planner.py`):** Copy mã đội hình `#1` hoặc Mã Kép `#1+#2` dán thẳng vào Team Planner gốc của Riot; nhập/lưu bài tủ vào `data/custom_meta.json`.
- **Anvil / Emblem / Spatula / Frying Pan Solver (`core/anvil_solver.py`):** Mô phỏng và xếp hạng 2–4 lựa chọn trong Đe trang bị / Hòm Ấn.
- **Chuyên sâu Mùa 19 (`core/set19_mechanics.py`, `data/set19_unlockables.json`):** 17 luật Unlockable chi tiết nạp sẵn (mở rộng tự do trong JSON), cảnh báo khóa chéo *K/DA Akali* vs *True Damage Akali*, chế độ *Baron Nashor* (*Mystical Instruments*), nhắc *Giáp Lưới* mở *Alistar* cấp 7, nhánh *Xayah / Gu Feng*, cố vấn *True Damage A-Side/B-Side* & *Heartsteel Bias*, và đánh dấu ô **Beach Pop / Spotlight Hex** trên lưới 4×7.
- **Fast Roll-Down Mode (`core/brain_router.py`):** Tự phát hiện xả vàng bấm D nhanh (thụ động qua biến thiên `gold`, không hook phím) → tạm dừng LLM, tô Shop `<30ms`.
- **Lộ trình 3 giai đoạn, Sức mạnh bàn đấu / Win% / Cap Gap, Pin Comp + Pivot Diff, Bảng nổ hũ (`F4`), Nhãn Buff/Nerf sau bản vá, Leak Detector đa trận (`core/leak_detector.py`), Soi sảnh Riot Official API tùy chọn (`core/lobby_scout.py`), Hồ sơ `low_ram_minimal` và Đóng gói `.exe` 1 file (`8-Dong-goi-EXE.bat`).**

## Nâng cấp v10: Kiến trúc 100% Vanguard-Safe + Sửa toàn bộ 8 lỗi v9 + 6 Sáng kiến mới
### Bảo vệ tài khoản tuyệt đối trước Riot Vanguard (`core/vanguard_guard.py`)
- **Zero Input Injection:** Không cài đặt và không gọi `pyautogui` / `SendInput` trên Windows. Mọi chế độ PC đều chạy ở chế độ **Cố vấn Đọc-Chỉ (Read-Only Companion)** giống MetaTFT / Blitz.
- **Zero Memory Read / Zero DLL Hook:** Chỉ dùng chụp màn hình chuẩn OS (`mss`) và cửa sổ phủ Tkinter xuyên chuột bên ngoài tiến trình game.
- **Passive Scout (`F5`):** Không tự bấm phím `1`/`3`/`Space`; bạn tự xem nhà đối thủ rồi bấm `F5` để Vision-LLM phân tích thụ động.

### 8 lỗi đã khắc phục triệt để + 6 sáng kiến cốt lõi
1. **Windows Per-Monitor v2 DPI Awareness (`vision/dpi.py`):** Khớp tọa độ tuyệt đối ở mọi mức Zoom màn hình (100%/125%/150%/175%).
2. **Sửa triệt để `6-Dan-API-Key-Tu-Clipboard.bat`** qua `tools/paste_api_key.py` + cách ly môi trường ảo `.venv` trong `1-Cai-dat.bat`.
3. **Lưới bàn đấu phối cảnh hình thang 3D (`vision/coords.py`) + Trình Căn chỉnh 4 Điểm (`7-Can-chinh-Toa-do.bat` / `tools/calibrate_wizard.py`).**
4. **Lọc ô trống bằng thanh máu (`vision_board_hp_prefilter`) + Cache template đã resize (`vision/template_matcher.py`)** giảm ~75% CPU.
5. **Hybrid State Ledger (`core/state_ledger.py`):** Áp dụng `observed_board` từ Vision-LLM vào `GameState` + tự hợp nhất tướng lên 2★; sửa lỗi đảo ngược vị trí khi hoán đổi 2 tướng trên sàn (`virtual_slots`).
6. **Hypergeometric Roll & Pool Calculator (`core/odds_calc.py`):** Tính xác suất roll Carry 2★/3★ chính xác (<1ms, 0 API) + cảnh báo cạn bể tướng.
7. **CommunityDragon Dynamic Sync (`core/cdragon_sync.py`):** Tự động kéo tướng, giá vàng, tộc/hệ + mốc kích hoạt, lõi và đồ Ánh Sáng mới nhất của mọi bản vá.
8. **Trợ lý Giọng nói & Âm báo (`ui/voice_assistant.py`, phím `F10`) + Hộp cát Replay Offline (`core/replay_sandbox.py`, `tools/replay_match.py`).**

## Nâng cấp v9: Sửa toàn bộ 8 lỗi thực chiến + Bổ sung 6 tính năng Pro
### Các lỗi đã sửa dứt điểm
1. **Chống cháy quota API (`core/quota_guard.py`):** Thêm State-Diff Cache (không gọi lại Gemini khi trạng thái bàn đấu/shop không đổi) + giãn nhịp tự động (15s → 30s → 60s) khi gặp `HTTP 429`.
2. **Sửa lỗi Tự chơi bỏ qua đồ Ánh Sáng / Tạo tác (`controller/agent_loop.py`):** Kéo lắp 1 mảnh chuẩn xác cho đồ Ánh Sáng / Tạo tác lên đúng vị trí Carry/Tank đang đứng trên sàn.
3. **Sửa lỗi mất `augment_rerolls` trong `core/validator.py`:** Bảo toàn hoàn chỉnh gợi ý roll lõi từ cả `TacticalEngine` lẫn Vision-LLM.
4. **Sửa lỗi kẹt sân khi đổi quân (`units_out` ↔ `units_in`):** Kéo hoán đổi trực tiếp tướng lên ô của tướng cần rút (hoặc rút xuống hàng chờ trống trước).
5. **Sửa lỗi bán tướng trên Windows:** Dùng `hover()` + phím `E` thay cho `click()` + `E` và luôn kiểm tra giá trị trả về của `driver` trước khi ghi log.
6. **Đồng bộ đầy đủ Mùa 19:** Tiêm `set19_summary` vào prompt Gemini và tự quét banner Opening Encounter ở vòng `1-x`/`2-1`.
7. **Bảo toàn `augment_rerolled_slots` và `MatchMemory`:** Giữ nguyên các ô lõi đã roll qua các khung hình, và chỉ reset `MatchMemory` khi về `lobby` (giữ nguyên ở màn `ended` để lưu Post-Match Autopsy chuẩn).
8. **Chuẩn hóa mã nguồn:** Đồng nhất nhãn `TFT-AI v9`, fallback `gemini-3-flash-preview` và bọc xử lý lỗi JSON HTTP 400 trong `web_dashboard.py`.

### 6 tính năng mới tích hợp
1. **Quota Guard & State-Diff Telemetry** hiển thị trực tiếp số request gọi và số lần Cache tiết kiệm trên Web HUD.
2. **Xem trước thao tác trực quan (Dry-Run Visual Preview):** Bật/tắt 1 nút để vẽ mũi tên đánh số `1 → 2 → 3` trực tiếp lên Overlay xuyên chuột mà không click thật.
3. **Tự kéo đổi vị trí trên sàn (Board Repositioning) + Tự xả 1 tướng 1★ rác khi hàng chờ đầy `>= 8` ô lúc Roll-Down.**
4. **Đọc bảng Tộc/Hệ bên trái (`traits_panel` OCR)** để cộng điểm kích hệ trong `TacticalEngine`.
5. **Carousel Vision (soi vòng Đi chợ X-4) + Tự dùng vật phẩm tiêu hao (`Champion Duplicator` & `Magnetic Remover`).**
6. **Hồ sơ cấu hình 1-click (`pc_autoplay`, `pc_advisor_lite`, `quota_saver`)** ngay trên Web HUD và dòng lệnh `--profile`.

## Nâng cấp v8: Augment Vision & Tự động Roll Lõi Công Nghệ
- **Nhận diện trực tiếp màn hình chọn 3 Lõi (`vision/ocr_reader.py`, `core/llm_client.py`):** Tự phát hiện màn hình chọn Lõi ngay cả khi tên lõi mới chưa có trong từ điển (qua 3 nút roll vàng bên dưới thẻ) và gửi thẳng ảnh màn hình cho **Smart Vision-LLM** đọc trọn tên + mô tả hiệu ứng của cả 3 thẻ lõi.
- **Đánh giá & Roll Lõi thông minh (`core/tactical_engine.py`, `controller/agent_loop.py`):**
  - Nếu các lõi hiện tại yếu (hạng B/C) hoặc lệch bài (ví dụ ra lõi reroll khi đang chơi Fast 8/9), hệ thống tự chỉ định các ô cần bấm **Roll lại lõi (`augment_rerolls`)**.
  - Ở chế độ **Tự chơi**, bot tự click nút roll dưới đúng thẻ lõi đó → đợi 0,45 giây → **chụp lại màn hình mới gửi Vision-LLM đánh giá tiếp** bộ lõi vừa đổi rồi mới bấm chọn lõi tối ưu nhất (không bao giờ roll lại ô đã từng roll).
  - Ở chế độ **Cố vấn**, lớp phủ xuyên chuột khoanh viền **xanh dương đứt nét (`↻ ROLL LẠI LÕI #...`)** quanh thẻ lõi nên roll và viền **vàng** quanh lõi nên chốt.

## Nâng cấp v7: Cơ chế TFT Mùa 19 + Roll-down thông minh + Patch Watcher
1. **Theo dõi Unlockable & Opening Encounters Mùa 19 (`core/set19_mechanics.py`):** Hỗ trợ *Prismatic Tour*, *Beat Drop* (40 HP), *Lucky Treasures* (3-5), *Headliner* (4-6), *Superstar* — tự động điều chỉnh ngưỡng xả tiền cứu máu (`panic_hp_threshold`) và cảnh báo khi tướng mở khóa/tướng khung đang nằm ở hàng chờ chưa vào sân.
2. **Ưu tiên đồ Ánh Sáng (Radiant), Tạo tác & Nam châm tháo đồ (`core/meta_fetcher.py`, `core/tactical_engine.py`):** Tự động ưu tiên lắp đồ Ánh Sáng/Tạo tác cho Carry/Tank chính và nhắc sử dụng *Magnetic Remover* khi Carry đang đầy 3 slot đồ tạm.
3. **Roll-down thông minh từng nhịp (`controller/agent_loop.py`):** Khi ở chế độ Tự chơi và nhận lệnh `roll`, bot roll từng nhịp một, chụp & đọc ngay Shop mới sau mỗi lần bấm `D` để mua ngay tướng khung trúng bể, tránh roll mù tràn hàng chờ.
4. **Patch Watcher & Post-Match Autopsy (`core/meta_fetcher.py`, `core/match_history.py`):** Tự phát hiện bản vá mới từ Riot Data Dragon khi khởi động và tự chẩn đoán lý do thắng/thua (ví dụ *"Chết ôm 42v chưa roll cứu sân"*) mỗi khi lưu kết quả trận đấu.

## Tính năng Windows Pro mới tích hợp trong bản v6
1. **Bám cửa sổ game & Ngừng khi Alt-Tab (`vision/window_tracker.py`, `vision/capture.py`):** Tự định vị chính xác cửa sổ `League of Legends (TM) Client` (hỗ trợ Borderless, Windowed và đa màn hình), tự cộng offset tọa độ và khóa mọi click chuột ngay khi bạn Alt-Tab sang ứng dụng khác.
2. **Overlay trong suốt xuyên chuột (`ui/clickthrough_overlay.py`):** Dùng Win32 `WS_EX_LAYERED | WS_EX_TRANSPARENT` vẽ đè trực tiếp lên khung game TFT mà **không cản thao tác chuột** — khoanh viền xanh ô Shop nên mua, khoanh viền vàng Lõi công nghệ tối ưu và đánh dấu vị trí xếp quân 4×7. Tự ẩn ngay khi bạn Alt-Tab.
3. **Nhận diện trọn vòng đời trận đấu (`vision/lifecycle.py`):** Phân biệt `lobby`, `accept`, `loading`, `carousel`, `planning`, `augment`, `combat`, `ended` — không click thừa lúc đang Combat/Loading và tự reset bộ nhớ khi sang ván mới.
4. **Tự động Scout nhanh đối thủ (`controller/scouter.py`):** Tự đảo phím `1`/`3` ở các vòng mốc `3-1`, `4-1`, `4-5` (hoặc bấm phím **`F5`** / nút trên HUD) → chụp nhà địch gửi Vision-LLM đọc tướng tranh bài & góc carry địch → bấm `Space` quay về sân mình và tự đảo góc né carry.
5. **Nhường chuột thông minh (`controller/input_driver.py`):** Ở chế độ Tự chơi, ngay khi phát hiện bạn tự tay di chuột (>28px), bot tự nhường quyền điều khiển trong **5 giây** để không giằng co con trỏ.
6. **Tối ưu RAM & Debug Snapshot (`vision/debug_snapshot.py`):** Dọn RAM định kỳ giữ mức tiêu thụ thấp trên máy 16 GB RAM và tự lưu ảnh lỗi vào `data/debug/` (tự xoay vòng tối đa 20 ảnh).

## Những nâng cấp mới trong bản v5 (Hoàn thiện toàn diện tính năng)
1. **Sửa triệt để lỗi hiển thị tên đội hình MetaTFT** (tách sạch định dạng mới `{'name': 'DA_KDA19'...}` → `K/DA Lillia`, hợp nhất thêm `comps_stats` lấy đúng Avg Placement / Top 4% / Win% và đọc đúng Carry từ `builds`).
2. **Tối ưu mặc định cho Gemini 3.x (`gemini-3.5-flash-lite` + `gemini-3-flash-preview`):** Tăng sẵn `timeout` lên `18s / 25s`, `max_tokens: 1500`, bổ sung trường `"reason"` trong JSON để hiển thị lời giải thích `[AI]` rõ ràng ngay cả khi Gemini dùng native thinking, và hiện rõ mã lỗi HTTP trên Web HUD nếu gặp sự cố.
3. **3 công cụ Cố vấn tương tác trực tiếp trên Web HUD (không cần chỉnh JSON tay):**
   - **Hỏi Huấn luyện viên AI (Coach Chat):** Đặt bất kỳ câu hỏi tình huống nào ngay giữa trận.
   - **Chấm điểm nhanh 3 Lõi công nghệ:** Gõ tên 3 lõi (có gợi ý tự động) → xếp hạng & chọn lõi tối ưu theo bài đang đánh.
   - **Báo tranh bài nhanh & Mảnh đồ + Lịch sử ván đấu (Top 4% / Hạng TB).**
4. **Sẵn sàng test Tự chơi trên Windows PC:** Kích hoạt **Phím tắt toàn cục Windows** (`F6` Soi Vision, `F7` Đổi Cố vấn/Tự chơi, `F9` Tạm dừng, `F8` Dừng khẩn cấp — không cần cài thêm thư viện), hỗ trợ vòng đời trận (`accept`, `play_again`, `find_match`), và thêm file **`6-Dan-API-Key-Tu-Clipboard.bat`** tự dán khóa API an toàn.

## Nâng cấp v4: Vision-LLM Nhìn thẳng màn hình + Bộ não 2 tốc độ (Fast & Smart Router)
- **Bộ não đỉnh cao mặc định (`apex_gemini`):**
  - **Tầng Nhanh (vòng thường):** `gemini-3.5-flash-lite` (phản hồi ~0.8–1.5 giây, `reasoning_effort: low`, siêu nhẹ).
  - **Tầng Đỉnh Cao + Nhìn màn hình (vòng bước ngoặt):** `gemini-3.8-flash` (`reasoning_effort: medium` + đính kèm ảnh chụp bàn đấu JPEG 1280px ~100 KB). Tự động bật ở vòng chọn Lõi (`2-1`/`3-2`/`4-2`), mốc roll-down (`4-1`/`4-2`/`4-5`/`5-1`), khi máu `<= 35`, vừa mất `>= 14 HP`, bị tranh bài `>= 2` nhà, hoặc khi OCR/OpenCV đọc thiếu bàn đấu.
  - **Dự phòng 3 lớp không bao giờ treo trận:** `Smart Vision` → tự hạ xuống `Fast` nếu timeout → tự hạ về `Tactical Engine (<5ms)` nếu rớt mạng hoặc chưa nhập API key.
- **Đổi bộ não 1 cú click trên Web HUD (`http://127.0.0.1:8787`):**
  - `apex_gemini`: Đỉnh cao tốc độ + Vision (Google AI Studio — khuyên dùng cho cả Cố vấn và Tự chơi).
  - `ultra_gemini_pro`: Dùng `gemini-3.1-pro-preview` ở tầng quyết định (suy luận sâu nhất, hợp chế độ Cố vấn).
  - `openrouter_apex`: 1 key OpenRouter dùng đa model Cloud.
  - `offline_16gb_pro`: 100% Offline trên máy 16 GB RAM bằng Ollama (`qwen3:4b` + `qwen2.5vl:7b`).
  - `tactical_only`: Thuần toán học MetaTFT, 0ms, không cần API key.

## Nhận diện ảnh bằng OpenCV Template Matching (`vision/asset_downloader.py`, `vision/template_matcher.py`)
- **Tải icon trực tiếp từ Riot Data Dragon:** Bấm đúp **`2b-Tai-Icon-DataDragon.bat`** (hoặc bấm nút **Tải Icon Data Dragon** trên Web HUD, hoặc chạy `python main.py --sync-assets`). Toàn bộ icon tướng mùa mới nhất và trang bị sẽ được tải đa luồng vào `data/assets/champions/` và `data/assets/items/` kèm chỉ mục `manifest.json`.
- **Những vùng được OpenCV nhận diện tự động:**
  1. **Kho trang bị (10 ô):** So khớp đa tỷ lệ `cv2.TM_CCOEFF_NORMED` kết hợp đối chiếu **Histogram màu HSV** để phân biệt chính xác mảnh đồ và trang bị hoàn chỉnh.
  2. **Đồ đang gắn trên tướng (3 ô trên thanh máu):** Quét trực tiếp 3 slot đồ phía trên từng tướng trên sân/hàng chờ.
  3. **Chân dung 5 ô Shop:** Hợp nhất với OCR — nếu OCR đọc lệch tên tướng, OpenCV chân dung tự bổ sung.
  4. **Bàn đấu 4×7 & Hàng chờ 9 ô + Cấp sao (1★/2★/3★):** Tự phân tích màu huy hiệu sao (Đồng 1★ / Bạc 2★ / Vàng 3★) kết hợp đối chiếu mẫu.
- **Tăng độ chính xác cho mô hình 3D trên bàn đấu (tùy chọn):** Vì tướng trên sân là mô hình 3D còn icon Data Dragon là ảnh 2D, bạn có thể cắt thêm mẫu ảnh thực tế trong trận bằng `python tools/capture_templates.py --kind board --row 0 --col 3 --name Ekko`. Các mẫu trong `data/assets/custom_champions/` luôn được ưu tiên so khớp trước.

## Cách cài đặt & sử dụng trên Windows
1. Cài Python 3.10+ (tick **Add Python to PATH**).
2. Bấm đúp **`1-Cai-dat.bat`** để cài thư viện (`mss`, `pyautogui`, `rapidocr-onnxruntime`, `requests`, `pillow`).
3. Bấm đúp **`2-Cap-nhat-Meta.bat`** để tải dữ liệu MetaTFT / TFTactics / Riot Data Dragon mới nhất.
4. Mở game TFT (chế độ **Không viền / Borderless**), chạy `python tools/calibrate.py` để kiểm tra khung OCR trong `data/calibration_preview.png`.
5. Chọn chế độ chạy:
   - **`3-Chay-Co-van.bat`:** Chế độ **Chỉ cố vấn** (an toàn tuyệt đối, hiện HUD nổi + Web Dashboard tại `http://127.0.0.1:8787`).
   - **`4-Chay-Tu-choi-PC.bat`:** Chế độ **Tự chơi độc lập cả ván** (có nút chuyển nóng qua lại giữa Cố vấn ↔ Tự chơi và Tạm dừng ngay trên HUD).

## Cách sử dụng trên Android (2 cách)
- **Cách 1 — Điều khiển từ PC qua ADB (Khuyên dùng, không cần Root, chạy được cả máy thật lẫn LDPlayer/BlueStacks):**
  1. Bật **USB Debugging** trên điện thoại (hoặc kết nối Wi-Fi ADB: `adb connect <IP>:5555`).
  2. Chạy `python tools/calibrate.py --platform android_adb` để xem khung tọa độ trong `data/calibration_preview.png`.
  3. Bấm đúp **`5-Chay-Android-ADB.bat`**, mở `http://127.0.0.1:8787` và bật chế độ **Chỉ cố vấn** hoặc **Tự chơi cả ván**.
- **Cách 2 — Chạy trực tiếp 100% trên điện thoại Android (Termux):**
  1. Cài Termux (từ F-Droid), chép thư mục `TFT-AI-Pro-v2` vào máy và chạy `bash android/setup_termux.sh`.
  2. Chạy `python main.py --platform android_local --mode advisor --no-overlay`, rồi mở Chrome vào `http://127.0.0.1:8787` ở chế độ cửa sổ nổi hoặc chia đôi màn hình.

## Kết nối AI LLM thông minh hơn (khuyên dùng cho PC 16 GB RAM)
- Cài **Ollama** rồi chạy `ollama run qwen3:4b` (hoặc chạy `llama-server -m tft-qwen3-0.6b-q8_0.gguf -c 2048 --port 8080`).
- Mở `data/config.json`, chỉnh `"llm_base_url"` (với Ollama là `"http://127.0.0.1:11434/v1/chat/completions"`) và `"llm_model": "qwen3:4b"`.

## Huấn luyện lại mô hình `.gguf` riêng trên Google Colab (tùy chọn)
1. Chạy `python training/generate_dataset.py --samples 5000` để sinh bộ dữ liệu chuẩn Meta mới nhất tại `data/tft_train_v2.jsonl`.
2. Tải `data/tft_train_v2.jsonl` và `training/colab_train_qwen3_tft.py` lên Google Colab (T4 GPU) để train LoRA cho `Qwen3-1.7B` hoặc `Qwen3-4B` và xuất thẳng ra file `.gguf`.
