/* StreamSense dashboard */
"use strict";

const $ = (id) => document.getElementById(id);
const MAX_POINTS = 240;
const WS_MAX_RETRY = 6;

const ui = {
  clock: $("clock"),
  mqttPill: $("pill-mqtt"),
  mqttText: $("mqttText"),
  obsPill: $("pill-obs"),
  obsText: $("obsText"),
  devicePill: $("pill-device"),
  deviceText: $("deviceText"),
  onairPill: $("pill-onair"),
  onairText: $("onairText"),
  readyRing: $("readyRing"),
  readyScore: $("readyScore"),
  readyHeadline: $("readyHeadline"),
  readySub: $("readySub"),
  heroDevice: $("heroDevice"),
  heroLastSeen: $("heroLastSeen"),
  heroAlertCount: $("heroAlertCount"),
  checklistGrid: $("checklistGrid"),
  checklistStatus: $("checklistStatus"),
  lastUpdate: $("lastUpdate"),
  presenceFoot: $("presenceFoot"),
  healthRing: $("healthRing"),
  healthScore: $("healthScore"),
  fatigueBar: $("fatigueBar"),
  fatigueValue: $("fatigueValue"),
  fatigueBadge: $("fatigueBadge"),
  fatigueLabel: $("fatigueLabel"),
  statSitting: $("statSitting"),
  statBreaks: $("statBreaks"),
  statPosture: $("statPosture"),
  statNoiseAlerts: $("statNoiseAlerts"),
  sessionTitle: $("sessionTitle"),
  sessionBadge: $("sessionBadge"),
  sessionTimer: $("sessionTimer"),
  onairToggle: $("onairToggle"),
  onairLabel: $("onairLabel"),
  onairSource: $("onairSource"),
  breakBtn: $("breakBtn"),
  stopBtn: $("stopBtn"),
  testDiscordBtn: $("testDiscordBtn"),
  exportBtn: $("exportBtn"),
  scenarioBadge: $("scenarioBadge"),
  scenarioHint: $("scenarioHint"),
  alertsList: $("alertsList"),
  alertCount: $("alertCount"),
  topicLabel: $("topicLabel"),
  deviceLabel: $("deviceLabel"),
  toastContainer: $("toastContainer"),
  summaryModal: $("summaryModal"),
  summaryGrid: $("summaryGrid"),
  summaryTitle: $("summaryTitle"),
  summaryClose: $("summaryClose"),
};

let config = null;
let state = null;
let charts = null;
let historyLoaded = false;
let lastReadingTs = null;
let ws = null;
let wsRetry = 0;
let pollTimer = null;
let lastToastKey = "";

const STATUS_LABEL = {
  ok: "Ideal",
  warn: "Waspada",
  bad: "Buruk",
  unknown: "Menunggu",
};

function fmt(value, digits = 0) {
  if (value === null || value === undefined || Number.isNaN(Number(value))) return "--";
  return Number(value).toLocaleString("id-ID", {
    minimumFractionDigits: digits,
    maximumFractionDigits: digits,
  });
}

function timeLabel(ts) {
  return new Date(ts * 1000).toLocaleTimeString("id-ID", {
    hour: "2-digit",
    minute: "2-digit",
    second: "2-digit",
    hour12: false,
  });
}

function formatClock(totalSec) {
  const sec = Math.max(0, Math.floor(Number(totalSec) || 0));
  const h = Math.floor(sec / 3600);
  const m = Math.floor((sec % 3600) / 60);
  const s = sec % 60;
  return [h, m, s].map((v) => String(v).padStart(2, "0")).join(":");
}

function formatDuration(totalSec) {
  const sec = Math.max(0, Math.floor(Number(totalSec) || 0));
  if (sec < 60) return `${sec} detik`;
  const m = Math.floor(sec / 60);
  if (m < 60) return `${m} menit`;
  const h = Math.floor(m / 60);
  return `${h} jam ${m % 60} menit`;
}

function formatSitting(totalSec) {
  const sec = Math.max(0, Math.floor(Number(totalSec) || 0));
  if (sec < 60) return `${sec}s`;
  const m = Math.floor(sec / 60);
  if (m < 60) return `${m}m`;
  return `${Math.floor(m / 60)}j ${m % 60}m`;
}

function formatAgo(totalSec) {
  if (totalSec === null || totalSec === undefined) return "-";
  const sec = Math.max(0, Math.floor(Number(totalSec) || 0));
  if (sec < 2) return "baru saja";
  if (sec < 60) return `${sec} detik lalu`;
  const m = Math.floor(sec / 60);
  if (m < 60) return `${m} menit lalu`;
  return `${Math.floor(m / 60)} jam lalu`;
}

function statusLevel(score) {
  if (score >= 80) return "good";
  if (score >= 55) return "warn";
  return "bad";
}

function ringClass(score) {
  return `score-ring ${score >= 75 ? "score-good" : score >= 50 ? "score-warn" : "score-bad"}`;
}

function setRing(el, score, small = false) {
  const safe = Math.max(0, Math.min(100, Number(score) || 0));
  el.className = `${small ? "score-ring small " : "score-ring "}${ringClass(safe).replace("score-ring ", "")}`;
  el.style.setProperty("--score", String(safe));
}

function setPill(el, mode, text) {
  el.classList.remove("on", "off", "warn", "live");
  el.classList.add(mode);
  const span = el.querySelector("span:last-child");
  if (span && text) span.textContent = text;
}

function setBadge(el, status, text) {
  el.className = `status-badge ${status || "unknown"}`;
  el.textContent = text || STATUS_LABEL[status] || "Menunggu";
}

function sourceLabel(source) {
  if (source === "obs") return "OBS WebSocket";
  if (source === "mqtt") return "MQTT / script OBS";
  if (source === "manual") return "Manual dari dashboard";
  return "Manual / OBS";
}

function scenarioLabel(name) {
  const map = {
    auto: "Auto",
    normal: "Normal",
    dark: "Gelap",
    bright: "Terang",
    noisy: "Berisik",
    hot: "Panas",
    stuffy: "Pengap",
    close: "Terlalu dekat",
    absent: "Tidak ada orang",
    live: "Live",
  };
  return map[name] || name;
}

async function fetchJSON(url, options = {}) {
  const response = await fetch(url, {
    headers: { "Content-Type": "application/json", ...(options.headers || {}) },
    ...options,
  });
  if (!response.ok) {
    let detail = `HTTP ${response.status}`;
    try {
      const body = await response.json();
      if (body.detail) detail = body.detail;
    } catch (_) {
      /* ignore */
    }
    throw new Error(detail);
  }
  return response.json();
}

function toast(message, kind = "info") {
  const el = document.createElement("div");
  el.className = `toast ${kind}`;
  el.textContent = message;
  ui.toastContainer.appendChild(el);
  setTimeout(() => {
    el.style.opacity = "0";
    el.style.transform = "translateY(6px)";
    setTimeout(() => el.remove(), 220);
  }, 3800);
}

/* ------------------------------------------------------------------ charts */
function initCharts() {
  if (typeof Chart === "undefined") {
    document.querySelectorAll(".chart-wrap").forEach((wrap) => {
      wrap.innerHTML = '<div style="display:grid;place-items:center;height:100%;color:#8fa1b8;font-size:.75rem;text-align:center;padding:20px">Chart.js tidak ditemukan.<br>Jalankan setup ulang atau cek static/vendor/chart.umd.min.js.</div>';
    });
    return false;
  }

  Chart.defaults.color = "#8fa1b8";
  Chart.defaults.borderColor = "rgba(148, 163, 184, 0.08)";
  Chart.defaults.font.family = '"Segoe UI", system-ui, sans-serif';
  Chart.defaults.font.size = 10;

  const commonScales = {
    x: {
      grid: { color: "rgba(148, 163, 184, 0.05)" },
      ticks: { maxTicksLimit: 6, maxRotation: 0, autoSkip: true },
    },
  };

  const commonPlugins = {
    legend: {
      position: "bottom",
      labels: {
        boxWidth: 8,
        boxHeight: 8,
        usePointStyle: true,
        pointStyle: "circle",
        padding: 14,
        font: { size: 10 },
      },
    },
    tooltip: {
      backgroundColor: "rgba(8, 13, 25, 0.96)",
      borderColor: "rgba(148, 163, 184, 0.22)",
      borderWidth: 1,
      padding: 10,
      mode: "index",
      intersect: false,
      callbacks: {
        label: (ctx) => {
          const unit = ctx.dataset.unit || "";
          const value = ctx.parsed.y;
          return `${ctx.dataset.label}: ${value === null ? "-" : Number(value).toFixed(1)}${unit}`;
        },
      },
    },
  };

  const envCtx = document.getElementById("chartEnv");
  const studioCtx = document.getElementById("chartStudio");
  if (!envCtx || !studioCtx) return false;

  charts = {
    env: new Chart(envCtx, {
      type: "line",
      data: {
        labels: [],
        datasets: [
          {
            label: "Suhu",
            unit: " C",
            data: [],
            borderColor: "#fb923c",
            backgroundColor: "rgba(251, 146, 60, 0.08)",
            fill: true,
            tension: 0.35,
            borderWidth: 2,
            pointRadius: 0,
            yAxisID: "yTemp",
          },
          {
            label: "Kelembapan",
            unit: "%",
            data: [],
            borderColor: "#38bdf8",
            backgroundColor: "rgba(56, 189, 248, 0.06)",
            fill: false,
            tension: 0.35,
            borderWidth: 2,
            pointRadius: 0,
            yAxisID: "yPct",
          },
          {
            label: "Udara",
            unit: "/100",
            data: [],
            borderColor: "#a78bfa",
            backgroundColor: "rgba(167, 139, 250, 0.05)",
            fill: false,
            tension: 0.35,
            borderWidth: 1.6,
            borderDash: [5, 4],
            pointRadius: 0,
            yAxisID: "yPct",
          },
        ],
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        animation: false,
        interaction: { mode: "index", intersect: false },
        plugins: commonPlugins,
        scales: {
          ...commonScales,
          yTemp: {
            position: "left",
            min: 15,
            max: 40,
            grid: { color: "rgba(148, 163, 184, 0.06)" },
            ticks: { callback: (v) => `${v} C`, maxTicksLimit: 5 },
            title: { display: true, text: "Suhu", font: { size: 9 } },
          },
          yPct: {
            position: "right",
            min: 0,
            max: 100,
            grid: { drawOnChartArea: false },
            ticks: { callback: (v) => `${v}`, maxTicksLimit: 5 },
            title: { display: true, text: "% / index", font: { size: 9 } },
          },
        },
      },
    }),
    studio: new Chart(studioCtx, {
      type: "line",
      data: {
        labels: [],
        datasets: [
          {
            label: "Cahaya",
            unit: " lux",
            data: [],
            borderColor: "#facc15",
            backgroundColor: "rgba(250, 204, 21, 0.08)",
            fill: true,
            tension: 0.35,
            borderWidth: 2,
            pointRadius: 0,
            yAxisID: "yLux",
          },
          {
            label: "Noise",
            unit: " dB",
            data: [],
            borderColor: "#fb7185",
            backgroundColor: "rgba(251, 113, 133, 0.04)",
            fill: false,
            tension: 0.35,
            borderWidth: 2,
            pointRadius: 0,
            yAxisID: "yDb",
          },
        ],
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        animation: false,
        interaction: { mode: "index", intersect: false },
        plugins: commonPlugins,
        scales: {
          ...commonScales,
          yLux: {
            position: "left",
            min: 0,
            max: 2000,
            grid: { color: "rgba(148, 163, 184, 0.06)" },
            ticks: { callback: (v) => `${v}`, maxTicksLimit: 5 },
            title: { display: true, text: "Lux", font: { size: 9 } },
          },
          yDb: {
            position: "right",
            min: 0,
            max: 100,
            grid: { drawOnChartArea: false },
            ticks: { callback: (v) => `${v}`, maxTicksLimit: 5 },
            title: { display: true, text: "dB", font: { size: 9 } },
          },
        },
      },
    }),
  };
  return true;
}

function setChartData(points) {
  if (!charts) return;
  const labels = points.map((p) => timeLabel(p.ts));
  charts.env.data.labels = labels;
  charts.env.data.datasets[0].data = points.map((p) => p.temp_c);
  charts.env.data.datasets[1].data = points.map((p) => p.humidity);
  charts.env.data.datasets[2].data = points.map((p) => p.air_quality);
  charts.studio.data.labels = labels;
  charts.studio.data.datasets[0].data = points.map((p) => p.lux);
  charts.studio.data.datasets[1].data = points.map((p) => p.noise_db);
  charts.env.update("none");
  charts.studio.update("none");
  if (points.length) lastReadingTs = points[points.length - 1].ts;
}

function appendPoint(point) {
  if (!charts || !point || point.ts === undefined || point.ts === null) return;
  if (point.ts === lastReadingTs) return;
  lastReadingTs = point.ts;
  const label = timeLabel(point.ts);
  const push = (chart) => {
    if (chart.data.labels.length >= MAX_POINTS) {
      chart.data.labels.shift();
      chart.data.datasets.forEach((dataset) => dataset.data.shift());
    }
    chart.data.labels.push(label);
  };
  push(charts.env);
  charts.env.data.datasets[0].data.push(point.temp_c);
  charts.env.data.datasets[1].data.push(point.humidity);
  charts.env.data.datasets[2].data.push(point.air_quality);
  push(charts.studio);
  charts.studio.data.datasets[0].data.push(point.lux);
  charts.studio.data.datasets[1].data.push(point.noise_db);
  charts.env.update("none");
  charts.studio.update("none");
}

async function loadHistory() {
  try {
    const data = await fetchJSON("/api/history?minutes=15&limit=240");
    setChartData(data.points || []);
  } catch (err) {
    console.warn("Gagal memuat history", err);
  } finally {
    historyLoaded = true;
    if (state && state.reading_ts && state.sensors) {
      appendPoint({ ts: state.reading_ts, ...state.sensors });
    }
  }
}

/* ------------------------------------------------------------------- state */
function renderChecklist(items) {
  if (!items || !items.length) return;
  ui.checklistGrid.innerHTML = "";
  for (const item of items) {
    const row = document.createElement("div");
    row.className = `check-item ${item.status || "unknown"}`;
    const icon = document.createElement("span");
    icon.className = "check-icon";
    icon.textContent =
      item.status === "ok" ? "\u2713" : item.status === "warn" ? "!" : item.status === "bad" ? "\u00d7" : "?";
    const copy = document.createElement("div");
    const title = document.createElement("b");
    title.textContent = item.label;
    const hint = document.createElement("small");
    hint.textContent = item.hint || "";
    copy.appendChild(title);
    copy.appendChild(hint);
    const value = document.createElement("em");
    value.textContent = item.value;
    row.appendChild(icon);
    row.appendChild(copy);
    row.appendChild(value);
    ui.checklistGrid.appendChild(row);
  }
}

function renderAlerts(alerts) {
  const sorted = [...(alerts || [])].sort((a, b) => {
    const rank = { critical: 3, warning: 2, info: 1 };
    return (rank[b.severity] || 0) - (rank[a.severity] || 0);
  });
  ui.alertCount.textContent = String(sorted.length);
  ui.alertsList.innerHTML = "";
  if (!sorted.length) {
    const empty = document.createElement("div");
    empty.className = "alert-empty";
    empty.innerHTML = '<svg><use href="#i-check"/></svg><p>Semua aman. Tidak ada alert aktif.</p>';
    ui.alertsList.appendChild(empty);
    return;
  }
  for (const alert of sorted) {
    const item = document.createElement("div");
    item.className = `alert-item ${alert.severity || "info"}`;
    const icon = document.createElement("span");
    icon.className = "alert-icon";
    icon.innerHTML =
      alert.severity === "info"
        ? '<svg><use href="#i-activity"/></svg>'
        : '<svg><use href="#i-alert"/></svg>';
    const copy = document.createElement("div");
    const message = document.createElement("p");
    message.textContent = alert.message || "";
    copy.appendChild(message);
    if (alert.hint) {
      const hint = document.createElement("small");
      hint.textContent = alert.hint;
      copy.appendChild(hint);
    }
    item.appendChild(icon);
    item.appendChild(copy);
    ui.alertsList.appendChild(item);
  }
}

function updateSensorCard(key, value, max, checklistKey, badgeId, meterId, valueId) {
  const card = $(`sensor-${key}`);
  const badge = $(badgeId);
  const meter = $(meterId);
  const valueEl = $(valueId);
  const item = state?.checklist?.find((entry) => entry.key === checklistKey);
  const status = item?.status || "unknown";
  const level = status === "unknown" ? "unknown" : status;

  card.classList.remove("ok", "warn", "bad", "unknown");
  card.classList.add(level);
  setBadge(badge, status);

  if (value === null || value === undefined) {
    valueEl.textContent = "--";
    meter.style.width = "0%";
    return;
  }
  valueEl.textContent = fmt(value, key === "temp" ? 1 : 0);
  const pct = Math.max(0, Math.min(100, (Number(value) / max) * 100));
  meter.style.width = `${pct}%`;
}

function updateState(next) {
  if (!next) return;
  state = next;
  const sensors = next.sensors || {};
  const hasData = !!next.sensors;
  const session = next.session || {};
  const scores = next.scores || {};
  const alerts = next.alerts || [];

  /* header */
  const mqttOn = !!next.mqtt_connected;
  setPill(ui.mqttPill, mqttOn ? "on" : "off", config?.mqtt?.enabled === false ? "MQTT n/a" : "MQTT");
  if (config?.obs?.enabled) {
    setPill(
      ui.obsPill,
      next.obs_connected ? "on" : "warn",
      next.obs_connected ? "OBS on" : "OBS off"
    );
  } else {
    setPill(ui.obsPill, "off", "OBS n/a");
  }
  if (next.simulated) setPill(ui.devicePill, "warn", "Simulator");
  else if (hasData) setPill(ui.devicePill, "on", "Perangkat");
  else setPill(ui.devicePill, "off", "Perangkat");
  setPill(ui.onairPill, next.on_air ? "live" : "off", next.on_air ? "ON AIR" : "OFF AIR");

  /* hero */
  const ready = Number(scores.ready) || 0;
  setRing(ui.readyRing, ready);
  ui.readyScore.textContent = String(ready);
  const criticalAlerts = alerts.filter((a) => a.severity !== "info");
  ui.heroAlertCount.textContent = String(criticalAlerts.length);
  ui.heroDevice.textContent = next.device_id || "Belum ada perangkat";
  ui.heroLastSeen.textContent = formatAgo(next.last_seen_sec_ago);

  if (!hasData) {
    ui.readyHeadline.textContent = "Menunggu data sensor";
    ui.readySub.textContent = "Jalankan simulator atau hubungkan ESP32 untuk mulai memantau studio.";
    setBadge(ui.checklistStatus, "unknown", "Menunggu data");
  } else if (next.ready_to_live) {
    ui.readyHeadline.textContent = "Siap live. Studio kamu aman.";
    ui.readySub.textContent = "Checklist utama terpenuhi. Tinggal tekan ON AIR saat mulai streaming.";
    setBadge(ui.checklistStatus, "ok", "Siap live");
  } else if (session.active) {
    const issue = (next.checklist || []).find((item) => item.status === "bad") ||
      (next.checklist || []).find((item) => item.status === "warn");
    ui.readyHeadline.textContent = "Ada yang perlu dibenahi sebelum live.";
    ui.readySub.textContent = issue
      ? `${issue.label}: ${issue.value}. ${issue.hint || ""}`.trim()
      : "Cek kembali sensor dan checklist sebelum mulai streaming.";
    const anyBad = (next.checklist || []).some((item) => item.status === "bad");
    setBadge(ui.checklistStatus, anyBad ? "bad" : "warn", anyBad ? "Belum siap" : "Perlu dicek");
  } else {
    ui.readyHeadline.textContent = "Belum ada orang di depan kamera";
    ui.readySub.textContent = "Sesi dan postur akan aktif saat PIR mendeteksi kehadiran.";
    setBadge(ui.checklistStatus, "warn", "Menunggu orang");
  }

  renderChecklist(next.checklist);
  renderAlerts(alerts);

  /* sensors */
  const val = (key) => (sensors[key] === undefined ? null : sensors[key]);
  updateSensorCard("lux", val("lux"), 1500, "light", "luxBadge", "luxMeter", "luxValue");
  updateSensorCard("noise", val("noise_db"), 100, "noise", "noiseBadge", "noiseMeter", "noiseValue");
  updateSensorCard("temp", val("temp_c"), 25, "temp", "tempBadge", "tempMeter", "tempValue");
  updateSensorCard("humidity", val("humidity"), 100, "humidity", "humBadge", "humMeter", "humValue");
  updateSensorCard("air", val("air_quality"), 100, "air", "airBadge", "airMeter", "airValue");
  updateSensorCard("distance", val("distance_cm"), 150, "posture", "distBadge", "distMeter", "distValue");
  if (hasData) {
    ui.presenceFoot.textContent = sensors.presence
      ? "Orang terdeteksi - ideal 50-90 cm"
      : "Tidak ada orang terdeteksi";
    ui.lastUpdate.textContent = `Update ${formatAgo(next.last_seen_sec_ago)}`;
  } else {
    ui.presenceFoot.textContent = "Ideal 50 - 90 cm";
    ui.lastUpdate.textContent = "Menunggu data";
  }

  /* health */
  const health = Number(scores.health) || 0;
  const fatigue = Number(scores.fatigue_risk) || 0;
  setRing(ui.healthRing, health, true);
  ui.healthScore.textContent = String(health);
  ui.fatigueValue.textContent = `${fatigue}%`;
  ui.fatigueBar.style.width = `${Math.max(0, Math.min(100, fatigue))}%`;
  setBadge(ui.fatigueBadge, next.fatigue_model ? "info" : "unknown", next.fatigue_model ? "Model ML" : "Heuristic");
  if (!hasData) ui.fatigueLabel.textContent = "Menunggu data sesi.";
  else if (fatigue < 30) ui.fatigueLabel.textContent = "Risiko rendah. Jaga ritme istirahat dan hidrasi.";
  else if (fatigue < 60) ui.fatigueLabel.textContent = "Mulai lelah. Ambil jeda sebentar dan lihat objek jauh.";
  else ui.fatigueLabel.textContent = "Risiko tinggi. Istirahat sekarang sebelum lanjut live.";
  ui.statSitting.textContent = formatSitting(session.sitting_sec || 0);
  ui.statBreaks.textContent = String(session.breaks || 0);
  ui.statPosture.textContent = String(session.posture_alerts || 0);
  ui.statNoiseAlerts.textContent = String(session.noise_alerts || 0);

  /* session */
  const active = !!session.active;
  ui.sessionTitle.textContent = active ? (next.on_air ? "Live sekarang" : "Sesi berjalan") : "Belum ada sesi";
  setBadge(ui.sessionBadge, active ? (next.on_air ? "bad" : "ok") : "unknown", active ? "Aktif" : "Idle");
  ui.sessionTimer.textContent = formatClock(session.duration_sec || 0);
  ui.onairToggle.setAttribute("aria-pressed", next.on_air ? "true" : "false");
  ui.onairLabel.textContent = next.on_air ? "Matikan ON AIR" : "Mulai ON AIR";
  ui.onairSource.textContent = next.on_air ? sourceLabel(next.on_air_source) : "Manual / OBS";
  ui.breakBtn.disabled = !active;
  ui.stopBtn.disabled = !active;
  document.body.classList.toggle("on-air", !!next.on_air);

  /* scenario */
  const scenario = next.scenario || "auto";
  setBadge(ui.scenarioBadge, scenario === "auto" ? "info" : "warn", scenarioLabel(scenario));
  document.querySelectorAll("[data-scenario]").forEach((button) => {
    button.classList.toggle("active", button.dataset.scenario === scenario);
  });
  if (scenario === "auto") {
    ui.scenarioHint.textContent = "Klik skenario untuk memaksa kondisi selama 45 detik. Berguna saat demo.";
  } else {
    ui.scenarioHint.textContent = `Skenario ${scenarioLabel(scenario)} aktif. Dashboard akan kembali ke auto setelah durasi habis.`;
  }

  /* footer */
  ui.deviceLabel.textContent = next.device_id || "-";

  /* charts */
  if (historyLoaded && next.reading_ts && next.sensors) {
    appendPoint({ ts: next.reading_ts, ...next.sensors });
  }
}

/* ------------------------------------------------------------------- websocket */
function connectWebSocket() {
  const proto = location.protocol === "https:" ? "wss:" : "ws:";
  try {
    ws = new WebSocket(`${proto}//${location.host}/ws`);
  } catch (err) {
    scheduleReconnect();
    return;
  }
  ws.onopen = () => {
    wsRetry = 0;
  };
  ws.onmessage = (event) => {
    try {
      updateState(JSON.parse(event.data));
    } catch (err) {
      console.error("Gagal memproses state WebSocket", err);
    }
  };
  ws.onclose = () => {
    ws = null;
    scheduleReconnect();
  };
  ws.onerror = () => {
    try {
      ws.close();
    } catch (_) {
      /* ignore */
    }
  };
}

function scheduleReconnect() {
  const delay = Math.min(15000, 800 * 2 ** Math.min(wsRetry, WS_MAX_RETRY));
  wsRetry += 1;
  setTimeout(connectWebSocket, delay);
}

async function pollState() {
  if (ws && ws.readyState === WebSocket.OPEN) return;
  try {
    const next = await fetchJSON("/api/state");
    updateState(next);
  } catch (_) {
    /* server mungkin restart */
  }
}

/* -------------------------------------------------------------------- actions */
async function toggleOnAir() {
  if (!state) return;
  const active = !state.on_air;
  ui.onairToggle.disabled = true;
  try {
    const next = await fetchJSON("/api/onair", {
      method: "POST",
      body: JSON.stringify({ active, source: "manual" }),
    });
    updateState(next);
    toast(active ? "ON AIR aktif. Selamat streaming!" : "ON AIR dimatikan.", "success");
  } catch (err) {
    toast(`Gagal mengubah ON AIR: ${err.message}`, "error");
  } finally {
    ui.onairToggle.disabled = false;
  }
}

async function markBreak() {
  ui.breakBtn.disabled = true;
  try {
    const next = await fetchJSON("/api/session/break", { method: "POST", body: "{}" });
    updateState(next);
    toast("Istirahat dicatat. Timer duduk direset.", "success");
  } catch (err) {
    toast(`Gagal mencatat istirahat: ${err.message}`, "error");
  } finally {
    ui.breakBtn.disabled = !state?.session?.active;
  }
}

async function stopSession() {
  ui.stopBtn.disabled = true;
  try {
    const result = await fetchJSON("/api/session/stop", {
      method: "POST",
      body: JSON.stringify({ reason: "manual" }),
    });
    showSummary(result.summary);
    const next = await fetchJSON("/api/state");
    updateState(next);
    toast("Sesi diakhiri. Ringkasan sudah dibuat.", "success");
  } catch (err) {
    toast(`Gagal mengakhiri sesi: ${err.message}`, "error");
  } finally {
    ui.stopBtn.disabled = !state?.session?.active;
  }
}

async function testDiscord() {
  ui.testDiscordBtn.disabled = true;
  try {
    const result = await fetchJSON("/api/test/discord", { method: "POST", body: "{}" });
    toast(result.message || (result.ok ? "Tes terkirim." : "Tes gagal."), result.ok ? "success" : "error");
  } catch (err) {
    toast(`Tes Discord gagal: ${err.message}`, "error");
  } finally {
    ui.testDiscordBtn.disabled = false;
  }
}

async function setScenario(scenario) {
  try {
    const next = await fetchJSON("/api/demo/scenario", {
      method: "POST",
      body: JSON.stringify({ scenario, duration_sec: 45 }),
    });
    updateState(next);
    toast(
      scenario === "auto"
        ? "Simulator kembali ke mode auto."
        : `Skenario ${scenarioLabel(scenario)} aktif selama 45 detik.`,
      "success"
    );
  } catch (err) {
    toast(`Gagal mengganti skenario: ${err.message}`, "error");
  }
}

function showSummary(summary) {
  if (!summary) return;
  ui.summaryTitle.textContent = "Sesi selesai";
  ui.summaryGrid.innerHTML = "";
  const entries = [
    ["Durasi", formatDuration(summary.duration_sec)],
    ["Rata-rata suhu", `${fmt(summary.avg_temp, 1)} C`],
    ["Rata-rata kelembapan", `${fmt(summary.avg_humidity, 0)}%`],
    ["Rata-rata cahaya", `${fmt(summary.avg_lux, 0)} lux`],
    ["Rata-rata noise", `${fmt(summary.avg_noise, 1)} dB`],
    ["Noise puncak", `${fmt(summary.peak_noise, 1)} dB`],
    ["Alert postur", String(summary.posture_alerts || 0)],
    ["Istirahat", String(summary.breaks || 0)],
    ["Ready score", `${fmt(summary.ready_score, 0)}/100`],
    ["Skor kesehatan", `${fmt(summary.health_score, 0)}/100`],
  ];
  for (const [label, value] of entries) {
    const cell = document.createElement("div");
    const span = document.createElement("span");
    span.textContent = label;
    const bold = document.createElement("b");
    bold.textContent = value;
    cell.appendChild(span);
    cell.appendChild(bold);
    ui.summaryGrid.appendChild(cell);
  }
  ui.summaryModal.hidden = false;
}

function closeSummary() {
  ui.summaryModal.hidden = true;
}

/* --------------------------------------------------------------------- init */
async function loadConfig() {
  try {
    config = await fetchJSON("/api/config");
    const mqtt = config.mqtt || {};
    ui.topicLabel.textContent = mqtt.topic_prefix || "-";
  } catch (err) {
    console.warn("Gagal memuat config", err);
  }
}

function bindEvents() {
  ui.onairToggle.addEventListener("click", toggleOnAir);
  ui.breakBtn.addEventListener("click", markBreak);
  ui.stopBtn.addEventListener("click", stopSession);
  ui.testDiscordBtn.addEventListener("click", testDiscord);
  ui.exportBtn.addEventListener("click", () => {
    window.location.href = "/api/export.csv?minutes=60";
  });
  document.querySelectorAll("[data-scenario]").forEach((button) => {
    button.addEventListener("click", () => setScenario(button.dataset.scenario));
  });
  ui.summaryClose.addEventListener("click", closeSummary);
  ui.summaryModal.addEventListener("click", (event) => {
    if (event.target === ui.summaryModal) closeSummary();
  });
  document.addEventListener("keydown", (event) => {
    if (event.key === "Escape") closeSummary();
  });
}

async function init() {
  bindEvents();
  ui.clock.textContent = new Date().toLocaleTimeString("id-ID", { hour12: false });
  setInterval(() => {
    ui.clock.textContent = new Date().toLocaleTimeString("id-ID", { hour12: false });
  }, 1000);

  initCharts();
  await loadConfig();
  try {
    updateState(await fetchJSON("/api/state"));
  } catch (err) {
    toast("Server belum siap. Menunggu koneksi...", "error");
  }
  await loadHistory();
  connectWebSocket();
  pollTimer = setInterval(pollState, 5000);
}

window.addEventListener("beforeunload", () => {
  if (pollTimer) clearInterval(pollTimer);
  if (ws) {
    try {
      ws.close();
    } catch (_) {
      /* ignore */
    }
  }
});

init();
