"""Giao diện Web HUD & Trung tâm Điều khiển v11 (100% Vanguard-Safe, chia tab gọn nhẹ cho Windows PC & Android)."""

import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any, Dict

from core.models import AugmentOption, GameState, ShopSlot, UnitState

HTML_PAGE = r"""<!DOCTYPE html>
<html lang="vi">
<head>
<meta charset="utf-8"/>
<meta name="viewport" content="width=device-width,initial-scale=1"/>
<title>TFT-AI-Pro v11 — Vanguard-Safe Pro Companion</title>
<style>
  :root { --bg:#0b1120; --card:#131c31; --line:#24324d; --txt:#e2e8f0; --muted:#94a3b8; --acc:#38bdf8; --ok:#22c55e; --warn:#f59e0b; --err:#ef4444; }
  * { box-sizing:border-box; font-family:system-ui,-apple-system,Segoe UI,Roboto,sans-serif; }
  body { margin:0; background:var(--bg); color:var(--txt); padding:10px; }
  .wrap { max-width:1160px; margin:0 auto; display:grid; gap:10px; }
  .top { display:flex; flex-wrap:wrap; align-items:center; justify-content:space-between; gap:8px; background:var(--card); border:1px solid var(--line); border-radius:12px; padding:10px 14px; }
  .brand { font-weight:700; font-size:17px; color:var(--acc); }
  .btns, .tabs { display:flex; flex-wrap:wrap; gap:6px; }
  button { border:1px solid var(--line); background:#1e293b; color:var(--txt); padding:7px 10px; border-radius:8px; cursor:pointer; font-weight:600; font-size:12px; }
  button.active-adv, button.tab-on { background:#0284c7; border-color:#38bdf8; color:#fff; }
  button.active-auto { background:#16a34a; border-color:#4ade80; color:#fff; }
  button.warn { background:#b45309; border-color:#f59e0b; color:#fff; }
  button.sm { padding:4px 8px; font-size:11px; }
  input, select, textarea { background:#0f172a; color:var(--txt); border:1px solid var(--line); border-radius:8px; padding:7px 9px; font-size:12px; }
  textarea { width:100%; min-height:92px; font-family:Consolas,monospace; }
  .tab-pane { display:none; gap:10px; }
  .tab-pane.show { display:grid; }
  .grid { display:grid; grid-template-columns:repeat(auto-fit,minmax(320px,1fr)); gap:10px; }
  .card { background:var(--card); border:1px solid var(--line); border-radius:12px; padding:12px; }
  h3 { margin:0 0 8px 0; font-size:13px; text-transform:uppercase; letter-spacing:.4px; color:var(--acc); }
  .kpi { display:flex; gap:6px; flex-wrap:wrap; margin-bottom:8px; }
  .pill { background:#0f172a; border:1px solid var(--line); border-radius:8px; padding:5px 8px; font-size:12px; }
  .badge { display:inline-block; padding:2px 7px; border-radius:999px; font-size:11px; font-weight:700; }
  .b-save { background:#1e3a8a; color:#93c5fd; }
  .b-level { background:#14532d; color:#86efac; }
  .b-roll { background:#7c2d12; color:#fdba74; }
  .b-BUFF { background:#14532d; color:#4ade80; }
  .b-NERF { background:#7f1d1d; color:#fca5a5; }
  .b-NEW { background:#581c87; color:#e9d5ff; }
  .warn-box { background:#451a03; border:1px solid #f59e0b; color:#fde68a; padding:6px 9px; border-radius:8px; margin-bottom:6px; font-size:12px; }
  .comp-row { padding:8px; border:1px solid var(--line); border-radius:8px; margin-bottom:6px; background:#0f172a; font-size:12px; }
  .shop-row { display:grid; grid-template-columns:repeat(5,1fr); gap:6px; margin-top:6px; }
  .shop-card { border:2px solid var(--line); border-radius:8px; padding:6px; background:#0f172a; font-size:11px; text-align:center; }
  .board { display:grid; grid-template-columns:repeat(7,1fr); gap:4px; margin-top:6px; }
  .hex { aspect-ratio:1.25; border:1px solid var(--line); border-radius:6px; background:#0f172a; display:flex; align-items:center; justify-content:center; font-size:10px; text-align:center; padding:2px; cursor:pointer; user-select:none; }
  .hex.front { border-color:#38bdf8; background:#0c2d48; }
  .hex.back { border-color:#a855f7; background:#2e1065; }
  .hex.carry { border-color:#f59e0b; background:#451a03; font-weight:700; color:#fde68a; }
  .hex.spot { box-shadow:0 0 0 2px #f472b6 inset; }
  .op-row { display:flex; flex-wrap:wrap; align-items:center; justify-content:space-between; gap:6px; padding:7px; border:1px solid var(--line); border-radius:8px; margin-bottom:5px; background:#0f172a; font-size:12px; }
  .op-row.next { border-color:#f59e0b; background:#1f1608; }
  .op-row.dead { opacity:0.42; }
  .log { max-height:170px; overflow:auto; font-family:Consolas,monospace; font-size:11px; color:var(--muted); white-space:pre-wrap; background:#0f172a; padding:8px; border-radius:8px; border:1px solid var(--line); }
  .muted { color:var(--muted); font-size:12px; }
</style>
</head>
<body>
<div class="wrap">
  <div class="top">
    <div>
      <div class="brand">TFT-AI-Pro v11 (Vanguard-Safe Pro) <span id="meta-badge" class="muted"></span></div>
      <div class="muted" id="status-line">Đang kết nối...</div>
    </div>
    <div class="btns">
      <button id="btn-adv" onclick="setMode('advisor')">Cố vấn</button>
      <button id="btn-voice" onclick="toggleVoice()">Giọng nói (F10)</button>
      <button id="btn-dry" onclick="toggleDryRun()">Mũi tên HUD</button>
      <button class="warn" id="btn-pause" onclick="togglePause()">Tạm dừng</button>
      <button style="background:#854d0e;border-color:#f59e0b;" onclick="toggleLoot()">Nổ hũ (F4)</button>
      <button style="background:#0369a1;border-color:#38bdf8;" onclick="runScout()">Soi sân địch (F5)</button>
      <button style="background:#6d28d9;border-color:#a78bfa;" onclick="deepAnalyze()">Vision Pro (F6)</button>
    </div>
  </div>

  <div class="tabs">
    <button class="tab-on" id="tab-btn-play" onclick="showTab('play')">1. Trận đấu & Shop 4 màu</button>
    <button id="tab-btn-mm" onclick="showTab('mm')">2. Đối thủ (3 nhà sắp gặp)</button>
    <button id="tab-btn-s19" onclick="showTab('s19')">3. Mùa 19 & Chọn Lõi</button>
    <button id="tab-btn-tools" onclick="showTab('tools')">4. Công cụ Pro (Anvil / Team Code / Leaks)</button>
    <button id="tab-btn-cfg" onclick="showTab('cfg')">5. Bộ não AI & Mô phỏng</button>
  </div>

  <!-- TAB 1: MAIN GAMEPLAY -->
  <div id="tab-play" class="tab-pane show">
    <div class="grid">
      <div class="card">
        <h3>Quyết định vòng hiện tại</h3>
        <div id="warnings"></div>
        <div class="kpi" id="kpi-row"></div>
        <div id="plan-body" style="font-size:13px;line-height:1.5;"></div>
        <div style="margin-top:8px;display:flex;gap:6px;flex-wrap:wrap;">
          <button class="sm active-adv" onclick="copyCode('single')">📋 Copy Team Code</button>
          <button class="sm" style="background:#581c87;border-color:#c084fc;" onclick="copyCode('dual_line')">📋 Copy Mã Kép (#1+#2)</button>
          <button class="sm" onclick="pinCurrent()">📌 Ghim / Bỏ ghim bài</button>
          <span id="code-status" class="muted" style="align-self:center;"></span>
        </div>
        <h3 style="margin-top:12px;">Shop 4 màu & Bể tướng còn lại</h3>
        <div class="shop-row" id="shop-grid"></div>
      </div>

      <div class="card">
        <h3>Top 3 đội hình Meta & So sánh xoay bài</h3>
        <div id="comps-list"></div>
        <div id="pivot-diff" class="muted" style="margin-top:4px;"></div>
        <h3 style="margin-top:10px;">Bản đồ xếp đội hình 4×7 <span class="muted">(click ô để gắn/bỏ Spotlight Hex hồng)</span></h3>
        <div class="board" id="board-grid"></div>
        <div id="counter-tips" style="margin-top:6px;font-size:12px;color:#bae6fd;"></div>
      </div>
    </div>

    <div class="grid">
      <div class="card">
        <h3>Lộ trình chuyển bài 3 giai đoạn</h3>
        <div id="roadmap-box" style="font-size:12px;line-height:1.5;"></div>
      </div>
      <div class="card">
        <h3>Trang bị: Chống trùng hiệu ứng & Món linh hoạt</h3>
        <div id="item-util-box" style="font-size:12px;line-height:1.5;"></div>
      </div>
    </div>

    <div class="card">
      <h3>Hỏi Huấn luyện viên AI (Coach Chat)</h3>
      <div style="display:flex;gap:6px;margin-bottom:6px;">
        <input id="coach-q" type="text" placeholder="Vd: Ra ấn K/DA có nên xoay? Hoặc ghép đồ giữ máu gì?" style="flex:1;" onkeydown="if(event.key==='Enter') askCoach()"/>
        <button class="active-adv" onclick="askCoach()">Hỏi AI</button>
      </div>
      <div id="coach-ans" style="background:#0f172a;border:1px solid var(--line);border-radius:8px;padding:8px;font-size:12px;color:#cbd5e1;">Sẵn sàng trả lời theo đúng bàn đấu hiện tại và MetaTFT.</div>
    </div>
  </div>

  <!-- TAB 2: MATCHMAKING -->
  <div id="tab-mm" class="tab-pane">
    <div class="card">
      <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:8px;">
        <h3>Matchmaking Tracker — Khoanh gọn 3 đối thủ sắp gặp</h3>
        <button class="sm" onclick="mmReset()">Reset sảnh 7 nhà</button>
      </div>
      <div id="mm-summary" class="muted" style="margin-bottom:8px;"></div>
      <div id="mm-list"></div>
    </div>
  </div>

  <!-- TAB 3: SET 19 & AUGMENTS -->
  <div id="tab-s19" class="tab-pane">
    <div class="grid">
      <div class="card">
        <h3>Cơ chế Mùa 19 & Báo tranh bài nhanh</h3>
        <div style="display:grid;gap:6px;margin-bottom:8px;">
          <select id="quick-encounter">
            <option value="">Opening Encounter: Mặc định / Thường</option>
            <option value="prismatic_tour">Prismatic Tour (Toàn Lõi Kim Cương)</option>
            <option value="beat_drop">Beat Drop (Hòm đồ ở mốc 40 Máu)</option>
            <option value="lucky_treasures">Lucky Treasures (Hòm Ánh Sáng 3-5)</option>
            <option value="headliner">Headliner (Tướng 5 vàng sớm 4-6)</option>
            <option value="superstar">Superstar (Tăng tỷ lệ tướng nâng cấp)</option>
          </select>
          <input id="quick-contested" placeholder="Tướng bị tranh (vd: Qiyana:2, Ahri:1)"/>
          <input id="quick-items" placeholder="Mảnh đồ / Đồ Ánh Sáng (vd: Chain Vest, Radiant Edge of Night)"/>
          <button class="active-adv" onclick="applyQuick()">Cập nhật & Tính lại thế trận</button>
        </div>
        <div id="s19-trait-advice" style="font-size:12px;color:#fde68a;margin-bottom:8px;"></div>
        <div style="display:grid;grid-template-columns:1fr 1fr;gap:6px;margin-bottom:6px;">
          <input id="c-kda" type="number" placeholder="Sao K/DA (/12)"/>
          <input id="c-bling" type="number" placeholder="Bling TD (/100)"/>
          <input id="c-pk" type="number" placeholder="Sao Pentakill (/9)"/>
          <input id="c-inst" type="number" placeholder="Mystical Inst (/5)"/>
          <input id="c-gf-dmg" type="number" placeholder="ST Gu Feng (/25000)"/>
          <input id="c-gf-int" type="number" placeholder="Lãi Gu Feng (/20)"/>
        </div>
        <button class="sm" onclick="saveCounters()">Cập nhật bộ đếm Mùa 19</button>
        <div id="s19-progress" style="margin-top:8px;font-size:12px;"></div>
      </div>

      <div class="card">
        <h3>Chấm điểm nhanh 3 Lõi công nghệ (theo vòng 2-1/3-2/4-2)</h3>
        <datalist id="aug-datalist"></datalist>
        <div style="display:grid;gap:6px;margin-bottom:8px;">
          <input id="aug-1" list="aug-datalist" placeholder="Lõi #1 (vd: Rolling For Days)"/>
          <input id="aug-2" list="aug-datalist" placeholder="Lõi #2 (vd: Recombobulator)"/>
          <input id="aug-3" list="aug-datalist" placeholder="Lõi #3 (vd: Jeweled Lotus)"/>
        </div>
        <button class="active-auto" onclick="pickAugment()">Chọn / Gợi ý Roll Lõi</button>
        <div id="aug-res" style="margin-top:8px;font-size:12px;color:#cbd5e1;"></div>
      </div>
    </div>
  </div>

  <!-- TAB 4: PRO TOOLS -->
  <div id="tab-tools" class="tab-pane">
    <div class="grid">
      <div class="card">
        <h3>Bộ giải Đe Trang Bị (Anvil) / Ấn / Xẻng & Chảo Vàng</h3>
        <input id="anvil-opts" style="width:100%;margin-bottom:6px;" placeholder="Nhập 2–4 lựa chọn (vd: K/DA Emblem, Spatula, Sparring Gloves, Void Staff)"/>
        <button class="active-adv" onclick="solveAnvil()">Xếp hạng lựa chọn tốt nhất</button>
        <div id="anvil-res" style="margin-top:8px;font-size:12px;"></div>
      </div>

      <div class="card">
        <h3>Team Builder — Nhập Team Code / Bài tủ cá nhân</h3>
        <div style="display:grid;gap:6px;margin-bottom:6px;">
          <input id="tb-name" placeholder="Tên bài tủ (vd: Bài tủ Qiyana Fast 8)"/>
          <input id="tb-code" placeholder="Dán Team Planner Code (02...) hoặc danh sách tướng cách dấu phẩy"/>
          <div style="display:flex;gap:6px;">
            <input id="tb-carry" placeholder="Carry chính" style="flex:1;"/>
            <select id="tb-style"><option>Fast 8</option><option>Fast 9</option><option>Slow Roll 7</option><option>Slow Roll 6</option><option>Slow Roll 5</option></select>
          </div>
          <button class="active-auto" onclick="importComp()">Lưu vào Bài tủ (Ưu tiên MetaHub)</button>
        </div>
        <div id="tb-res" class="muted"></div>
      </div>
    </div>

    <div class="grid">
      <div class="card">
        <h3>Bảng Nổ hũ & Phần thưởng nhanh (F4)</h3>
        <div id="loot-box" style="font-size:12px;line-height:1.45;max-height:240px;overflow:auto;"></div>
      </div>

      <div class="card">
        <h3>Phân tích lỗ hổng đa trận (Leak Detector)</h3>
        <button class="sm active-adv" onclick="loadLeaks()" style="margin-bottom:6px;">Quét lịch sử & Replay</button>
        <div id="leak-box" style="font-size:12px;line-height:1.45;"></div>
        <h3 style="margin-top:12px;">Lịch sử ván đấu & Tỷ lệ Top 4</h3>
        <div id="hist-kpi" class="muted" style="margin-bottom:6px;">Chưa có trận nào.</div>
        <div style="display:flex;gap:6px;flex-wrap:wrap;margin-bottom:6px;">
          <select id="hist-place"><option value="1">Top 1</option><option value="2">Top 2</option><option value="3">Top 3</option><option value="4" selected>Top 4</option><option value="5">Top 5</option><option value="6">Top 6</option><option value="7">Top 7</option><option value="8">Top 8</option></select>
          <input id="hist-notes" placeholder="Ghi chú" style="flex:1;"/>
          <button class="sm" onclick="logMatch()">Lưu trận</button>
        </div>
        <div id="hist-list" class="muted" style="max-height:95px;overflow:auto;"></div>
      </div>
    </div>

    <div class="card">
      <h3>Soi xu hướng sảnh chờ (Riot Official API — tùy chọn, 100% hợp lệ)</h3>
      <div style="display:flex;gap:6px;flex-wrap:wrap;">
        <input id="lobby-ids" style="flex:1;" placeholder="Nhập Riot ID cách dấu phẩy (vd: PlayerA#VN2, PlayerB#VN2)"/>
        <button class="sm" onclick="scoutLobby()">Phân tích sảnh</button>
      </div>
      <div id="lobby-res" class="muted" style="margin-top:6px;"></div>
    </div>
  </div>

  <!-- TAB 5: BRAIN & SIMULATOR -->
  <div id="tab-cfg" class="tab-pane">
    <div class="card">
      <h3>Bộ não AI 2 Tốc độ + Vision-LLM & Hồ sơ 1-click</h3>
      <div style="display:flex;flex-wrap:wrap;gap:6px;align-items:center;">
        <select id="brain-preset" style="flex:1;min-width:220px;">
          <option value="apex_gemini">Apex Gemini — Fast: 3.5 Flash-Lite | Smart Vision: Gemini 3 Flash</option>
          <option value="ultra_gemini_pro">Ultra Gemini 3.1 Pro — Suy luận sâu nhất</option>
          <option value="openrouter_apex">OpenRouter Apex — 1 Key mọi model Cloud</option>
          <option value="offline_16gb_pro">Offline PC 16GB — Ollama Qwen3-4B + Qwen2.5-VL 7B</option>
          <option value="tactical_only">Tactical Engine Thuần — &lt;5ms, không cần API Key</option>
        </select>
        <input id="api-key" type="password" placeholder="Dán API Key Google AI Studio / OpenRouter" style="flex:1;min-width:220px;"/>
        <button class="active-adv" onclick="saveBrain()">Áp dụng Bộ não</button>
        <button onclick="pasteKeyClip()">Dán Key Clipboard</button>
      </div>
      <div style="display:flex;flex-wrap:wrap;gap:6px;align-items:center;margin-top:6px;">
        <select id="play-profile" style="flex:1;min-width:220px;">
          <option value="vanguard_safe_pro">Vanguard-Safe Pro (Overlay Mũi tên + Giọng nói — 0% Rủi ro Ban)</option>
          <option value="pc_advisor_lite">PC Cố vấn Nhẹ máy (Tối ưu RAM 16GB)</option>
          <option value="low_ram_minimal">Siêu nhẹ RAM / Tắt Log (Chạy song song 10+ app)</option>
          <option value="quota_saver">Tiết kiệm Quota tối đa (Key miễn phí nhiều trận)</option>
        </select>
        <button onclick="applyProfile()">Áp dụng Hồ sơ</button>
        <button onclick="refreshMeta()">Cập nhật MetaTFT</button>
        <button onclick="syncAssets()">Tải Icon Data Dragon</button>
      </div>
      <div id="brain-telemetry" class="muted" style="margin-top:8px;"></div>
    </div>

    <div class="grid">
      <div class="card">
        <h3>Mô phỏng / Nhập thế trận thủ công</h3>
        <textarea id="sim-json"></textarea>
        <div style="margin-top:6px;display:flex;gap:6px;">
          <button onclick="runSim()">Phân tích thế trận này</button>
          <button onclick="loadSample()">Nạp mẫu 4-3</button>
        </div>
      </div>
      <div class="card">
        <h3>Nhật ký hoạt động</h3>
        <div class="log" id="log-box"></div>
      </div>
    </div>
  </div>
</div>

<script>
let LAST_DATA = {};
const SAMPLE = {
  stage: "4-3", level: 7, xp_cur: 38, xp_max: 60, gold: 44, hp: 57, max_units: 7, streak: 3,
  board: [
    {name:"Ekko", stars:2, cost:3, items:["Evenshroud"], slot:3},
    {name:"Neeko", stars:1, cost:3, items:[], slot:2},
    {name:"Evelynn", stars:3, cost:1, items:[], slot:4},
    {name:"Gragas", stars:2, cost:2, items:[], slot:1},
    {name:"Viego", stars:1, cost:3, items:[], slot:5}
  ],
  bench: [
    {name:"K'Sante", stars:2, cost:1, items:[], slot:0},
    {name:"Qiyana", stars:2, cost:4, items:["Edge of Night"], slot:1},
    {name:"Swain", stars:1, cost:2, items:[], slot:2}
  ],
  items_bench: ["Tear of the Goddess", "Sparring Gloves", "Chain Vest", "Negatron Cloak"],
  shop: [
    {slot:0, name:"Kennen", cost:1},
    {slot:1, name:"Bard", cost:3},
    {slot:2, name:"Qiyana", cost:4},
    {slot:3, name:"Graves", cost:1},
    {slot:4, name:"Neeko", cost:3}
  ],
  traits: {"K/DA": 4, "Renegade": 2},
  contested_units: {"Qiyana": 0}
};
function loadSample(){ document.getElementById('sim-json').value = JSON.stringify(SAMPLE, null, 2); }
loadSample();

function showTab(id){
  for (const k of ['play','mm','s19','tools','cfg']){
    document.getElementById('tab-'+k).classList.toggle('show', k===id);
    document.getElementById('tab-btn-'+k).classList.toggle('tab-on', k===id);
  }
  if (id === 'tools') { loadLoot(); loadLeaks(); }
}

async function post(url, body){
  const r = await fetch(url, {method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify(body||{})});
  return r.json();
}
async function setMode(m){ await post('/api/mode', {mode:m}); poll(); }
async function togglePause(){ await post('/api/pause', {}); poll(); }
async function toggleDryRun(){ await post('/api/dry_run', {}); poll(); }
async function toggleVoice(){ await post('/api/voice', {}); poll(); }
async function toggleLoot(){ await post('/api/loot_toggle', {}); showTab('tools'); }
async function pinCurrent(){
  const cur = (LAST_DATA.plan || {}).target_comp || '';
  await post('/api/pin_comp', {comp: cur});
  poll();
}
async function pinByName(nm){ await post('/api/pin_comp', {comp: nm}); poll(); }
async function toggleSpot(r, c){ await post('/api/spotlight_hex', {row: r, col: c}); poll(); }

function copyCode(kind){
  const codes = ((LAST_DATA.plan || {}).team_codes) || {};
  const val = codes[kind] || '';
  if (!val) { document.getElementById('code-status').textContent = 'Chưa có mã.'; return; }
  navigator.clipboard?.writeText(val).then(() => {
    document.getElementById('code-status').textContent = `Đã copy ${kind === 'dual_line' ? 'Mã Kép' : 'Team Code'}!`;
  }).catch(() => {
    prompt('Copy mã Team Planner này:', val);
  });
}

async function mmAct(action, name, extra){ await post('/api/matchmaking', {action, name, ...(extra||{})}); poll(); }
async function mmReset(){ await post('/api/matchmaking', {action:'reset'}); poll(); }

async function saveCounters(){
  const body = {};
  const map = [['c-kda','kda_unique_stars'],['c-bling','td_bling'],['c-pk','pentakill_unique_stars'],['c-inst','mystical_instruments'],['c-gf-dmg','gufeng_team_dmg'],['c-gf-int','gufeng_interest_gold']];
  for (const [id, key] of map){
    const v = document.getElementById(id).value;
    if (v !== '') body[key] = parseInt(v, 10) || 0;
  }
  await post('/api/set19_counters', body);
  poll();
}

async function solveAnvil(){
  const raw = document.getElementById('anvil-opts').value;
  const opts = raw.split(',').map(x => x.trim()).filter(Boolean);
  const r = await post('/api/anvil', {options: opts});
  if (!r.ok){ document.getElementById('anvil-res').textContent = r.error; return; }
  document.getElementById('anvil-res').innerHTML = (r.ranked || []).map((x, i) =>
    `<div class="comp-row"><b>#${i+1} ${x.option}</b> (+${x.score_gain}đ · ${x.best_comp} [${x.tier}])<br/><span class="muted">${x.reason}</span></div>`
  ).join('');
}

async function importComp(){
  const name = document.getElementById('tb-name').value.trim();
  const code = document.getElementById('tb-code').value.trim();
  const carry = document.getElementById('tb-carry').value.trim();
  const playstyle = document.getElementById('tb-style').value;
  const r = await post('/api/import_comp', {name, code, carry, playstyle});
  document.getElementById('tb-res').textContent = r.ok ? `Đã lưu bài tủ: ${r.comp.name} (${r.comp.core_units.join(', ')})` : ('Lỗi: ' + r.error);
  poll();
}

async function loadLoot(){
  try {
    const r = await (await fetch('/api/loot_tables')).json();
    document.getElementById('loot-box').innerHTML = (r.tables || []).map(t =>
      `<div style="margin-bottom:8px;"><b style="color:#fde047;">▸ ${t.title}</b>` +
      (t.rows || []).map(x => `<div>• <b>${x.milestone}:</b> ${x.rewards}</div>`).join('') + `</div>`
    ).join('');
  } catch(e){}
}

async function loadLeaks(){
  try {
    const r = await (await fetch('/api/leaks')).json();
    if (!r.leaks || !r.leaks.length){
      document.getElementById('leak-box').innerHTML = `<span class="muted">Đã quét ${r.replays_analyzed||0} replay & ${r.history_analyzed||0} trận lịch sử — chưa phát hiện lỗi lặp lại nổi bật.</span>`;
      return;
    }
    document.getElementById('leak-box').innerHTML = r.leaks.map(l =>
      `<div class="warn-box"><b>${l.title}</b><br/>→ ${l.fix}</div>`
    ).join('');
  } catch(e){}
}

async function scoutLobby(){
  const ids = document.getElementById('lobby-ids').value.split(',').map(x => x.trim()).filter(Boolean);
  document.getElementById('lobby-res').textContent = 'Đang truy vấn Riot Official API...';
  const r = await post('/api/lobby_scout', {riot_ids: ids});
  if (!r.ok){ document.getElementById('lobby-res').textContent = r.error; return; }
  document.getElementById('lobby-res').innerHTML = (r.players || []).map(p =>
    `<div>• <b>${p.riot_id}:</b> ${p.ok ? `${p.tag} (Avg ${p.avg_place}, Cấp TB ${p.avg_level})` : p.error}</div>`
  ).join('');
}

async function askCoach(){
  const q = document.getElementById('coach-q').value.trim();
  if (!q) return;
  document.getElementById('coach-ans').textContent = 'Huấn luyện viên AI đang phân tích...';
  const r = await post('/api/coach', {question: q});
  document.getElementById('coach-ans').innerHTML = `<b>[${r.model || 'AI'} · ${r.latency_ms || 0}ms]</b> ${r.answer || r.error || 'Không có phản hồi'}`;
}
async function pickAugment(){
  const a = [document.getElementById('aug-1').value, document.getElementById('aug-2').value, document.getElementById('aug-3').value];
  document.getElementById('aug-res').textContent = 'Đang chấm điểm 3 lõi...';
  const r = await post('/api/augment', {augments: a});
  if (r.ok) {
    const rrTxt = (r.rerolls && r.rerolls.length) ? `<b style="color:#38bdf8;">↻ ROLL lại ô: ${r.rerolls.map(x=>'#'+x).join(', ')}</b> · ` : '';
    document.getElementById('aug-res').innerHTML = `${rrTxt}<b style="color:#4ade80;">Chốt Lõi #${r.pick}: ${r.picked_name}</b><br/>${r.reasoning || ''}`;
  } else document.getElementById('aug-res').textContent = r.error || 'Lỗi chấm lõi';
}
async function applyQuick(){
  const enc = document.getElementById('quick-encounter').value;
  const cStr = document.getElementById('quick-contested').value.trim();
  const iStr = document.getElementById('quick-items').value.trim();
  const body = {encounter: enc};
  if (cStr) {
    const contested = {};
    for (const part of cStr.split(',')) {
      const [k, v] = part.split(':').map(x => (x||'').trim());
      if (k) contested[k] = parseInt(v || '1', 10) || 1;
    }
    body.contested = contested;
  }
  if (iStr) body.items_bench = iStr.split(',').map(x => x.trim()).filter(Boolean);
  await post('/api/quick_update', body);
  poll();
}
async function logMatch(){
  const placement = parseInt(document.getElementById('hist-place').value, 10);
  const notes = document.getElementById('hist-notes').value.trim();
  await post('/api/history', {placement, notes});
  document.getElementById('hist-notes').value = '';
  poll(); loadLeaks();
}
async function applyProfile(){
  const p = document.getElementById('play-profile').value;
  const r = await post('/api/profile', {profile: p});
  if (r.ok) alert('Đã áp dụng hồ sơ: ' + r.profile);
  poll();
}
async function pasteKeyClip(){ const r = await post("/api/paste_clipboard_key", {}); alert(r.ok ? "Đã lưu API Key: " + r.masked : (r.error || "Không dán được")); poll(); }
async function saveBrain(){
  const preset = document.getElementById('brain-preset').value;
  const key = document.getElementById('api-key').value;
  const payload = {preset};
  if (key.trim()) payload.api_key = key.trim();
  const r = await post('/api/brain', payload);
  if (r.ok) { document.getElementById('api-key').value = ''; alert(`Đã áp dụng bộ não: ${r.brain_preset}`); }
  else alert('Lỗi: ' + (r.error || 'Không rõ'));
  poll();
}
async function runScout(){ await post('/api/scout', {}); poll(); }
async function deepAnalyze(){ await post('/api/deep_analyze', {}); poll(); }
async function syncAssets(){ const r = await post('/api/sync_assets', {}); alert(r.ok ? `Đã tải icon Patch ${r.patch}: ${r.champions} tướng, ${r.items} đồ` : ('Lỗi: '+r.error)); poll(); }
async function refreshMeta(){ const r = await post('/api/refresh_meta', {}); alert(`Đã cập nhật Meta: Patch ${r.patch} · ${r.total_comps} bài`); poll(); }
async function runSim(){
  try { await post('/api/simulate', JSON.parse(document.getElementById('sim-json').value)); showTab('play'); poll(); }
  catch(e){ alert('JSON không hợp lệ: ' + e); }
}

function render(d){
  LAST_DATA = d;
  const st = d.state || {}, pl = d.plan || {};
  document.getElementById('meta-badge').textContent = `Patch ${d.meta_patch} · ${d.meta_comps} bài · OpenCV: ${d.cv_champions||0}/${d.cv_items||0}`;
  const vg = (d.vanguard && d.vanguard.badge) ? `🛡️ ${d.vanguard.badge}` : '';
  const rd = pl.fast_rolldown ? ' · ⚡FAST ROLL-DOWN (<30ms)' : '';
  document.getElementById('status-line').textContent = `${vg} | ${d.platform} | AI: ${(pl.brain_tier||'tactical').toUpperCase()} (${pl.latency_ms||0}ms)${rd}`;

  document.getElementById('btn-adv').className = d.mode === 'advisor' ? 'active-adv' : '';
  const bv = document.getElementById('btn-voice'); bv.className = d.voice_enabled ? 'active-auto' : ''; bv.textContent = d.voice_enabled ? 'Giọng nói: BẬT' : 'Giọng nói: TẮT';
  const bd = document.getElementById('btn-dry'); bd.className = d.dry_run ? 'warn' : ''; bd.textContent = d.dry_run ? 'Mũi tên HUD: BẬT' : 'Mũi tên HUD';
  document.getElementById('btn-pause').textContent = d.paused ? 'Tiếp tục' : 'Tạm dừng';

  const sel = document.getElementById('brain-preset'); if (sel && d.brain_preset && document.activeElement !== sel) sel.value = d.brain_preset;
  const psel = document.getElementById('play-profile'); if (psel && d.gameplay_profile && document.activeElement !== psel) psel.value = d.gameplay_profile;
  const q = d.quota || {};
  document.getElementById('brain-telemetry').innerHTML = `API Key: <b>${d.has_api_key?'Đã lưu':'Chưa nhập'}</b> | Vision: <b>${pl.vision_used?'ĐÃ NHÌN ẢNH':'Tắt/Text'}</b> | Quota: <b>${q.api_calls||0}</b> gọi · Cache tiết kiệm: <b style="color:#4ade80;">${q.cache_hits||0}</b><br/>Định tuyến: ${pl.route_reason||'-'}` + (pl.llm_error?`<br/><span style="color:#fca5a5;">⚠️ ${pl.llm_error}</span>`:'');

  document.getElementById('warnings').innerHTML = (pl.warnings || []).map(w => `<div class="warn-box">⚠️ ${w}</div>`).join('');
  const bs = pl.board_strength || {}, xp = pl.xp_plan || {}, ip = pl.interest_plan || {};
  document.getElementById('kpi-row').innerHTML = `
    <div class="pill">Vòng <b>${st.stage||'-'}</b></div>
    <div class="pill">Cấp <b>${st.level||'-'}</b> ${xp.gold_to_level?`<span class="muted">(${xp.gold_to_level}v→${(st.level||1)+1})</span>`:''}</div>
    <div class="pill">Vàng <b>${st.gold??'-'}</b> <span class="muted">(${ip.streak_label||''})</span></div>
    <div class="pill">Máu <b>${st.hp??'-'}</b></div>
    <div class="pill">Lực chiến <b>${bs.score??'-'}</b> <span style="color:#4ade80;">(Win ~${bs.win_prob_pct??'-'}%)</span></div>
    <div class="pill"><span class="badge b-${pl.action||'save'}">${(pl.action||'save').toUpperCase()}</span></div>
  `;

  const craftStr = (pl.items_to_craft || []).map(c => `<b>${c.item}</b> (${c.comp1}+${c.comp2} → ${c.holder})`).join('<br/>') || 'Chưa cần ghép ngay';
  const oddsStr = (pl.roll_odds && pl.roll_odds.summary) ? `<div style="color:#7dd3fc;">🎲 ${pl.roll_odds.summary}</div>` : '';
  const carStr = pl.carousel_advice ? `<div style="color:#e9d5ff;"><b>🎠 Đi chợ:</b> ${pl.carousel_advice}</div>` : '';
  const consStr = (pl.use_consumables && pl.use_consumables.length) ? `<div style="color:#fde047;"><b>✨ Vật phẩm:</b> ${pl.use_consumables.map(x=>x.item+' → '+x.target).join(', ')}</div>` : '';
  document.getElementById('plan-body').innerHTML = `
    <div><b>Bài mục tiêu:</b> ${d.pinned_comp?'📌 ':''}${pl.target_comp||'-'} · <b>Carry:</b> ${pl.carry||'-'}</div>
    ${carStr}${oddsStr}${consStr}
    <div><b>Mua:</b> ${(pl.buy||[]).join(', ')||'Không'} | <b>Bán:</b> ${(pl.sell||[]).join(', ')||'Không'}</div>
    <div><b>Vào sân:</b> ${(pl.in||[]).join(', ')||'Giữ nguyên'} | <b>Ra:</b> ${(pl.out||[]).join(', ')||'Không'}</div>
    <div style="margin-top:4px;"><b>Ghép đồ:</b><br/>${craftStr}</div>
    <div class="muted" style="margin-top:6px;">${pl.reasoning||''}</div>
  `;

  // Shop 4 màu + Bể tướng 5 ô
  const sh = pl.shop_highlights || {};
  let sHtml = '';
  for (let i=0; i<5; i++){
    const c = sh[String(i)];
    if (!c){ sHtml += `<div class="shop-card muted">Ô ${i+1}<br/>-</div>`; continue; }
    sHtml += `<div class="shop-card" style="border-color:${c.color};background:${c.bg};">
      <div style="display:flex;justify-content:space-between;font-size:10px;">
        <span style="font-weight:700;color:${c.color};">${c.label||''}</span>
        <span style="color:${c.pool_color};">${c.pool_text||''}</span>
      </div>
      <div style="font-weight:700;margin-top:3px;">${c.name}</div>
      <div class="muted" style="font-size:10px;">${c.cost}v</div>
    </div>`;
  }
  document.getElementById('shop-grid').innerHTML = sHtml;

  // Top 3 Comps + Patch Buff/Nerf + Pin button
  document.getElementById('comps-list').innerHTML = (pl.pivot_options || []).map((c, i) => {
    const pb = (c.patch_badge && c.patch_badge !== 'STABLE') ? `<span class="badge b-${c.patch_badge}">${c.patch_badge}</span>` : '';
    return `<div class="comp-row" style="display:flex;justify-content:space-between;align-items:center;gap:6px;">
      <div><b>#${i+1} ${c.pinned?'📌 ':''}${c.name}</b> ${pb} [${c.tier} · Avg ${c.avg_place}] — <b>${c.score}đ</b><br/>
      <span class="muted">Carry: ${c.carry} · Tranh: ${c.contested} · ${c.reason}</span></div>
      <button class="sm" onclick="pinByName('${c.name.replace(/'/g,"\\'")}')">${c.pinned?'Bỏ ghim':'Ghim'}</button>
    </div>`;
  }).join('');

  document.getElementById('pivot-diff').innerHTML = (pl.pivot_diff || []).map(p =>
    `<div>↔ Xoay sang <b>${p.name}</b> (-${p.score_gap}đ, tranh ${p.contested}): chung ${p.shared_units.join(', ')||'ít'} · cần thêm ${p.need_units.join(', ')}</div>`
  ).join('');

  // Board 4x7 clickable Spotlight Hex
  const posMap = {};
  for (const [u, rc] of Object.entries(pl.positions || {})) posMap[`${rc[0]},${rc[1]}`] = u;
  const spotSet = new Set(((pl.set19_status && pl.set19_status.spotlight_hexes) || []).map(rc => `${rc[0]},${rc[1]}`));
  let gHtml = '';
  for (let r=0; r<4; r++){
    for (let c=0; c<7; c++){
      const k = `${r},${c}`, u = posMap[k] || '';
      const cls = (u === pl.carry ? 'carry' : (u ? (r<=1?'front':'back') : '')) + (spotSet.has(k) ? ' spot' : '');
      gHtml += `<div class="hex ${cls}" onclick="toggleSpot(${r},${c})" title="Click để gắn/bỏ Spotlight Hex (${r},${c})">${u}</div>`;
    }
  }
  document.getElementById('board-grid').innerHTML = gHtml;
  document.getElementById('counter-tips').innerHTML = (pl.counter_tips || []).map(t => `<div>🎯 ${t}</div>`).join('');

  // Roadmap 3 stages
  const rm = pl.roadmap || {};
  if (rm.early){
    document.getElementById('roadmap-box').innerHTML = `
      <div><b>${rm.early.title}:</b> ${(rm.early.units||[]).join(', ')} <span class="muted">(Cầm đồ: ${rm.early.item_holder})</span></div>
      <div style="margin-top:4px;"><b>${rm.mid.title}:</b> ${(rm.mid.units||[]).join(', ')}</div>
      <div style="margin-top:4px;"><b>${rm.late.title}:</b> kẹp thêm <b>${(rm.late.add_units||[]).join(', ')||'tướng 5 vàng'}</b></div>
      <div class="muted" style="margin-top:4px;">${rm.late.tip}</div>
    `;
  }

  // Item utility & flexible swaps
  const iu = pl.item_utility || {};
  document.getElementById('item-util-box').innerHTML = `
    <div><b>Đã có hiệu ứng:</b> ${(iu.covered_vi||[]).join(', ')||'Chưa'} | <b style="color:#fca5a5;">Còn thiếu:</b> ${(iu.missing_vi||[]).join(', ')||'Đủ'}</div>
    <div style="margin-top:4px;"><b>Món thay thế linh hoạt (Item Delta):</b> ${(iu.flexible_swaps||[]).map(f=>`${f.item} (${f.delta})`).join(', ')||'Chưa'}</div>
    ${(iu.early_slams && iu.early_slams.length) ? `<div style="margin-top:4px;color:#4ade80;"><b>Early Slam giữ máu:</b> ${iu.early_slams.map(s=>s.item+' ('+s.comp1+'+'+s.comp2+')').join(', ')}</div>` : ''}
  `;

  // Matchmaking tab
  const mm = d.matchmaking || {};
  const possNames = (mm.possible_next || []).map(x => x.name);
  document.getElementById('mm-summary').innerHTML = `Còn sống: <b>${mm.alive_total||8}</b> người · <b style="color:#f59e0b;">Có thể gặp vòng tới (${possNames.length}): ${possNames.join(', ')}</b>`;
  document.getElementById('mm-list').innerHTML = (mm.opponents || []).map(o => {
    const nmEsc = o.name.replace(/'/g,"\\'");
    const cls = !o.alive ? 'dead' : (o.possible_next ? 'next' : '');
    const gapTxt = o.rounds_since === null ? 'Chưa gặp' : `${o.rounds_since} vòng trước`;
    return `<div class="op-row ${cls}">
      <div><b>${o.possible_next && o.alive ? '⚔️ ' : ''}${o.name}</b> <span class="muted">(${gapTxt} · Carry: ${o.carry_side} ${o.tags.length?'· '+o.tags.join(', '):''})</span></div>
      ${o.alive ? `<div style="display:flex;gap:4px;flex-wrap:wrap;">
        <button class="sm active-adv" onclick="mmAct('fight','${nmEsc}')">Vừa gặp</button>
        <button class="sm" onclick="mmAct('scout','${nmEsc}',{carry_side:'left'})">Trái</button>
        <button class="sm" onclick="mmAct('scout','${nmEsc}',{carry_side:'right'})">Phải</button>
        <button class="sm" onclick="mmAct('scout','${nmEsc}',{tags:['backline_jumper']})">Nhảy sau</button>
        <button class="sm" onclick="mmAct('scout','${nmEsc}',{tags:['aoe_cc']})">AoE CC</button>
        <button class="sm" onclick="mmAct('scout','${nmEsc}',{tags:['corner_beam']})">Tia góc</button>
        <button class="sm warn" onclick="mmAct('eliminate','${nmEsc}')">Loại</button>
      </div>` : '<span class="muted">Đã bị loại</span>'}
    </div>`;
  }).join('');

  // Set 19 progress
  const s19 = pl.set19_status || {};
  document.getElementById('s19-trait-advice').innerHTML = (s19.trait_advice || []).map(t => `<div>★ ${t}</div>`).join('');
  document.getElementById('s19-progress').innerHTML = (s19.progress || []).map(p =>
    `<div style="margin-bottom:3px;">• <b>${p.unit}</b> (${p.cost}v) — <span style="color:${p.status==='ready'?'#4ade80':(p.status==='near'?'#f59e0b':'#94a3b8')};">${p.detail||p.status}</span></div>`
  ).join('') + `<div class="muted" style="margin-top:4px;">Đã nạp ${s19.total_rules_loaded||0} luật mở khóa từ data/set19_unlockables.json</div>`;

  // Augment datalist & History
  const dl = document.getElementById('aug-datalist');
  if (dl && !dl.dataset.filled && d.augment_names && d.augment_names.length) {
    dl.innerHTML = d.augment_names.map(n => `<option value="${n}"></option>`).join('');
    dl.dataset.filled = '1';
  }
  const hs = d.history || {};
  if (hs.games > 0) {
    document.getElementById('hist-kpi').innerHTML = `Tổng <b>${hs.games}</b> trận · Hạng TB: <b>${hs.avg_place}</b> · Top 4: <b style="color:#4ade80;">${hs.top4_rate}%</b> · Top 1: <b style="color:#f59e0b;">${hs.win_rate}%</b>`;
    document.getElementById('hist-list').innerHTML = (hs.recent || []).map(r => `<div>• [${r.time}] <b>Top ${r.placement}</b> — ${r.comp} ${r.autopsy?'· <i>'+r.autopsy+'</i>':''} ${r.notes?'· '+r.notes:''}</div>`).join('');
  }
  document.getElementById('log-box').textContent = (d.logs || []).slice(-35).reverse().join('\n');
}

async function poll(){
  try { render(await (await fetch('/api/state')).json()); } catch(e){}
}
poll();
setInterval(poll, 2000);
</script>
</body>
</html>
"""


def _state_from_dict(d: Dict[str, Any]) -> GameState:
    return GameState(
        stage=str(d.get("stage", "2-1")),
        phase=str(d.get("phase", "planning")),
        level=int(d.get("level", 4)),
        xp_cur=int(d.get("xp_cur", 0)),
        xp_max=int(d.get("xp_max", 10)),
        gold=int(d.get("gold", 10)),
        hp=int(d.get("hp", 100)),
        max_units=int(d.get("max_units", d.get("level", 4))),
        streak=int(d.get("streak", 0)),
        board=[UnitState(**u) for u in (d.get("board") or [])],
        bench=[UnitState(**u) for u in (d.get("bench") or [])],
        items_bench=list(d.get("items_bench") or []),
        shop=[ShopSlot(**s) for s in (d.get("shop") or [])],
        traits=dict(d.get("traits") or {}),
        augments_chosen=list(d.get("augments_chosen") or []),
        augment_choices=[AugmentOption(**a) for a in (d.get("augment_choices") or [])],
        augment_rerolled_slots=list(d.get("augment_rerolled_slots") or []),
        contested_units=dict(d.get("contested_units") or {}),
        enemy_carry_side=str(d.get("enemy_carry_side", "unknown")),
        encounter_text=str(d.get("encounter_text", "")),
        special_hexes=[list(x) for x in (d.get("special_hexes") or [])],
        pinned_comp=str(d.get("pinned_comp", "")),
    )


def start_web_dashboard(agent, host: str = "127.0.0.1", port: int = 8787) -> ThreadingHTTPServer:
    from core.vanguard_guard import vanguard_safety_audit

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, format, *args):
            return

        def _send_json(self, obj: Any, code: int = 200):
            raw = json.dumps(obj, ensure_ascii=False).encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

        def do_GET(self):
            if self.path == "/" or self.path.startswith("/?"):
                raw = HTML_PAGE.encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)
                return
            if self.path == "/api/loot_tables":
                self._send_json(agent.get_loot_tables())
                return
            if self.path == "/api/leaks":
                self._send_json(agent.detect_leaks())
                return
            if self.path == "/api/state":
                with agent._lock:
                    payload = {
                        "mode": agent.mode,
                        "paused": agent.paused,
                        "platform": agent.cfg.get("platform"),
                        "meta_patch": agent.brain.meta.patch,
                        "meta_comps": len(agent.brain.meta.comps),
                        "cv_champions": len(agent.reader.matcher.bank.champions) if (agent.reader and agent.reader.matcher) else 0,
                        "cv_items": len(agent.reader.matcher.bank.items) if (agent.reader and agent.reader.matcher) else 0,
                        "brain_preset": agent.cfg.get("brain_preset", "apex_gemini"),
                        "has_api_key": bool((agent.cfg.get("llm_api_key") or "").strip()),
                        "syncing_status": getattr(agent, "syncing_status", ""),
                        "black_frame": bool(getattr(agent.capture, "last_black_frame", False)),
                        "augment_names": sorted(agent.brain.meta.augments.keys())[:250],
                        "history": agent.history.summary(),
                        "debug_snapshots": agent.debug_snaps.count(),
                        "game_focused": agent.window_tracker.is_game_focused(),
                        "human_override_sec": round(agent.driver.human_override_remaining(), 1),
                        "dry_run": bool(agent.driver.dry_run),
                        "gameplay_profile": agent.cfg.get("gameplay_profile", "pc_advisor_lite"),
                        "quota": agent.brain.quota.stats(),
                        "preview_actions": list(agent.preview_actions[:12]),
                        "voice_enabled": bool(agent.voice.enabled),
                        "show_loot_table": bool(agent.show_loot_table),
                        "pinned_comp": agent.brain.pinned_comp,
                        "matchmaking": agent.brain.matchmaking.snapshot(),
                        "vanguard": vanguard_safety_audit(agent.cfg),
                        "replays": agent.replays.list_replays(),
                        "state": agent.last_state.to_dict(),
                        "plan": agent.last_plan.to_compatible_json(),
                        "logs": list(agent.action_logs[-50:]),
                    }
                self._send_json(payload)
                return
            self._send_json({"error": "not found"}, 404)

        def do_POST(self):
            n = int(self.headers.get("Content-Length", "0") or 0)
            ctype = (self.headers.get("Content-Type") or "").lower()
            if self.path.startswith("/api/screen_frame") and "image/" in ctype:
                raw_bytes = self.rfile.read(n) if n > 0 else b""
                analyze = "analyze=0" not in self.path
                smart = "smart=0" not in self.path
                res = agent.push_screen_frame(raw_bytes, analyze=analyze, force_smart=smart)
                self._send_json(res, 200 if res.get("ok") else 400)
                return
            try:
                body = json.loads(self.rfile.read(n).decode("utf-8")) if n > 0 else {}
                if not isinstance(body, dict):
                    body = {}
            except Exception:
                self._send_json({"ok": False, "error": "Dữ liệu JSON không hợp lệ"}, 400)
                return
            if self.path == "/api/screen_frame":
                import base64
                b64 = str(body.get("image_base64") or "").strip()
                if "," in b64:
                    b64 = b64.split(",", 1)[1]
                try:
                    raw_bytes = base64.b64decode(b64) if b64 else b""
                except Exception:
                    self._send_json({"ok": False, "error": "Base64 ảnh không hợp lệ"}, 400)
                    return
                res = agent.push_screen_frame(
                    raw_bytes,
                    analyze=bool(body.get("analyze", True)),
                    force_smart=bool(body.get("smart", True)),
                    width=int(body.get("width", 0)),
                    height=int(body.get("height", 0)),
                )
                self._send_json(res, 200 if res.get("ok") else 400)
                return
            if self.path == "/api/paste_clipboard_key":
                self._send_json(agent.paste_key_from_clipboard())
                return

            routes = {
                "/api/voice": lambda: {"ok": True, "voice_enabled": agent.voice.toggle()},
                "/api/loot_toggle": lambda: {"ok": True, "show_loot_table": agent.toggle_loot_table()},
                "/api/pin_comp": lambda: agent.pin_comp(str(body.get("comp") or "")),
                "/api/spotlight_hex": lambda: agent.toggle_spotlight_hex(int(body.get("row", 3)), int(body.get("col", 6))),
                "/api/set19_counters": lambda: agent.update_set19_counters(body),
                "/api/matchmaking": lambda: agent.mm_action(body),
                "/api/anvil": lambda: agent.solve_anvil(list(body.get("options") or [])),
                "/api/import_comp": lambda: agent.import_custom_comp(
                    str(body.get("name") or ""),
                    str(body.get("code") or body.get("units") or ""),
                    carry=str(body.get("carry") or ""),
                    playstyle=str(body.get("playstyle") or "Fast 8"),
                    tier=str(body.get("tier") or "S"),
                ),
                "/api/lobby_scout": lambda: agent.scout_lobby(
                    list(body.get("riot_ids") or []),
                    region=str(body.get("region") or "sea"),
                    routing=str(body.get("routing") or "asia"),
                ),
            }
            if self.path in routes:
                try:
                    self._send_json(routes[self.path]())
                except Exception as ex:
                    self._send_json({"ok": False, "error": str(ex)}, 400)
                return

            if self.path == "/api/replay_run":
                from core.replay_sandbox import REPLAY_DIR, replay_match_file
                fn = str(body.get("file") or "").strip()
                target = (REPLAY_DIR / fn) if fn else None
                if not target or not target.exists():
                    revs = agent.replays.list_replays()
                    target = (REPLAY_DIR / revs[0]["name"]) if revs else None
                res = replay_match_file(target, agent.brain) if target else {"ok": False, "error": "Chưa có ván replay nào."}
                self._send_json(res)
                return
            if self.path == "/api/dry_run":
                val = body.get("enabled")
                new_val = (not agent.driver.dry_run) if val is None else bool(val)
                self._send_json({"ok": True, "dry_run": agent.set_dry_run(new_val)})
                return
            if self.path == "/api/profile":
                try:
                    self._send_json(agent.apply_profile(str(body.get("profile", "pc_advisor_lite"))))
                except Exception as ex:
                    self._send_json({"ok": False, "error": str(ex)}, 400)
                return
            if self.path == "/api/mode":
                agent.set_mode(str(body.get("mode", "advisor")))
                self._send_json({"ok": True, "mode": agent.mode})
                return
            if self.path == "/api/pause":
                self._send_json({"ok": True, "paused": agent.toggle_pause()})
                return
            if self.path == "/api/brain":
                try:
                    self._send_json(agent.apply_preset(str(body.get("preset", "apex_gemini")), api_key=body.get("api_key")))
                except Exception as ex:
                    self._send_json({"ok": False, "error": str(ex)}, 400)
                return
            if self.path == "/api/coach":
                self._send_json(agent.brain.ask_coach(str(body.get("question", "")), agent.last_state, screenshot=agent.last_screenshot))
                return
            if self.path == "/api/augment":
                self._send_json(agent.brain.evaluate_augments(list(body.get("augments") or []), agent.last_state))
                return
            if self.path == "/api/quick_update":
                if "encounter" in body:
                    agent.brain.tactical.set19.set_encounter(str(body.get("encounter") or ""))
                pl = agent.update_quick_inputs(contested=body.get("contested"), items_bench=body.get("items_bench"))
                self._send_json(pl.to_compatible_json())
                return
            if self.path == "/api/history":
                from core.match_history import analyze_match_autopsy
                place_val = int(body.get("placement", 4))
                autopsy_txt = analyze_match_autopsy(
                    place_val, state=agent.last_state, memory=agent.brain.memory, target_comp=agent.last_plan.target_comp
                )
                rec = agent.history.add(
                    placement=place_val,
                    comp=str(body.get("comp") or agent.last_plan.target_comp or "Chưa rõ"),
                    carry=str(body.get("carry") or agent.last_plan.carry or ""),
                    mode=agent.mode,
                    stage_end=agent.last_state.stage,
                    notes=str(body.get("notes", "")),
                    autopsy=autopsy_txt,
                )
                self._send_json({"ok": True, "record": rec, "summary": agent.history.summary()})
                return
            if self.path == "/api/scout":
                self._send_json(agent.scout_opponents())
                return
            if self.path == "/api/deep_analyze":
                self._send_json(agent.deep_analyze().to_compatible_json())
                return
            if self.path == "/api/sync_assets":
                self._send_json(agent.sync_assets(force=bool(body.get("force", False))))
                return
            if self.path == "/api/refresh_meta":
                res = agent.brain.meta.refresh(log=agent._emit_log)
                agent.brain.planner.load()
                agent.brain.planner.register_units(list(agent.brain.meta.unit_costs.keys()))
                self._send_json(res)
                return
            if self.path == "/api/simulate":
                st = _state_from_dict(body)
                pl = agent.step_with_state(st)
                self._send_json(pl.to_compatible_json())
                return
            self._send_json({"error": "not found"}, 404)

    srv = ThreadingHTTPServer((host, port), Handler)
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()
    return srv
