/* Kanade Core dashboard */
const $ = (sel, root = document) => root.querySelector(sel);
const $$ = (sel, root = document) => Array.from(root.querySelectorAll(sel));

const ICONS = {
  grid: '<rect x="3" y="3" width="7" height="7" rx="2"/><rect x="14" y="3" width="7" height="7" rx="2"/><rect x="3" y="14" width="7" height="7" rx="2"/><rect x="14" y="14" width="7" height="7" rx="2"/>',
  chat: '<path d="M21 12a8 8 0 0 1-8 8H5l-2 2V12a8 8 0 0 1 8-8h2a8 8 0 0 1 8 8Z"/><path d="M8 10h.01M12 10h.01M16 10h.01"/>',
  cpu: '<rect x="5" y="5" width="14" height="14" rx="3"/><path d="M9 9h6v6H9zM9 1v4M15 1v4M9 19v4M15 19v4M1 9h4M1 15h4M19 9h4M19 15h4"/>',
  brain: '<path d="M9.5 3A3.5 3.5 0 0 0 6 6.5V8a3 3 0 0 0-1.5 5.6A3 3 0 0 0 7 19v.5A2.5 2.5 0 0 0 9.5 22h.5V3h-.5Z"/><path d="M14.5 3A3.5 3.5 0 0 1 18 6.5V8a3 3 0 0 1 1.5 5.6A3 3 0 0 1 17 19v.5a2.5 2.5 0 0 1-2.5 2.5H14V3h.5Z"/><path d="M6 9h1M17 9h1M7 15h1M16 15h1"/>',
  users: '<path d="M16 21v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2"/><circle cx="9" cy="7" r="4"/><path d="M22 21v-2a4 4 0 0 0-3-3.87M16 3.13a4 4 0 0 1 0 7.75"/>',
  wrench: '<path d="M14.7 6.3a4 4 0 0 0-5.4 5.4L3 18l3 3 6.3-6.3a4 4 0 0 0 5.4-5.4l-2.1 2.1-3-3 2.1-2.1Z"/>',
  file: '<path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8Z"/><path d="M14 2v6h6M8 13h8M8 17h6"/>',
  sliders: '<path d="M4 21v-7M4 10V3M12 21v-9M12 8V3M20 21v-5M20 12V3"/><path d="M1 14h6M9 8h6M17 16h6"/>',
  logout: '<path d="M9 21H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h4M16 17l5-5-5-5M21 12H9"/>',
  plus: '<path d="M12 5v14M5 12h14"/>',
  search: '<circle cx="11" cy="11" r="7"/><path d="m20 20-3.5-3.5"/>',
  trash: '<path d="M3 6h18M8 6V4h8v2M19 6l-1 14H6L5 6M10 11v6M14 11v6"/>',
  edit: '<path d="M12 20h9"/><path d="M16.5 3.5a2.1 2.1 0 0 1 3 3L7 19l-4 1 1-4Z"/>',
  star: '<path d="m12 3 2.8 5.7 6.2.9-4.5 4.4 1.1 6.2-5.6-3-5.6 3 1.1-6.2L3 9.6l6.2-.9Z"/>',
  refresh: '<path d="M20 11a8 8 0 0 0-14.9-3M4 4v4h4M4 13a8 8 0 0 0 14.9 3M20 20v-4h-4"/>',
  sun: '<circle cx="12" cy="12" r="4"/><path d="M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4"/>',
  moon: '<path d="M21 13A9 9 0 1 1 11 3a7 7 0 0 0 10 10Z"/>',
  menu: '<path d="M4 6h16M4 12h16M4 18h16"/>',
  x: '<path d="M18 6 6 18M6 6l12 12"/>',
  check: '<path d="m20 6-11 11-5-5"/>',
  play: '<path d="m7 4 13 8-13 8Z"/>',
  import: '<path d="M12 3v12M7 10l5 5 5-5M5 21h14"/>',
  arrow: '<path d="M5 12h14M13 6l6 6-6 6"/>',
  shield: '<path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10Z"/><path d="m9 12 2 2 4-4"/>',
  key: '<circle cx="7.5" cy="15.5" r="4.5"/><path d="m11 12 9-9M15 6l3 3M18 3l3 3"/>',
  clock: '<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/>',
  dot: '<circle cx="12" cy="12" r="3"/>'
};

function icon(name, cls = "") {
  return `<svg class="icon ${cls}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${ICONS[name] || ICONS.dot}</svg>`;
}

function esc(value) {
  return String(value ?? "").replace(/[&<>"']/g, (m) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[m]));
}

function fmtNumber(n) {
  return new Intl.NumberFormat("zh-CN").format(Number(n || 0));
}

function fmtTime(ts) {
  if (!ts) return "—";
  const d = new Date(Number(ts) * 1000);
  if (Number.isNaN(d.getTime())) return "—";
  const now = new Date();
  const sameDay = d.toDateString() === now.toDateString();
  return sameDay ? d.toLocaleTimeString("zh-CN", { hour: "2-digit", minute: "2-digit" }) : d.toLocaleDateString("zh-CN", { month: "2-digit", day: "2-digit" });
}

function fmtDuration(seconds) {
  const s = Math.max(0, Number(seconds) || 0);
  const d = Math.floor(s / 86400);
  const h = Math.floor((s % 86400) / 3600);
  const m = Math.floor((s % 3600) / 60);
  if (d) return `${d}天 ${h}小时`;
  if (h) return `${h}小时 ${m}分`;
  return `${m}分钟`;
}

async function api(path, options = {}) {
  const opts = { credentials: "same-origin", ...options };
  opts.headers = { "Content-Type": "application/json", ...(options.headers || {}) };
  const res = await fetch(path, opts);
  let data = null;
  try { data = await res.json(); } catch (_) {}
  if (res.status === 401) {
    location.href = "/login.html";
    throw new Error("未登录");
  }
  if (!res.ok) throw new Error((data && (data.detail || data.message)) || `请求失败 (${res.status})`);
  return data;
}

function toast(message, type = "info") {
  const root = $("#toastRoot");
  const el = document.createElement("div");
  el.className = `toast ${type}`;
  el.innerHTML = `<span class="toast-dot"></span><span>${esc(message)}</span>`;
  root.appendChild(el);
  setTimeout(() => {
    el.style.opacity = "0";
    el.style.transform = "translateY(6px)";
    el.style.transition = ".25s ease";
    setTimeout(() => el.remove(), 260);
  }, 3200);
}

function openModal({ title, desc = "", body, primary = "保存", onPrimary = null, wide = false, danger = false }) {
  const root = $("#modalRoot");
  root.innerHTML = `
    <div class="modal-backdrop" id="modalBackdrop">
      <div class="modal ${wide ? "wide" : ""}" role="dialog" aria-modal="true">
        <div class="modal-head">
          <div><h3>${esc(title)}</h3>${desc ? `<p>${esc(desc)}</p>` : ""}</div>
          <button class="modal-close" id="modalClose" aria-label="关闭">${icon("x")}</button>
        </div>
        <div class="modal-body">${body || ""}</div>
        <div class="modal-foot">
          <button class="btn btn-ghost" id="modalCancel">取消</button>
          <button class="btn ${danger ? "btn-danger" : "btn-primary"}" id="modalPrimary">${esc(primary)}</button>
        </div>
      </div>
    </div>`;
  const close = () => { root.innerHTML = ""; };
  $("#modalClose").onclick = close;
  $("#modalCancel").onclick = close;
  $("#modalBackdrop").addEventListener("click", (e) => { if (e.target.id === "modalBackdrop") close(); });
  const onKey = (e) => { if (e.key === "Escape") { close(); document.removeEventListener("keydown", onKey); } };
  document.addEventListener("keydown", onKey);
  if (onPrimary) {
    $("#modalPrimary").onclick = async () => {
      const btn = $("#modalPrimary");
      btn.disabled = true;
      try { await onPrimary(close); }
      catch (err) { toast(err.message || "操作失败", "error"); }
      finally { btn.disabled = false; }
    };
  } else {
    $("#modalPrimary").style.display = "none";
  }
  return { close, root };
}

function confirmModal(title, message, onYes, primary = "确认") {
  openModal({
    title,
    body: `<p style="margin:0;color:var(--muted);font-size:12.5px;line-height:1.8">${esc(message)}</p>`,
    primary,
    danger: true,
    onPrimary: async (close) => { await onYes(); close(); }
  });
}

const NAV = [
  { id: "overview", label: "总览", icon: "grid", desc: "运行状态与关键指标" },
  { id: "whosin", label: "店务", icon: "star", desc: "在店查询、包场、播报与点数" },
  { id: "sessions", label: "会话", icon: "chat", desc: "群聊与私聊会话" },
  { id: "providers", label: "模型源", icon: "cpu", desc: "远程 LLM 接入" },
  { id: "memory", label: "记忆库", icon: "brain", desc: "长期群知识与手动记录" },
  { id: "players", label: "玩家档案", icon: "users", desc: "群友身份与备注" },
  { id: "tasks", label: "定时任务", icon: "clock", desc: "定时问候与主动消息" },
  { id: "tools", label: "工具与权限", icon: "wrench", desc: "工具开关、授权与审计" },
  { id: "logs", label: "运行日志", icon: "file", desc: "实时运行记录" },
  { id: "settings", label: "设置", icon: "sliders", desc: "Bot、人格与控制台" }
];

const state = { me: null, settings: null, overview: null, logTimer: null, statusTimer: null };

function currentPage() {
  const raw = (location.hash || "#/overview").replace(/^#\//, "");
  return NAV.some((n) => n.id === raw) ? raw : "overview";
}

function initNav() {
  const nav = $("#nav");
  nav.innerHTML = NAV.map((item) => `
    <a class="nav-item" data-page="${item.id}" href="#/${item.id}">
      ${icon(item.icon)}<span>${item.label}</span>
    </a>`).join("");
  $("#logoutBtn").innerHTML = icon("logout");
  $("#menuBtn").innerHTML = icon("menu");
  $("#refreshBtn").innerHTML = icon("refresh");
}

function setTheme(theme) {
  const mode = theme === "dark" ? "dark" : "light";
  document.documentElement.dataset.theme = mode;
  const meta = document.querySelector('meta[name="color-scheme"]');
  if (meta) meta.setAttribute("content", mode);
  localStorage.setItem("kanade_theme", mode);
  const btn = $("#themeBtn");
  if (btn) btn.innerHTML = icon(mode === "dark" ? "sun" : "moon");
}
function toggleTheme() { setTheme(document.documentElement.dataset.theme === "dark" ? "light" : "dark"); }

function updateStatus(ov) {
  if (!ov) return;
  const connected = ov.onebot && ov.onebot.connected;
  const top = $("#topStatus");
  if (top) {
    top.classList.toggle("off", !connected);
    top.innerHTML = `<span class="dot"></span><span>${connected ? "OneBot 在线" : "OneBot 离线"}</span>`;
  }
  const sideDot = $("#sideDot");
  if (sideDot) sideDot.classList.toggle("off", !connected);
  if ($("#sideOnebot")) $("#sideOnebot").textContent = connected ? (ov.onebot.self_id || "在线") : "未连接";
  if ($("#sideProvider")) $("#sideProvider").textContent = ov.provider ? ov.provider.id : "未配置";
  if ($("#sideUptime")) $("#sideUptime").textContent = fmtDuration(ov.uptime);
}

async function refreshStatus() {
  try {
    const ov = await api("/api/overview");
    state.overview = ov;
    updateStatus(ov);
  } catch (_) {}
}

async function route() {
  if (state.logTimer) { clearInterval(state.logTimer); state.logTimer = null; }
  const page = currentPage();
  const meta = NAV.find((n) => n.id === page) || NAV[0];
  $("#pageTitle").textContent = meta.label;
  $("#pageDesc").textContent = meta.desc;
  $$(".nav-item").forEach((el) => el.classList.toggle("active", el.dataset.page === page));
  $("#sidebar").classList.remove("open");
  $("#view").innerHTML = `<div class="loading-card"><div class="spinner"></div><p>正在加载…</p></div>`;
  try {
    const fn = { overview: renderOverview, whosin: renderWhosin, sessions: renderSessions, providers: renderProviders, memory: renderMemory, players: renderPlayers, tasks: renderTasks, tools: renderTools, logs: renderLogs, settings: renderSettings }[page];
    await fn();
  } catch (err) {
    $("#view").innerHTML = `<div class="card"><div class="empty-state"><div class="empty-icon">${icon("x")}</div><h4>加载失败</h4><p>${esc(err.message || err)}</p></div></div>`;
  }
}

/* ---------------- overview ---------------- */
function dailyFill(daily) {
  const map = new Map((daily || []).map((d) => [d.date, d.count]));
  const out = [];
  for (let i = 6; i >= 0; i--) {
    const d = new Date();
    d.setDate(d.getDate() - i);
    const key = `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
    out.push({ date: key, label: `${d.getMonth() + 1}/${d.getDate()}`, count: map.get(key) || 0 });
  }
  return out;
}

async function renderOverview() {
  const [ov, settings] = await Promise.all([api("/api/overview"), api("/api/settings")]);
  state.overview = ov;
  state.settings = settings;
  updateStatus(ov);
  const s = ov.stats || {};
  const tools = ov.tools || {};
  const daily = dailyFill(s.daily);
  const max = Math.max(1, ...daily.map((d) => d.count));
  const hour = new Date().getHours();
  const hello = hour < 6 ? "夜深了" : hour < 12 ? "早上好" : hour < 18 ? "下午好" : "晚上好";
  const connected = ov.onebot && ov.onebot.connected;
  const provider = ov.provider;
  const settingsBot = settings.bot || {};
  const recent = ov.recent || [];

  $("#view").innerHTML = `
    <section class="hero">
      <div>
        <p class="eyebrow">KANADE CORE · CONTROL ROOM</p>
        <h2>${hello}，<span>${esc(ov.bot || "小奏")}</span> 在这里。</h2>
        <p>${connected ? "OneBot 已连接，所有消息管线正常待机。" : "OneBot 还没有连接，去 NapCat 把反向 WS 指向本应用即可。"} 当前默认模型：<b>${provider ? esc(provider.model) : "未配置"}</b>。</p>
        <div class="hero-actions">
          <button class="btn btn-primary" id="quickTest">${icon("play")} 测试模型</button>
          <button class="btn" id="quickImport">${icon("import")} 导入 AstrBot 数据</button>
          <button class="btn btn-ghost" id="quickSessions">${icon("chat")} 查看会话</button>
        </div>
      </div>
      <div class="hero-orbit" aria-hidden="true">
        <div class="orbit-ring"></div><div class="orbit-ring two"></div>
        <div class="orbit-core">K</div>
      </div>
    </section>

    <div class="stats-grid">
      <div class="stat-card"><div class="stat-top"><div class="stat-icon">${icon("chat")}</div><span class="stat-note">累计</span></div><div class="stat-value">${fmtNumber(s.total_messages)}</div><div class="stat-label">消息总数</div></div>
      <div class="stat-card"><div class="stat-top"><div class="stat-icon pink">${icon("chat")}</div><span class="stat-note">${fmtNumber(s.today_messages)} 今日</span></div><div class="stat-value">${fmtNumber(s.total_sessions)}</div><div class="stat-label">活跃会话</div></div>
      <div class="stat-card"><div class="stat-top"><div class="stat-icon cyan">${icon("brain")}</div><span class="stat-note">长期</span></div><div class="stat-value">${fmtNumber(s.total_memories)}</div><div class="stat-label">记忆条目</div></div>
      <div class="stat-card"><div class="stat-top"><div class="stat-icon green">${icon("users")}</div><span class="stat-note">档案</span></div><div class="stat-value">${fmtNumber(s.total_players)}</div><div class="stat-label">玩家档案</div></div>
    </div>

    <div class="grid-2">
      <div class="card">
        <div class="card-head"><div><h3>最近 7 天消息</h3><p>消息量（条）</p></div><div class="card-actions"><span class="badge purple">${fmtNumber(s.total_messages)} 总计</span></div></div>
        <div class="chart">
          ${daily.map((d) => `<div class="chart-col" title="${d.date} · ${d.count} 条"><span class="chart-value">${d.count}</span><div class="chart-bar" style="height:${Math.max(4, Math.round((d.count / max) * 140))}px"></div><span class="chart-label">${d.label}</span></div>`).join("")}
        </div>
      </div>
      <div class="card">
        <div class="card-head"><div><h3>运行状态</h3><p>核心组件与权限概览</p></div></div>
        <div class="status-list">
          <div class="status-row"><span class="status-dot ${connected ? "" : "off"}"></span><span class="status-key">OneBot</span><span class="status-val">${connected ? "已连接" : "未连接"}</span><span class="status-extra">${connected && ov.onebot.self_id ? "QQ " + esc(ov.onebot.self_id) : ""}</span></div>
          <div class="status-row"><span class="status-dot ${provider ? "" : "off"}"></span><span class="status-key">模型源</span><span class="status-val">${provider ? esc(provider.id) : "未配置"}</span><span class="status-extra">${provider ? esc(provider.model) : ""}</span></div>
          <div class="status-row"><span class="status-dot"></span><span class="status-key">唤醒前缀</span><span class="status-val">${esc((settingsBot.wake_prefixes || []).join(" / ") || "—")}</span><span class="status-extra">${(settingsBot.allowed_groups || []).length} 个群</span></div>
          <div class="status-row"><span class="status-dot ${tools.pc_enabled ? "" : "off"}"></span><span class="status-key">电脑控制</span><span class="status-val">${tools.pc_enabled ? "已开启" : "已关闭"}</span><span class="status-extra">${tools.opencode_enabled ? "OpenCode 开启" : ""}</span></div>
          <div class="status-row"><span class="status-dot"></span><span class="status-key">运行时间</span><span class="status-val">${fmtDuration(ov.uptime)}</span><span class="status-extra">uptime</span></div>
        </div>
      </div>
    </div>

    <div class="card">
      <div class="card-head"><div><h3>最近消息</h3><p>从群聊与私聊中捕获的最新内容</p></div><div class="card-actions"><button class="btn btn-sm" id="recentSessions">全部会话 ${icon("arrow")}</button></div></div>
      ${recent.length ? `<div class="table-wrap"><table class="table"><thead><tr><th>会话</th><th>发送者</th><th>内容</th><th>时间</th></tr></thead><tbody>
        ${recent.slice().reverse().map((m) => `<tr><td class="mono">${esc(m.umo)}</td><td>${esc(m.sender_name || m.sender_id)}</td><td><div class="cell-title">${esc(m.content)}</div></td><td class="muted">${fmtTime(m.created_at)}</td></tr>`).join("")}
      </tbody></table></div>` : `<div class="empty-state"><div class="empty-icon">${icon("chat")}</div><h4>还没有消息</h4><p>把 NapCat 的反向 WS 指向 <span class="mono">ws://127.0.0.1:6201/onebot/ws</span>，然后让群友发一句话。</p></div>`}
    </div>`;

  $("#quickTest").onclick = testChatModal;
  $("#quickSessions").onclick = () => { location.hash = "#/sessions"; };
  $("#recentSessions").onclick = () => { location.hash = "#/sessions"; };
  $("#quickImport").onclick = () => confirmModal("导入 AstrBot 数据", "会导入模型源、人格、玩家档案与长期记忆；已有数据不会被清空。", async () => {
    const result = await api("/api/import/astrbot", { method: "POST", body: JSON.stringify({ force: false }) });
    toast(`导入完成：${result.summary.providers || 0} 个模型源 / ${result.summary.players || 0} 位玩家 / ${result.summary.memories || 0} 条记忆`, "info");
    route();
  }, "开始导入");
}

/* ---------------- whosin ---------------- */
function fmtMs(ms) {
  if (!ms) return "—";
  const d = new Date(Number(ms));
  if (Number.isNaN(d.getTime())) return "—";
  return d.toLocaleString("zh-CN", { month: "2-digit", day: "2-digit", hour: "2-digit", minute: "2-digit" });
}

async function renderWhosin() {
  const data = await api("/api/whosin");
  const cfg = data.config || {};
  const stats = data.stats || {};
  const bookings = data.bookings || [];
  const points = data.points || [];
  const presence = data.presence || {};
  const activeIds = new Set((data.active_bookings || []).map((b) => Number(b.id)));
  $("#view").innerHTML = `
    <div class="page-head"><div><h2>店务</h2><p>在店查询、进离店播报、包场、点数与 whosin 数据。</p></div><div class="page-actions"><span class="badge ${data.configured ? "green" : "yellow"}"><span class="dot"></span>${data.configured ? "Bot API 已配置" : "Bot API 未配置"}</span><span class="badge ${cfg.presence_notify_enable ? "green" : "red"}"><span class="dot"></span>${cfg.presence_notify_enable ? "播报已开" : "播报已关"}</span></div></div>
    <div class="stats-grid">
      <div class="stat-card"><div class="stat-top"><div class="stat-icon">${icon("users")}</div><span class="stat-note">档案</span></div><div class="stat-value">${fmtNumber(stats.players)}</div><div class="stat-label">玩家</div></div>
      <div class="stat-card"><div class="stat-top"><div class="stat-icon cyan">${icon("brain")}</div><span class="stat-note">长期</span></div><div class="stat-value">${fmtNumber(stats.memories)}</div><div class="stat-label">记忆</div></div>
      <div class="stat-card"><div class="stat-top"><div class="stat-icon pink">${icon("clock")}</div><span class="stat-note">登记</span></div><div class="stat-value">${fmtNumber(stats.bookings)}</div><div class="stat-label">包场</div></div>
      <div class="stat-card"><div class="stat-top"><div class="stat-icon green">${icon("star")}</div><span class="stat-note">客户</span></div><div class="stat-value">${fmtNumber(stats.points)}</div><div class="stat-label">点数账户</div></div>
    </div>

    <div class="grid-2">
      <div class="card">
        <div class="card-head"><div><h3>连接与播报</h3><p>站点 Bot API、图片和进离店轮询</p></div><div class="card-actions"><button class="btn btn-sm" id="wTest">${icon("play")} 测试查询</button><button class="btn btn-sm" id="wTick">${icon("refresh")} 立即检查</button></div></div>
        <div class="form-grid">
          <label class="field full"><span>站点地址（每行一个，HTTPS）</span><textarea class="textarea" id="wUrls" style="min-height:64px">${esc((cfg.target_urls || []).join("\n"))}</textarea></label>
          <label class="field"><span>机器人 QQ</span><input class="input" id="wBotQq" value="${esc(cfg.bot_qqid || "")}" placeholder="100000001"></label>
          <label class="field"><span>Bot 明钥 ${cfg.bot_api_key_set ? "（已配置，留空保持）" : ""}</span><input class="input" id="wKey" type="password" placeholder="${cfg.bot_api_key_set ? "留空保持现有明钥" : "填写站点 Bot 明钥"}"></label>
          <label class="field full"><span>允许的群（每行一个，留空=不限制）</span><textarea class="textarea" id="wGroups" style="min-height:64px">${esc((cfg.allowed_groups || []).join("\n"))}</textarea></label>
          <label class="field full"><span>播报目标（napcat:GroupMessage:群号，每行一个）</span><textarea class="textarea" id="wPresenceTargets" style="min-height:64px">${esc((cfg.presence_targets || []).join("\n"))}</textarea></label>
          <label class="field"><span>播报间隔（秒）</span><input class="input" id="wPresenceInterval" type="number" value="${Number(cfg.presence_check_interval_seconds || 30)}"></label>
          <label class="field"><span>播报前缀</span><input class="input" id="wPrefix" value="${esc(cfg.presence_prefix || "【Kanade】")}"></label>
          <div class="form-row"><div class="form-row-copy"><strong>启用店务模块</strong><span>关闭后所有 /j、/bd、包场等指令停止响应</span></div><label class="switch"><input type="checkbox" id="wEnabled" ${cfg.enabled !== false ? "checked" : ""}><span></span></label></div>
          <div class="form-row"><div class="form-row-copy"><strong>随文本发图片</strong><span>本机 Pillow 渲染，不依赖浏览器</span></div><label class="switch"><input type="checkbox" id="wImage" ${cfg.enable_image !== false ? "checked" : ""}><span></span></label></div>
          <div class="form-row"><div class="form-row-copy"><strong>进离店自动播报</strong><span>需要 OneBot 在线；首次只建立基线</span></div><label class="switch"><input type="checkbox" id="wPresence" ${cfg.presence_notify_enable ? "checked" : ""}><span></span></label></div>
          <div class="form-row"><div class="form-row-copy"><strong>允许私聊指令</strong><span>默认只响应群聊</span></div><label class="switch"><input type="checkbox" id="wPrivate" ${cfg.allow_private_chat ? "checked" : ""}><span></span></label></div>
        </div>
        <button class="btn btn-primary mt-2" id="wSave">${icon("check")} 保存店务设置</button>
        <p class="hint">密钥、Cookie 与站点密码只在保存时写入本机 SQLite；页面只显示“已配置”，不会回显。</p>
      </div>

      <div class="card">
        <div class="card-head"><div><h3>最近在店快照</h3><p>${presence.updated ? "更新于 " + esc(presence.updated) : "还没有轮询基线"}</p></div><span class="badge purple">${fmtNumber(presence.count)} 人</span></div>
        ${(presence.players || []).length ? `<div class="table-wrap"><table class="table"><thead><tr><th>玩家</th><th>角色</th><th>入店</th></tr></thead><tbody>${presence.players.map((u) => `<tr><td>${esc(u.name || "群友")}</td><td><span class="badge">${esc(u.role || "player")}</span></td><td class="muted">${fmtMs(u.entered_ms)}</td></tr>`).join("")}</tbody></table></div>` : `<div class="empty-state"><div class="empty-icon">${icon("users")}</div><h4>暂无快照</h4><p>配置 Bot API 后点“立即检查”建立基线。</p></div>`}
        <div class="card-head" style="margin-top:18px"><div><h3>包场登记</h3><p>包场时段 /j 返回提示</p></div></div>
        <div class="row"><input class="input" id="wBookingText" placeholder="包场 舞萌 10日14时~16时" style="flex:1"><button class="btn btn-primary" id="wBookingAdd">${icon("plus")} 登记</button></div>
        ${bookings.length ? `<div class="table-wrap" style="margin-top:10px"><table class="table"><thead><tr><th>机台</th><th>时间</th><th>状态</th><th></th></tr></thead><tbody>${bookings.map((b) => `<tr><td>${esc(b.machine)}</td><td class="muted">${fmtMs(b.start_ms)} → ${fmtMs(b.end_ms)}</td><td>${activeIds.has(Number(b.id)) ? `<span class="badge green">进行中</span>` : `<span class="badge">已登记</span>`}</td><td><button class="icon-btn" data-bdel="${b.id}" title="删除">${icon("trash")}</button></td></tr>`).join("")}</tbody></table></div>` : `<div class="empty-state" style="padding:18px"><p>还没有包场登记。</p></div>`}
      </div>
    </div>

    <div class="card mt-2">
      <div class="card-head"><div><h3>点数账户</h3><p>本地 /bz 增点；不代替站点余额</p></div><div class="row"><input class="input" id="wPointQq" placeholder="QQ" style="width:150px"><input class="input" id="wPointDelta" type="number" placeholder="+10" style="width:100px"><button class="btn btn-sm btn-primary" id="wPointAdd">${icon("plus")} 加点</button></div></div>
      ${points.length ? `<div class="table-wrap"><table class="table"><thead><tr><th>QQ</th><th>点数</th><th>更新时间</th><th></th></tr></thead><tbody>${points.map((p) => `<tr><td class="mono">${esc(p.qq)}</td><td><b>${fmtNumber(p.points)}</b></td><td class="muted">${fmtTime(p.updated_at)}</td><td><button class="icon-btn" data-pdel="${esc(p.qq)}" title="删除">${icon("trash")}</button></td></tr>`).join("")}</tbody></table></div>` : `<div class="empty-state" style="padding:18px"><p>还没有点数账户。</p></div>`}
    </div>`;

  $("#wSave").onclick = async () => {
    const payload = {
      enabled: $("#wEnabled").checked,
      target_urls: $("#wUrls").value.split("\n").map((s) => s.trim()).filter(Boolean),
      bot_qqid: $("#wBotQq").value.trim(),
      allowed_groups: $("#wGroups").value.split("\n").map((s) => s.trim()).filter(Boolean),
      presence_targets: $("#wPresenceTargets").value.split("\n").map((s) => s.trim()).filter(Boolean),
      presence_check_interval_seconds: Number($("#wPresenceInterval").value) || 30,
      presence_prefix: $("#wPrefix").value.trim() || "【Kanade】",
      enable_image: $("#wImage").checked,
      presence_notify_enable: $("#wPresence").checked,
      allow_private_chat: $("#wPrivate").checked
    };
    const key = $("#wKey").value.trim();
    if (key) payload.bot_api_key = key;
    try {
      await api("/api/whosin/config", { method: "PUT", body: JSON.stringify(payload) });
      toast("店务设置已保存", "info"); route();
    } catch (e) { toast(e.message, "error"); }
  };
  $("#wTest").onclick = async () => {
    try {
      const r = await api("/api/whosin/test", { method: "POST", body: "{}" });
      openModal({ title: "在店查询测试", desc: `${r.players} 位玩家 / ${r.users} 条记录`, body: `<div class="chat-bubble" style="max-width:100%;white-space:pre-wrap">${esc(r.text)}</div>`, primary: "关闭", onPrimary: (close) => close() });
    } catch (e) { toast(e.message, "error"); }
  };
  $("#wTick").onclick = async () => {
    try {
      const r = await api("/api/whosin/presence/tick", { method: "POST", body: "{}" });
      toast(`检查完成：进 ${r.result.entered || 0} / 离 ${r.result.left || 0} / 发送 ${r.result.sent || 0}`, "info");
      route();
    } catch (e) { toast(e.message, "error"); }
  };
  $("#wBookingAdd").onclick = async () => {
    try {
      await api("/api/whosin/bookings", { method: "POST", body: JSON.stringify({ text: $("#wBookingText").value.trim() }) });
      toast("包场已登记", "info"); route();
    } catch (e) { toast(e.message, "error"); }
  };
  $$("[data-bdel]").forEach((btn) => btn.onclick = () => confirmModal("删除包场", "确定删除这条登记吗？", async () => {
    await api(`/api/whosin/bookings/${btn.dataset.bdel}`, { method: "DELETE" });
    toast("已删除", "info"); route();
  }, "删除"));
  $("#wPointAdd").onclick = async () => {
    try {
      const r = await api("/api/whosin/points", { method: "POST", body: JSON.stringify({ qq: $("#wPointQq").value.trim(), delta: Number($("#wPointDelta").value) }) });
      toast(`已更新，余额 ${r.balance} 点`, "info"); route();
    } catch (e) { toast(e.message, "error"); }
  };
  $$("[data-pdel]").forEach((btn) => btn.onclick = () => confirmModal("删除点数账户", "只会删除本地记录，不影响站点余额。", async () => {
    await api(`/api/whosin/points/${encodeURIComponent(btn.dataset.pdel)}`, { method: "DELETE" });
    toast("已删除", "info"); route();
  }, "删除"));
}

/* ---------------- sessions ---------------- */
async function renderSessions() {
  const data = await api("/api/sessions");
  const sessions = data.sessions || [];
  $("#view").innerHTML = `
    <div class="page-head"><div><h2>会话</h2><p>每个 OneBot 会话的上下文与消息记录。</p></div><div class="page-actions"><span class="badge purple">${sessions.length} 个会话</span></div></div>
    <div class="card">
      ${sessions.length ? `<div class="table-wrap"><table class="table"><thead><tr><th>会话</th><th>类型</th><th>最近消息</th><th>消息数</th><th>操作</th></tr></thead><tbody>
        ${sessions.map((s) => `<tr><td><div class="cell-main"><div class="avatar-sm">${s.type === "group" ? "群" : "私"}</div><div><div class="cell-title">${esc(s.title)}</div><div class="cell-sub mono">${esc(s.umo)}</div></div></div></td><td><span class="badge">${s.type === "group" ? "群聊" : "私聊"}</span></td><td class="muted">${fmtTime(s.last_message_at)}</td><td>${fmtNumber(s.message_count)}</td><td><div class="row"><button class="btn btn-sm" data-view="${esc(s.umo)}">${icon("chat")} 查看</button><button class="btn btn-sm btn-danger" data-clear="${esc(s.umo)}">${icon("trash")}</button></div></td></tr>`).join("")}
      </tbody></table></div>` : `<div class="empty-state"><div class="empty-icon">${icon("chat")}</div><h4>还没有会话</h4><p>OneBot 连接并收到消息后，这里会自动出现会话。</p></div>`}
    </div>`;
  $$("[data-view]").forEach((btn) => btn.onclick = () => openSession(btn.dataset.view));
  $$("[data-clear]").forEach((btn) => btn.onclick = () => confirmModal("清空会话", "将删除该会话在本地数据库中的消息记录，不影响 OneBot 本身。", async () => {
    await api(`/api/sessions/${encodeURIComponent(btn.dataset.clear)}`, { method: "DELETE" });
    toast("会话已清空", "info"); route();
  }, "清空"));
}

async function openSession(umo) {
  const data = await api(`/api/sessions/${encodeURIComponent(umo)}/messages`);
  const rows = data.messages || [];
  openModal({
    title: "会话消息",
    desc: umo,
    wide: true,
    primary: "关闭",
    onPrimary: (close) => close(),
    body: `<div class="chat-list">${rows.length ? rows.map((m) => `<div class="chat-row ${m.role === "assistant" ? "assistant" : ""}"><div class="avatar-sm">${m.role === "assistant" ? "K" : "友"}</div><div><div class="chat-bubble">${esc(m.content)}</div><div class="chat-meta">${esc(m.sender_name || m.sender_id)} · ${fmtTime(m.created_at)}</div></div></div>`).join("") : `<div class="empty-state"><p>暂无消息</p></div>`}</div>`
  });
}

/* ---------------- providers ---------------- */
async function renderProviders() {
  const data = await api("/api/providers");
  const providers = data.providers || [];
  $("#view").innerHTML = `
    <div class="page-head"><div><h2>模型源</h2><p>所有请求走远程 OpenAI 兼容接口，不在本机部署 LLM。</p></div><div class="page-actions"><button class="btn btn-primary" id="addProvider">${icon("plus")} 添加模型源</button></div></div>
    ${providers.length ? `<div class="provider-grid">${providers.map((p) => `
      <div class="provider-card ${p.is_default ? "is-default" : ""}">
        <div class="provider-head"><div class="provider-logo">${esc((p.name || "M").slice(0, 1).toUpperCase())}</div><div style="min-width:0"><div class="provider-name">${esc(p.name)} ${p.is_default ? `<span class="badge purple">${icon("star")} 默认</span>` : ""}</div><div class="provider-model">${esc(p.model)}</div></div></div>
        <div class="provider-meta"><div class="row"><b>地址</b><span>${esc(p.base_url)}</span></div><div class="row"><b>密钥</b><span>${p.key_set ? esc(p.key_hint || "已配置") : "未配置"}</span></div><div class="row"><b>状态</b><span class="badge ${p.enabled ? "green" : "red"}"><span class="dot"></span>${p.enabled ? "已启用" : "已停用"}</span></div></div>
        <div class="provider-actions"><button class="btn btn-sm" data-test="${esc(p.id)}">${icon("play")} 测试</button><button class="btn btn-sm" data-edit="${esc(p.id)}">${icon("edit")} 编辑</button><button class="btn btn-sm btn-danger" data-delete="${esc(p.id)}">${icon("trash")}</button></div>
        ${!p.is_default ? `<button class="btn btn-sm mt-1" data-default="${esc(p.id)}" style="width:100%">设为默认</button>` : ""}
      </div>`).join("")}</div>` : `<div class="card"><div class="empty-state"><div class="empty-icon">${icon("cpu")}</div><h4>还没有模型源</h4><p>添加一个 OpenAI 兼容服务，例如 DeepSeek / OpenCode Go，然后设为默认。</p><button class="btn btn-primary mt-2" id="emptyAdd">${icon("plus")} 添加第一个模型源</button></div></div>`}
  `;
  const add = () => providerModal(null);
  if ($("#addProvider")) $("#addProvider").onclick = add;
  if ($("#emptyAdd")) $("#emptyAdd").onclick = add;
  $$("[data-edit]").forEach((btn) => btn.onclick = () => providerModal(providers.find((p) => p.id === btn.dataset.edit)));
  $$("[data-test]").forEach((btn) => btn.onclick = async () => {
    btn.disabled = true; btn.innerHTML = `${icon("refresh")} 测试中`;
    try { const r = await api(`/api/providers/${encodeURIComponent(btn.dataset.test)}/test`, { method: "POST" }); toast(`连接成功 · ${r.latency_ms}ms · ${r.reply}`, "info"); }
    catch (e) { toast(e.message, "error"); }
    finally { btn.disabled = false; btn.innerHTML = `${icon("play")} 测试`; }
  });
  $$("[data-default]").forEach((btn) => btn.onclick = async () => { await api(`/api/providers/${encodeURIComponent(btn.dataset.default)}/default`, { method: "POST" }); toast("已设为默认模型源", "info"); route(); });
  $$("[data-delete]").forEach((btn) => btn.onclick = () => confirmModal("删除模型源", "删除后将无法使用该模型源。", async () => { await api(`/api/providers/${encodeURIComponent(btn.dataset.delete)}`, { method: "DELETE" }); toast("已删除", "info"); route(); }, "删除"));
}

async function providerModal(provider) {
  const editing = !!provider;
  const body = `<form id="providerForm" autocomplete="off" class="form-grid">
    <label class="field"><span>ID</span><input class="input" name="id" value="${esc(provider?.id || "")}" ${editing ? "readonly" : ""} placeholder="deepseek-go"></label>
    <label class="field"><span>显示名称</span><input class="input" name="name" value="${esc(provider?.name || "")}" placeholder="OpenCode Go"></label>
    <label class="field full"><span>API Base</span><input class="input" name="base_url" value="${esc(provider?.base_url || "")}" placeholder="https://.../v1"></label>
    <label class="field"><span>模型</span><input class="input" name="model" value="${esc(provider?.model || "")}" placeholder="deepseek-v4.1-flash"></label>
    <label class="field"><span>API Key ${editing ? "（留空保持不变）" : ""}</span><input class="input" name="api_key" type="password" placeholder="${editing ? "留空保持现有密钥" : "sk-..."}"></label>
    <label class="field full"><span>额外 Headers（JSON，可选）</span><input class="input" name="headers" value='${esc(JSON.stringify(provider?.headers || {}))}' placeholder='{"x-opencode-session":"..."}'></label>
    <label class="field full"><span>额外 Body（JSON，可选）</span><input class="input" name="extra_body" value='${esc(JSON.stringify(provider?.extra_body || {}))}' placeholder='{"max_tokens":8192}'></label>
    <div class="form-row full"><div class="form-row-copy"><strong>启用</strong><span>关闭后不会参与调用</span></div><label class="switch"><input type="checkbox" name="enabled" ${provider?.enabled !== false ? "checked" : ""}><span></span></label></div>
    <div class="form-row full"><div class="form-row-copy"><strong>设为默认</strong><span>所有对话优先使用它</span></div><label class="switch"><input type="checkbox" name="is_default" ${provider?.is_default ? "checked" : ""}><span></span></label></div>
  </form>`;
  openModal({
    title: editing ? "编辑模型源" : "添加模型源",
    desc: "OpenAI 兼容接口 · 仅远程调用",
    body,
    primary: editing ? "保存修改" : "添加模型源",
    onPrimary: async (close) => {
      const f = $("#providerForm");
      const data = {
        id: f.id.value.trim(),
        name: f.name.value.trim() || f.id.value.trim(),
        base_url: f.base_url.value.trim(),
        model: f.model.value.trim(),
        api_key: f.api_key.value.trim(),
        headers: JSON.parse(f.headers.value || "{}"),
        extra_body: JSON.parse(f.extra_body.value || "{}"),
        enabled: f.enabled.checked,
        is_default: f.is_default.checked
      };
      if (editing) {
        if (!data.api_key) delete data.api_key;
        await api(`/api/providers/${encodeURIComponent(provider.id)}`, { method: "PUT", body: JSON.stringify(data) });
      } else {
        await api("/api/providers", { method: "POST", body: JSON.stringify(data) });
      }
      close(); toast(editing ? "模型源已更新" : "模型源已添加", "info"); route();
    }
  });
}

/* ---------------- memory ---------------- */
async function renderMemory() {
  const data = await api("/api/memories");
  const memories = data.memories || [];
  $("#view").innerHTML = `
    <div class="page-head"><div><h2>记忆库</h2><p>长期有效的群知识；会自动作为上下文注入对话。</p></div><div class="page-actions"><button class="btn btn-primary" id="addMemory">${icon("plus")} 添加记忆</button><button class="btn" id="importMemory">${icon("import")} 从 AstrBot 导入</button></div></div>
    <div class="card">
      <div class="filter-bar"><div class="search-wrap">${icon("search")}<input class="input" id="memorySearch" placeholder="搜索记忆内容…"></div><span class="badge purple">${memories.length} 条</span></div>
      <div class="list" id="memoryList">${memoryRows(memories)}</div>
    </div>
    <div class="card mt-2">
      <div class="card-head"><div><h3>说明</h3><p>记忆库与玩家档案是分开的</p></div></div>
      <div class="stack muted" style="font-size:12px;line-height:1.8">
        <div>· 群记忆：全群通用知识，例如店规、机台、活动、黑话与梗，不应包含个人隐私。</div>
        <div>· 玩家档案：某个群友的身份、性格、备注，走「玩家档案」页面维护。</div>
        <div>· 角色要求记住时，也可以用 <span class="mono">remember</span> 工具写入。</div>
      </div>
    </div>`;
  const refreshRows = (q = "") => {
    const list = memories.filter((m) => !q || m.content.toLowerCase().includes(q.toLowerCase()));
    $("#memoryList").innerHTML = memoryRows(list);
    bindMemoryRows();
  };
  const bindMemoryRows = () => {
    $$("[data-memory-delete]").forEach((btn) => btn.onclick = () => confirmModal("删除记忆", "确定要删除这条长期记忆吗？", async () => {
      await api(`/api/memories/${btn.dataset.memoryDelete}`, { method: "DELETE" });
      toast("已删除", "info"); route();
    }, "删除"));
  };
  bindMemoryRows();
  $("#memorySearch").oninput = (e) => refreshRows(e.target.value);
  $("#addMemory").onclick = () => openModal({
    title: "添加长期记忆", desc: "只写全群通用、长期有效的信息",
    body: `<label class="field"><span>内容</span><textarea class="textarea" id="memoryContent" placeholder="例如：包夜价格 66 元，凌晨 3:00-7:00 闸机无法入场。"></textarea></label>`,
    primary: "保存记忆",
    onPrimary: async (close) => {
      const content = $("#memoryContent").value.trim();
      if (!content) throw new Error("内容不能为空");
      await api("/api/memories", { method: "POST", body: JSON.stringify({ content }) });
      close(); toast("记忆已添加", "info"); route();
    }
  });
  $("#importMemory").onclick = async () => {
    try {
      const r = await api("/api/import/astrbot", { method: "POST", body: JSON.stringify({ force: false }) });
      toast(`已导入 ${r.summary.memories || 0} 条记忆`, "info"); route();
    } catch (e) { toast(e.message, "error"); }
  };
}

function memoryRows(memories) {
  if (!memories.length) return `<div class="empty-state"><div class="empty-icon">${icon("brain")}</div><h4>记忆库是空的</h4><p>导入 AstrBot 记忆，或手动添加一条。</p></div>`;
  return memories.map((m) => `<div class="list-item"><div class="list-marker">记</div><div class="list-content"><p>${esc(m.content)}</p><div class="list-meta"><span class="badge">${esc(m.scope || "group")}</span><span>${esc(m.source || "manual")}</span><span>${fmtTime(m.created_at)}</span></div></div><div class="list-actions"><button class="icon-btn" data-memory-delete="${m.id}" title="删除">${icon("trash")}</button></div></div>`).join("");
}

/* ---------------- players ---------------- */
async function renderPlayers() {
  const data = await api("/api/players");
  const players = data.players || [];
  $("#view").innerHTML = `
    <div class="page-head"><div><h2>玩家档案</h2><p>群友的称呼、身份、标签与个人备注；不会混入群记忆。</p></div><div class="page-actions"><span class="badge purple">${players.length} 位</span></div></div>
    <div class="card">
      <div class="filter-bar"><div class="search-wrap">${icon("search")}<input class="input" id="playerSearch" placeholder="搜索群名片 / QQ…"></div></div>
      <div class="table-wrap"><table class="table"><thead><tr><th>玩家</th><th>身份</th><th>标签</th><th>档案摘要</th><th>操作</th></tr></thead><tbody id="playerRows"></tbody></table></div>
    </div>`;
  const renderRows = (q = "") => {
    const rows = players.filter((p) => !q || (p.qq || "").includes(q) || (p.names || []).join(" ").toLowerCase().includes(q.toLowerCase()));
    $("#playerRows").innerHTML = rows.length ? rows.map((p) => `<tr><td><div class="cell-main"><div class="avatar-sm">${esc((p.names || [])[0]?.slice(0, 1) || "友")}</div><div><div class="cell-title">${esc((p.names || []).join(" / ") || p.qq)}</div><div class="cell-sub mono">${esc(p.qq)}</div></div></div></td><td>${p.is_owner ? `<span class="badge purple">店主/群主</span>` : p.site_role ? `<span class="badge">${esc(p.site_role)}</span>` : `<span class="badge">群友</span>`}</td><td><div class="pill-list">${(p.tags || []).slice(0, 3).map((t) => `<span class="badge">${esc(t)}</span>`).join("") || "—"}</div></td><td><div class="cell-sub">${esc((p.profile || "暂无档案").slice(0, 90))}</div></td><td><button class="btn btn-sm" data-player="${esc(p.qq)}">${icon("edit")} 编辑</button></td></tr>`).join("") : `<tr><td colspan="5"><div class="empty-state"><p>没有匹配的玩家</p></div></td></tr>`;
    $$("[data-player]").forEach((btn) => btn.onclick = () => playerModal(players.find((p) => p.qq === btn.dataset.player)));
  };
  renderRows();
  $("#playerSearch").oninput = (e) => renderRows(e.target.value);
}

function playerModal(player) {
  if (!player) return;
  openModal({
    title: "编辑玩家档案", desc: `QQ ${player.qq}`, wide: true,
    body: `<form id="playerForm" class="form-grid">
      <label class="field full"><span>群名片（多个用逗号分隔）</span><input class="input" name="names" value="${esc((player.names || []).join(", "))}"></label>
      <label class="field full"><span>档案</span><textarea class="textarea" name="profile">${esc(player.profile || "")}</textarea></label>
      <label class="field"><span>标签（逗号分隔）</span><input class="input" name="tags" value="${esc((player.tags || []).join(", "))}"></label>
      <label class="field"><span>身份</span><input class="input" name="site_role" value="${esc(player.site_role || "")}" placeholder="STAFF / ADMIN / 群友"></label>
      <label class="field full"><span>备注（每行一条）</span><textarea class="textarea" name="notes" style="min-height:90px">${esc((player.notes || []).join("\n"))}</textarea></label>
      <div class="form-row full"><div class="form-row-copy"><strong>店主/群主</strong><span>标记后会在对话中优先识别</span></div><label class="switch"><input type="checkbox" name="is_owner" ${player.is_owner ? "checked" : ""}><span></span></label></div>
    </form>`,
    primary: "保存档案",
    onPrimary: async (close) => {
      const f = $("#playerForm");
      const data = {
        names: f.names.value.split(",").map((s) => s.trim()).filter(Boolean),
        profile: f.profile.value.trim(),
        tags: f.tags.value.split(",").map((s) => s.trim()).filter(Boolean),
        site_role: f.site_role.value.trim(),
        notes: f.notes.value.split("\n").map((s) => s.trim()).filter(Boolean),
        is_owner: f.is_owner.checked
      };
      await api(`/api/players/${encodeURIComponent(player.qq)}`, { method: "PUT", body: JSON.stringify(data) });
      close(); toast("档案已保存", "info"); route();
    }
  });
}

/* ---------------- tools ---------------- */
async function renderTools() {
  const data = await api("/api/tools");
  const settings = data.settings || {};
  const audit = data.audit || [];
  const tools = data.tools || [];
  $("#view").innerHTML = `
    <div class="page-head"><div><h2>工具与权限</h2><p>工具开关、授权范围与执行审计。</p></div><div class="page-actions"><button class="btn btn-primary" id="saveTools">${icon("check")} 保存权限</button></div></div>
    <div class="tool-grid">${tools.map((t) => `<div class="tool-card"><div class="tool-head"><div class="tool-icon">${icon(t.name === "get_time" ? "clock" : t.name === "pc_shell" ? "shield" : t.name === "opencode_task" ? "cpu" : "brain")}</div><div><div class="tool-name">${esc(t.name)}</div><div class="badge ${t.name === "pc_shell" || t.name === "opencode_task" ? "yellow" : "green"}" style="margin-top:5px"><span class="dot"></span>${t.name === "pc_shell" || t.name === "opencode_task" ? "受控工具" : "默认可用"}</div></div></div><p class="tool-desc">${esc(t.description)}</p></div>`).join("")}</div>
    <div class="grid-2">
      <div class="card">
        <div class="card-head"><div><h3>电脑控制</h3><p>本机 shell / OpenCode 权限</p></div></div>
        <div class="form-row"><div class="form-row-copy"><strong>启用电脑控制</strong><span>关闭时不会向模型暴露本机工具</span></div><label class="switch"><input type="checkbox" id="pcEnabled" ${settings.pc_enabled ? "checked" : ""}><span></span></label></div>
        <label class="field mt-1"><span>授权操作员 QQ（私聊可用）</span><input class="input" id="pcAdmin" value="${esc(settings.pc_admin_qq || "")}" placeholder="100000002"></label>
        <label class="field"><span>全员可用群（每行一个）</span><textarea class="textarea" id="pcGroupsAll" style="min-height:76px">${esc((settings.pc_groups_all || []).join("\n"))}</textarea></label>
        <label class="field"><span>仅操作员可用群（每行一个）</span><textarea class="textarea" id="pcGroupsAdmin" style="min-height:76px">${esc((settings.pc_groups_admin || []).join("\n"))}</textarea></label>
        <div class="form-row"><div class="form-row-copy"><strong>OpenCode 桥接</strong><span>允许调用本机 OpenCode agent</span></div><label class="switch"><input type="checkbox" id="opencodeEnabled" ${settings.opencode_enabled ? "checked" : ""}><span></span></label></div>
        <label class="field mt-1"><span>OpenCode 可执行文件</span><input class="input" id="opencodeExe" value="${esc(settings.opencode_exe || "")}" placeholder="...\\opencode.exe"></label>
      </div>
      <div class="card">
        <div class="card-head"><div><h3>执行审计</h3><p>最近 100 条工具调用</p></div></div>
        ${audit.length ? `<div>${audit.map((a) => `<div class="audit-row"><span>${fmtTime(a.ts)}</span><b>${esc(a.tool)}</b><span class="mono">${esc(a.sender)}</span><span class="mono">${esc((a.args || "").slice(0, 60))}</span></div>`).join("")}</div>` : `<div class="empty-state"><div class="empty-icon">${icon("shield")}</div><h4>还没有工具调用</h4><p>启用电脑控制或让模型调用工具后，审计会出现在这里。</p></div>`}
      </div>
    </div>`;
  $("#saveTools").onclick = async () => {
    const payload = {
      pc_enabled: $("#pcEnabled").checked,
      pc_admin_qq: $("#pcAdmin").value.trim(),
      pc_groups_all: $("#pcGroupsAll").value.split("\n").map((s) => s.trim()).filter(Boolean),
      pc_groups_admin: $("#pcGroupsAdmin").value.split("\n").map((s) => s.trim()).filter(Boolean),
      opencode_enabled: $("#opencodeEnabled").checked,
      opencode_exe: $("#opencodeExe").value.trim()
    };
    await api("/api/tools", { method: "PUT", body: JSON.stringify(payload) });
    toast("权限设置已保存", "info");
  };
}

/* ---------------- logs ---------------- */
async function renderLogs() {
  $("#view").innerHTML = `
    <div class="page-head"><div><h2>运行日志</h2><p>最近的进程日志与工具调用记录。</p></div><div class="page-actions"><button class="btn" id="refreshLogs">${icon("refresh")} 刷新</button><label class="row" style="font-size:11.5px;color:var(--muted)"><input type="checkbox" id="autoLogs"> 自动刷新</label></div></div>
    <div class="card"><pre class="log-view" id="logView">正在读取…</pre></div>`;
  const load = async () => {
    try {
      const data = await api("/api/logs?tail=300");
      $("#logView").textContent = (data.lines || []).join("\n") || "（暂无日志）";
      $("#logView").scrollTop = $("#logView").scrollHeight;
    } catch (e) { $("#logView").textContent = e.message; }
  };
  $("#refreshLogs").onclick = load;
  $("#autoLogs").onchange = (e) => {
    if (state.logTimer) { clearInterval(state.logTimer); state.logTimer = null; }
    if (e.target.checked) state.logTimer = setInterval(load, 4000);
  };
  await load();
}

/* ---------------- tasks ---------------- */
function taskTargetHint(target) {
  return `<span class="mono">${esc(target)}</span>`;
}

async function renderTasks() {
  const data = await api("/api/tasks");
  const tasks = data.tasks || [];
  const rows = tasks.length ? tasks.map((t) => {
    const when = t.kind === "once"
      ? `一次性 · ${esc(t.run_at || "—")}`
      : `定时 · <span class="mono">${esc(t.cron || "—")}</span>`;
    const nextRun = t.enabled ? esc(t.next_run || "—") : "已暂停";
    const lastRun = t.last_run ? `${esc(t.last_run_text || fmtTime(t.last_run))}` : "还没跑过";
    return `<div class="list-item">
      <div class="list-marker">${t.enabled ? "定" : "停"}</div>
      <div class="list-content">
        <p>${esc(t.name || t.note || "（未命名任务）")}</p>
        <div class="list-meta"><span>${when}</span><span>下次 ${nextRun}</span><span>上次 ${lastRun}</span></div>
        <div class="list-meta"><span>目标 ${taskTargetHint(t.target)}</span>${t.last_result ? `<span>结果 ${esc(t.last_result)}</span>` : ""}</div>
      </div>
      <div class="list-actions">
        <button class="icon-btn" data-task-run="${t.id}" title="现在跑一次">${icon("play")}</button>
        <button class="icon-btn" data-task-toggle="${t.id}" title="${t.enabled ? "暂停" : "启用"}">${icon(t.enabled ? "check" : "clock")}</button>
        <button class="icon-btn" data-task-delete="${t.id}" title="删除">${icon("trash")}</button>
      </div>
    </div>`;
  }).join("") : `<div class="empty-state"><div class="empty-icon">${icon("clock")}</div><h4>还没有定时任务</h4><p>加一个每日问候，让 K 自己找群里说话。</p></div>`;

  $("#view").innerHTML = `
    <div class="page-head"><div><h2>定时任务</h2><p>到点后由 Bot 主动发一条消息，内容按任务说明现场生成。</p></div><div class="page-actions"><button class="btn btn-primary" id="addTask">${icon("plus")} 新建任务</button></div></div>
    <div class="card">
      <div class="filter-bar"><span class="badge purple">${tasks.length} 个任务</span><span class="badge">服务重启后从当前时间重新排期，不会补发漏掉的任务</span></div>
      <div class="list">${rows}</div>
    </div>
    <div class="card mt-2">
      <div class="card-head"><div><h3>写法说明</h3><p>目标格式与 cron 例子</p></div></div>
      <div class="stack muted" style="font-size:12px;line-height:1.8">
        <div>· 目标：<span class="mono">napcat:GroupMessage:群号</span> 或 <span class="mono">napcat:FriendMessage:QQ</span>。</div>
        <div>· cron：<span class="mono">0 8 * * *</span> 每天早上 8:00，<span class="mono">30 23 * * mon-fri</span> 工作日 23:30。</div>
        <div>· 任务说明是给 K 的提示，比如「和群里道早安，顺口问一句谁在通宵」。</div>
      </div>
    </div>`;

  $("#addTask").onclick = () => openModal({
    title: "新建定时任务", desc: "到点让 K 主动发一条消息",
    body: `
      <label class="field"><span>类型</span><select class="input" id="taskKind"><option value="cron">定时（cron）</option><option value="once">一次性</option></select></label>
      <label class="field" id="taskCronField"><span>cron 表达式</span><input class="input mono" id="taskCron" placeholder="0 8 * * *"></label>
      <label class="field" id="taskRunAtField" hidden><span>执行时间</span><input class="input" id="taskRunAt" type="datetime-local"></label>
      <label class="field"><span>任务标题（可选）</span><input class="input" id="taskName" placeholder="早安"></label>
      <label class="field"><span>任务说明</span><textarea class="textarea" id="taskNote" placeholder="和群里道早安，顺口问一句谁又在通宵。"></textarea></label>
      <label class="field"><span>发送目标</span><input class="input mono" id="taskTarget" placeholder="napcat:GroupMessage:200000001"></label>`,
    primary: "创建任务",
    onPrimary: async (close) => {
      const kind = $("#taskKind").value;
      const payload = {
        kind,
        name: $("#taskName").value.trim(),
        note: $("#taskNote").value.trim(),
        target: $("#taskTarget").value.trim()
      };
      if (kind === "cron") payload.cron = $("#taskCron").value.trim();
      else payload.run_at = $("#taskRunAt").value;
      await api("/api/tasks", { method: "POST", body: JSON.stringify(payload) });
      close(); toast("任务已创建", "info"); route();
    }
  });

  const kindSel = $("#taskKind");
  if (kindSel) kindSel.onchange = () => {
    const once = kindSel.value === "once";
    $("#taskCronField").hidden = once;
    $("#taskRunAtField").hidden = !once;
  };

  $$("[data-task-toggle]").forEach((btn) => btn.onclick = async () => {
    const task = tasks.find((t) => String(t.id) === btn.dataset.taskToggle);
    await api(`/api/tasks/${task.id}`, { method: "PATCH", body: JSON.stringify({ enabled: !task.enabled }) });
    toast(task.enabled ? "已暂停" : "已启用", "info"); route();
  });
  $$("[data-task-run]").forEach((btn) => btn.onclick = async () => {
    btn.disabled = true;
    try {
      const r = await api(`/api/tasks/${btn.dataset.taskRun}/run`, { method: "POST", body: "{}" });
      toast(r.result || "已触发", "info"); route();
    } catch (e) { toast(e.message, "error"); btn.disabled = false; }
  });
  $$("[data-task-delete]").forEach((btn) => btn.onclick = () => confirmModal("删除任务", "删除后不会再主动发消息。", async () => {
    await api(`/api/tasks/${btn.dataset.taskDelete}`, { method: "DELETE" });
    toast("已删除", "info"); route();
  }, "删除"));
}

/* ---------------- settings ---------------- */
async function renderSettings() {
  const settings = await api("/api/settings");
  const bot = settings.bot || {};
  const persona = settings.persona || {};
  const tools = settings.tools || {};
  const tts = settings.tts || {};
  $("#view").innerHTML = `
    <div class="page-head"><div><h2>设置</h2><p>Bot 身份、唤醒、人格、权限与控制台安全。</p></div><div class="page-actions"><button class="btn btn-primary" id="saveSettings">${icon("check")} 保存设置</button></div></div>
    <div class="grid-2">
      <div class="card">
        <div class="card-head"><div><h3>Bot 身份</h3><p>名称、唤醒与白名单</p></div></div>
        <div class="form-grid">
          <label class="field"><span>Bot 名称</span><input class="input" id="botName" value="${esc(bot.name || "小奏")}"></label>
          <label class="field"><span>店主/操作员 QQ</span><input class="input" id="ownerQq" value="${esc(bot.owner_qq || "")}"></label>
          <label class="field full"><span>唤醒前缀（逗号分隔）</span><input class="input" id="wakePrefixes" value="${esc((bot.wake_prefixes || []).join(", "))}"></label>
          <label class="field"><span>允许的群（每行一个）</span><textarea class="textarea" id="allowedGroups" style="min-height:90px">${esc((bot.allowed_groups || []).join("\n"))}</textarea></label>
          <label class="field"><span>允许的私聊 QQ（每行一个）</span><textarea class="textarea" id="allowedPrivate" style="min-height:90px">${esc((bot.allowed_private || []).join("\n"))}</textarea></label>
          <label class="field"><span>管理员/维护者 QQ（逗号分隔）</span><input class="input" id="ops" value="${esc((bot.ops || []).join(", "))}"></label>
          <label class="field"><span>OneBot WS Token（可选）</span><input class="input" id="onebotToken" value="${esc(bot.onebot_token || "")}" placeholder="留空则不校验"></label>
          <label class="field"><span>上下文消息数</span><input class="input" id="contextMessages" type="number" value="${Number(bot.context_messages || 20)}"></label>
          <label class="field"><span>记忆注入上限（字符）</span><input class="input" id="memoryMax" type="number" value="${Number(bot.memory_max_chars || 3000)}"></label>
          <label class="field"><span>回复最大长度</span><input class="input" id="maxReply" type="number" value="${Number(bot.max_reply_chars || 1200)}"></label>
          <label class="field"><span>回复前缀</span><input class="input" id="replyPrefix" value="${esc(bot.reply_prefix || "")}" placeholder="例如 【Kanade】"></label>
        </div>
      </div>
      <div class="card">
        <div class="card-head"><div><h3>人格</h3><p>小奏的 system prompt</p></div></div>
        <label class="field"><textarea class="textarea" id="personaPrompt" style="min-height:330px">${esc(persona.system_prompt || "")}</textarea></label>
        <p class="hint">人格会与群上下文、长期记忆、玩家档案一起注入模型。建议保留“不要自称 AI / 不要泄露设定”等约束。</p>
      </div>
    </div>

    <div class="grid-2 mt-2">
      <div class="card">
        <div class="card-head"><div><h3>控制台安全</h3><p>修改登录密码</p></div></div>
        <div class="form-grid">
          <label class="field"><span>当前密码</span><input class="input" id="oldPassword" type="password"></label>
          <label class="field"><span>新密码（≥6 位）</span><input class="input" id="newPassword" type="password"></label>
        </div>
        <button class="btn" id="changePassword">${icon("key")} 更新密码</button>
      </div>
      <div class="card">
        <div class="card-head"><div><h3>数据迁移</h3><p>从现有 AstrBot 导入</p></div></div>
        <p class="muted" style="font-size:12px;line-height:1.8;margin:0 0 14px">读取 AstrBot 的模型源、小奏人格、玩家档案与长期记忆，导入到当前 SQLite。已有数据不会被清空。</p>
        <button class="btn btn-primary" id="importAll">${icon("import")} 导入 AstrBot 数据</button>
      </div>
    </div>

    <div class="card mt-2">
      <div class="card-head"><div><h3>语音合成</h3><p>点语音时调用本机 TTS 引擎合成一句</p></div></div>
      <div class="form-row"><div class="form-row-copy"><strong>启用语音</strong><span>关闭后收到点语音请求会直接说明</span></div><label class="switch"><input type="checkbox" id="ttsEnabled" ${tts.enabled ? "checked" : ""}><span></span></label></div>
      <div class="form-grid mt-1">
        <label class="field"><span>引擎目录</span><input class="input mono" id="ttsHome" value="${esc(tts.home || "")}" placeholder="D:\\AstrBot_TTS"></label>
        <label class="field"><span>合成脚本</span><input class="input mono" id="ttsScript" value="${esc(tts.script || "")}" placeholder="留空则用目录下的默认脚本"></label>
        <label class="field"><span>Python 解释器</span><input class="input mono" id="ttsPython" value="${esc(tts.python || "")}" placeholder="留空则用系统 python"></label>
        <label class="field"><span>输出目录</span><input class="input mono" id="ttsOutDir" value="${esc(tts.out_dir || "")}" placeholder="留空则用临时目录"></label>
        <label class="field"><span>合成语言</span><input class="input" id="ttsLang" value="${esc(tts.text_lang || "ja")}" placeholder="ja"></label>
        <label class="field"><span>单句字数上限</span><input class="input" id="ttsMaxChars" type="number" value="${Number(tts.max_chars || 20)}"></label>
        <label class="field"><span>超时（秒）</span><input class="input" id="ttsTimeout" type="number" value="${Number(tts.timeout_seconds || 180)}"></label>
        <label class="field"><span>可用群（每行一个）</span><textarea class="textarea" id="ttsGroups" style="min-height:76px">${esc((tts.groups || []).join("\n"))}</textarea></label>
      </div>
      <p class="hint">合成的提示词与音色参数在引擎脚本里维护，控制台只负责开关和调用。</p>
    </div>

    <div class="card mt-2">
      <div class="card-head"><div><h3>接入说明</h3><p>把 NapCat 的 OneBot 反向 WS 指向新核心</p></div></div>
      <div class="stack muted" style="font-size:12px;line-height:1.9">
        <div>· 反向 WS：<span class="mono">ws://127.0.0.1:6201/onebot/ws</span>（如设置 Token，在 NapCat 里填同一个 Token）</div>
        <div>· 控制台：<span class="mono">http://127.0.0.1:6201</span></div>
        <div>· AstrBot 仍可继续运行在 6185/6199；两套核心互不冲突，切换时只改 NapCat 的 WS 地址。</div>
      </div>
    </div>`;

  $("#saveSettings").onclick = async () => {
    const botPatch = {
      name: $("#botName").value.trim() || "小奏",
      owner_qq: $("#ownerQq").value.trim(),
      ops: $("#ops").value.split(",").map((s) => s.trim()).filter(Boolean),
      wake_prefixes: $("#wakePrefixes").value.split(",").map((s) => s.trim()).filter(Boolean),
      allowed_groups: $("#allowedGroups").value.split("\n").map((s) => s.trim()).filter(Boolean),
      allowed_private: $("#allowedPrivate").value.split("\n").map((s) => s.trim()).filter(Boolean),
      onebot_token: $("#onebotToken").value.trim(),
      context_messages: Number($("#contextMessages").value) || 20,
      memory_max_chars: Number($("#memoryMax").value) || 3000,
      max_reply_chars: Number($("#maxReply").value) || 1200,
      reply_prefix: $("#replyPrefix").value
    };
    const ttsPatch = {
      enabled: $("#ttsEnabled").checked,
      home: $("#ttsHome").value.trim(),
      script: $("#ttsScript").value.trim(),
      python: $("#ttsPython").value.trim(),
      out_dir: $("#ttsOutDir").value.trim(),
      text_lang: $("#ttsLang").value.trim() || "ja",
      max_chars: Number($("#ttsMaxChars").value) || 20,
      timeout_seconds: Number($("#ttsTimeout").value) || 180,
      groups: $("#ttsGroups").value.split("\n").map((s) => s.trim()).filter(Boolean)
    };
    await api("/api/settings", { method: "PUT", body: JSON.stringify({ bot: botPatch, persona: { system_prompt: $("#personaPrompt").value }, tts: ttsPatch }) });
    toast("设置已保存", "info");
    refreshStatus();
  };
  $("#changePassword").onclick = async () => {
    try {
      await api("/api/settings/password", { method: "POST", body: JSON.stringify({ old: $("#oldPassword").value, new: $("#newPassword").value }) });
      $("#oldPassword").value = ""; $("#newPassword").value = "";
      toast("密码已更新", "info");
    } catch (e) { toast(e.message, "error"); }
  };
  $("#importAll").onclick = async () => {
    try {
      const r = await api("/api/import/astrbot", { method: "POST", body: JSON.stringify({ force: false }) });
      toast(`导入完成：${r.summary.providers || 0} 模型源 / ${r.summary.players || 0} 玩家 / ${r.summary.memories || 0} 记忆`, "info");
      route();
    } catch (e) { toast(e.message, "error"); }
  };
}

/* ---------------- test chat ---------------- */
function testChatModal() {
  openModal({
    title: "测试模型",
    desc: "直接用当前人格发一句话，不经过群聊管线",
    body: `<label class="field"><span>消息</span><textarea class="textarea" id="testMessage" style="min-height:90px">你好，用一句话自我介绍</textarea></label><div class="hint" id="testResult"></div>`,
    primary: "发送测试",
    onPrimary: async (close) => {
      const box = $("#testResult");
      box.textContent = "正在请求模型…";
      try {
        const r = await api("/api/test-chat", { method: "POST", body: JSON.stringify({ message: $("#testMessage").value }) });
        box.innerHTML = `<div class="chat-bubble" style="max-width:100%">${esc(r.reply)}</div><div class="chat-meta">${r.latency_ms} ms</div>`;
      } catch (e) { box.textContent = e.message; }
    }
  });
}

/* ---------------- boot ---------------- */
async function boot() {
  initNav();
  setTheme(localStorage.getItem("kanade_theme") || "light");
  try {
    state.me = await api("/api/me");
    $("#sideUser").textContent = state.me.username || "admin";
  } catch (_) { return; }
  $("#appShell").hidden = false;
  $("#boot").classList.add("hide");
  setTimeout(() => $("#boot").remove(), 400);
  try { await refreshStatus(); } catch (_) {}
  window.addEventListener("hashchange", route);
  $("#themeBtn").onclick = toggleTheme;
  $("#refreshBtn").onclick = () => route();
  $("#menuBtn").onclick = () => $("#sidebar").classList.toggle("open");
  $("#logoutBtn").onclick = async () => {
    try { await api("/api/logout", { method: "POST" }); } catch (_) {}
    location.href = "/login.html";
  };
  state.statusTimer = setInterval(refreshStatus, 15000);
  route();
}

document.addEventListener("DOMContentLoaded", boot);

$("#reloadOnebot")?.addEventListener("click", async () => {
  try {
    const result = await api("/api/onebot/reload", { method: "POST" });
    const message = result.action === "closed"
      ? "OneBot 已断开，等待重连…"
      : result.action === "start_napcat"
        ? "NapCat 未运行，已尝试拉起…"
        : "NapCat 正在运行，等待 OneBot 连接…";
    toast(message, "info");
    setTimeout(route, 4000);
  } catch (err) {
    toast(err.message || "重载失败", "error");
  }
});
