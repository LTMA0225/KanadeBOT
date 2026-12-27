import {
  App,
  applyDocumentTheme,
  applyHostStyleVariables,
} from "@modelcontextprotocol/ext-apps";

const TABS = [
  { id: "overview", idx: "01", label: "运行总览" },
  { id: "whosin", idx: "02", label: "店务包场" },
  { id: "players", idx: "03", label: "玩家档案" },
  { id: "memories", idx: "04", label: "长期记忆" },
  { id: "providers", idx: "05", label: "模型源" },
  { id: "voice_live2d", idx: "06", label: "语音 & Live2D" },
  { id: "sessions", idx: "07", label: "会话 & 审计" },
  { id: "logs", idx: "08", label: "运行日志" },
  { id: "settings", idx: "09", label: "人格与设置" },
];

const SEARCH_ICO = `<svg class="ico" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><circle cx="11" cy="11" r="7"/><path d="m20 20-3.5-3.5"/></svg>`;

const state = {
  tab: "overview",
  theme: "light",
  userPinnedTheme: true,
  connected: false,
  cache: {},
  selectedPlayer: null,
  selectedMotionId: "shy",
  motionMedia: {},
  selectedSessionUmo: "",
  sessionMsgs: [],
  logSource: "kanade",
  playerQuery: "",
  memoryQuery: "",
  ttsResult: null,
  providerTest: {},
};

const app = new App({ name: "Kanade Core", version: "2.0.0" }, {});

function esc(v) {
  return String(v ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

let toastTimer = null;
function toast(msg, isErr = false) {
  const el = document.getElementById("toast");
  if (!el) return;
  el.textContent = msg;
  el.className = "toast" + (isErr ? " err" : "");
  el.hidden = false;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => { el.hidden = true; }, 2800);
}

function setTheme(mode, pinned = false) {
  state.theme = mode === "dark" ? "dark" : "light";
  if (pinned) state.userPinnedTheme = true;
  document.documentElement.setAttribute("data-theme", state.theme);
  const btn = document.getElementById("btnTheme");
  if (btn) btn.textContent = state.theme === "dark" ? "晨光浅" : "25时暗";
}

async function callTool(name, args = {}) {
  if (!state.connected) {
    if (window.__MOCK_TOOL__) return await window.__MOCK_TOOL__(name, args);
    throw new Error("MCP host not connected");
  }
  const res = await app.callServerTool({ name, arguments: args });
  return res?.structuredContent || {};
}

async function loadTab(tabId, query = "") {
  state.tab = tabId;
  renderTabs();
  const stage = document.getElementById("stage");
  const foot = document.getElementById("footPath");
  const meta = TABS.find(t => t.id === tabId) || TABS[0];
  if (foot) foot.textContent = `${meta.idx}_${tabId.toUpperCase()}`;

  if (!state.cache[tabId] || query !== "") {
    stage.innerHTML = `<div class="empty">正在读取模块 [${meta.idx} // ${esc(meta.label)}]…</div>`;
  }
  try {
    const res = await callTool("app_load_tab", { tab: tabId, query });
    state.cache[tabId] = res.data || {};
    renderStage();
    if (tabId === "voice_live2d" && !state.motionMedia[state.selectedMotionId]) {
      loadMotionPreview(state.selectedMotionId);
    }
  } catch (err) {
    stage.innerHTML = `<div class="empty">加载失败：${esc(err.message || err)}</div>`;
  }
}

async function runAction(action, payload = {}, refreshTab = null) {
  try {
    const res = await callTool("app_run_action", { action, payload_json: JSON.stringify(payload) });
    if (res && res.ok === false) {
      toast(res.error || "操作失败", true);
      return res;
    }
    if (refreshTab) {
      await loadTab(refreshTab, refreshTab === "logs" ? state.logSource : "");
    }
    return res;
  } catch (err) {
    toast(String(err.message || err), true);
    return { ok: false, error: String(err) };
  }
}

async function loadMotionPreview(motionId) {
  state.selectedMotionId = motionId;
  renderStage();
  if (state.motionMedia[motionId]) return;
  try {
    const res = await callTool("app_get_motion_media", { motion_id: motionId, kind: "gif" });
    if (res?.ok && res.data_url) {
      state.motionMedia[motionId] = res;
      if (state.tab === "voice_live2d") renderStage();
    }
  } catch (e) {
    toast("加载动图失败: " + e.message, true);
  }
}

function renderTabs() {
  const bar = document.getElementById("tabBar");
  if (!bar) return;
  bar.innerHTML = TABS.map(t => `
    <button class="tab ${state.tab === t.id ? "active" : ""}" data-tab="${t.id}">
      <span class="idx">${t.idx}</span><span>${esc(t.label)}</span>
    </button>
  `).join("");
  bar.querySelectorAll(".tab").forEach(btn => {
    btn.onclick = () => {
      const id = btn.dataset.tab;
      const q = id === "logs" ? state.logSource : (id === "players" ? state.playerQuery : (id === "memories" ? state.memoryQuery : ""));
      loadTab(id, q);
    };
  });
}

function updateHeaderPill(ov) {
  if (!ov) return;
  const tag = document.getElementById("botTag");
  if (tag && ov.bot_name) tag.textContent = `${ov.bot_name} · 音游窝`;
  const svcs = ov.services || {};
  const anyOn = svcs.astrbot?.online || svcs.kanade_core?.online || svcs.kanade_tts?.online;
  const dot = document.getElementById("syncDot");
  const txt = document.getElementById("syncText");
  if (dot) dot.className = "sync-dot" + (anyOn ? "" : " off");
  if (txt) txt.textContent = anyOn ? "SYNC_LOCK=1.00" : "OFFLINE";
}

function renderOverview(d) {
  updateHeaderPill(d);
  const stats = d.stats || {};
  const svcs = d.services || {};
  const daily = stats.daily || [];
  const maxD = Math.max(1, ...daily.map(x => x.count || 0));
  const vram = svcs.kanade_tts?.vram?.alloc_mb != null ? `${svcs.kanade_tts.vram.alloc_mb} MB` : "—";

  return `
    <div class="plate-head">
      <div>
        <div class="plate-eyebrow">MODULE 01 // RUNTIME TELEMETRY</div>
        <h2 class="plate-title">Kanade Core 全局运行态与服务矩阵</h2>
      </div>
      <div class="plate-actions">
        <button class="btn btn-primary" data-act="start_kc">启动 KanadeCore(6201)</button>
        <button class="btn" data-act="stop_kc">停止 6201</button>
        <button class="btn btn-cyan" data-act="start_tts">唤醒语音(9880)</button>
      </div>
    </div>

    <div class="kpi-grid">
      <div class="kpi"><div class="kpi-lbl">PLAYERS // 档案</div><div class="kpi-val">${esc(stats.players ?? 0)}</div><div class="kpi-sub">已同步音游窝群友</div></div>
      <div class="kpi cyan"><div class="kpi-lbl">MEMORIES // 记忆</div><div class="kpi-val">${esc(stats.memories ?? 0)}</div><div class="kpi-sub">群通用长期知识</div></div>
      <div class="kpi yellow"><div class="kpi-lbl">MESSAGES // 消息</div><div class="kpi-val">${esc(stats.messages ?? 0)}</div><div class="kpi-sub">${esc(stats.sessions ?? 0)} 个活跃会话</div></div>
      <div class="kpi ink"><div class="kpi-lbl">LIVE2D // 动作库</div><div class="kpi-val">${esc(svcs.live2d?.ready_count ?? 0)}/${esc(svcs.live2d?.total_count ?? 18)}</div><div class="kpi-sub">官方宵崎奏预渲染 GIF</div></div>
    </div>

    <div class="svc-grid">
      <div class="svc-card ${svcs.kanade_core?.online ? "on" : "off"}">
        <div class="svc-top"><span class="svc-name">KanadeCore 后端</span><span class="badge ${svcs.kanade_core?.online ? "on" : "off"}">${svcs.kanade_core?.online ? "ONLINE" : "STOPPED"}</span></div>
        <div class="svc-meta">127.0.0.1:6201 · ${svcs.kanade_core?.latency_ms != null ? svcs.kanade_core.latency_ms + "ms" : "按需启停"}</div>
      </div>
      <div class="svc-card ${svcs.astrbot?.online ? "on" : "off"}">
        <div class="svc-top"><span class="svc-name">AstrBot 主程序</span><span class="badge ${svcs.astrbot?.online ? "on" : "off"}">${svcs.astrbot?.online ? "ONLINE" : "OFFLINE"}</span></div>
        <div class="svc-meta">127.0.0.1:6185 · ${svcs.astrbot?.latency_ms != null ? svcs.astrbot.latency_ms + "ms" : "—"}</div>
      </div>
      <div class="svc-card ${svcs.napcat?.online ? "on" : "off"}">
        <div class="svc-top"><span class="svc-name">NapCat QQ 协议端</span><span class="badge ${svcs.napcat?.online ? "on" : "off"}">${svcs.napcat?.online ? "ONLINE" : "OFFLINE"}</span></div>
        <div class="svc-meta">127.0.0.1:6099 · OneBot v11</div>
      </div>
      <div class="svc-card ${svcs.kanade_tts?.online ? "on" : "off"}">
        <div class="svc-top"><span class="svc-name">小奏低显存语音</span><span class="badge ${svcs.kanade_tts?.online ? "on" : "off"}">${svcs.kanade_tts?.online ? "READY" : "OFFLINE"}</span></div>
        <div class="svc-meta">127.0.0.1:9880 · ${esc(svcs.kanade_tts?.voice || "kzj-v2Pro")} · 显存 ${esc(vram)}</div>
      </div>
    </div>

    <div class="grid-2">
      <div class="card featured">
        <div class="card-h"><h3>近 7 日消息频谱</h3><span class="badge accent">DEFAULT: ${esc(d.default_provider?.id || "未设置")}</span></div>
        <div class="chart">
          ${daily.length ? daily.map(x => `
            <div class="chart-col">
              <span class="chart-val">${x.count || 0}</span>
              <div class="chart-bar" style="height:${Math.max(4, Math.round(((x.count || 0) / maxD) * 68))}px"></div>
              <span class="chart-lbl">${esc((x.date || x.day || "").slice(5))}</span>
            </div>
          `).join("") : `<div class="empty" style="width:100%">暂无 7 日统计</div>`}
        </div>
      </div>

      <div class="card">
        <div class="card-h"><h3>最新入库对话</h3><span class="badge">${(d.recent || []).length} 条</span></div>
        <div class="list">
          ${(d.recent || []).slice(0, 6).map(m => `
            <div class="list-row">
              <div class="list-main">
                <div class="list-title">${esc(m.sender_name || m.role || "msg")} <span class="muted">(${esc(m.role)})</span></div>
                <div class="list-meta">${esc(String(m.content || "").slice(0, 96))}</div>
              </div>
            </div>
          `).join("") || `<div class="empty">暂无消息记录</div>`}
        </div>
      </div>
    </div>
  `;
}

function renderWhosin(d) {
  const bookings = d.bookings || [];
  const points = d.points || [];
  const pres = d.presence;
  return `
    <div class="plate-head">
      <div>
        <div class="plate-eyebrow">MODULE 02 // WHOSIN VENUE OPS</div>
        <h2 class="plate-title">音游窝店务 · 包场、点数与在店快照</h2>
      </div>
      <span class="badge ${d.config?.bot_api_key_set ? "on" : "off"}">BOT API: ${d.config?.bot_api_key_set ? "已配置" : "未配置"}</span>
    </div>

    <div class="grid-2">
      <div class="card featured">
        <div class="card-h"><h3>包场 / 包机登记</h3><span class="badge accent">${bookings.length} 条</span></div>
        <div class="bar">
          <input class="input" id="bookingInput" placeholder="示例：包场 舞萌 10日14时~16时" />
          <button class="btn btn-primary" id="btnAddBooking">登记</button>
        </div>
        <div class="list">
          ${bookings.length ? bookings.map(b => `
            <div class="list-row">
              <div class="list-main">
                <div class="list-title">${esc(b.machine || b.kind)} <span class="badge">${esc(b.kind)}</span></div>
                <div class="list-meta">${esc(b.raw_text || "")}</div>
              </div>
              <button class="btn btn-danger btn-sm" data-del-booking="${b.id}">删除</button>
            </div>
          `).join("") : `<div class="empty">当前没有包场记录</div>`}
        </div>
      </div>

      <div class="card">
        <div class="card-h"><h3>本地点数账户</h3><span class="badge">${points.length} 户</span></div>
        <div class="bar">
          <input class="input" id="ptQq" style="max-width:150px" placeholder="QQ 号" />
          <input class="input" id="ptDelta" style="max-width:100px" type="number" placeholder="+10 / -5" />
          <button class="btn btn-cyan" id="btnAddPoints">变更点数</button>
        </div>
        <div class="list">
          ${points.length ? points.map(p => `
            <div class="list-row">
              <div class="list-main"><div class="list-title">QQ ${esc(p.qq)}</div></div>
              <span class="badge on">${esc(p.balance)} 点</span>
            </div>
          `).join("") : `<div class="empty">暂无点数记录</div>`}
        </div>
      </div>
    </div>

    <div class="card">
      <div class="card-h"><h3>最近在店快照</h3><span class="badge">${pres ? "已缓存" : "无快照"}</span></div>
      <div class="muted">${pres ? esc(JSON.stringify(pres).slice(0, 600)) : "尚未同步在店人员快照（当前会馆站点恢复连接后自动更新）。"}</div>
    </div>
  `;
}

function renderPlayers(d) {
  const players = d.players || [];
  const sel = state.selectedPlayer;
  return `
    <div class="plate-head">
      <div>
        <div class="plate-eyebrow">MODULE 03 // PLAYER DIRECTORY</div>
        <h2 class="plate-title">玩家档案库（共 ${esc(d.total ?? players.length)} 位）</h2>
      </div>
    </div>

    <div class="bar">
      <div class="search-box">${SEARCH_ICO}<input class="input" id="playerSearch" value="${esc(state.playerQuery)}" placeholder="搜索群名片 / QQ / 标签，回车筛选…" /></div>
      <button class="btn btn-primary" id="btnPlayerSearch">搜索</button>
    </div>

    ${sel ? `
      <div class="card featured">
        <div class="card-h"><h3>编辑档案 · ${esc(sel.name)} (${esc(sel.qq)})</h3><button class="btn btn-sm" id="btnClosePlayer">关闭</button></div>
        <div class="grid-2">
          <div class="field"><label>称呼 / 群名片</label><input class="input" id="epName" value="${esc(sel.name || "")}" /></div>
          <div class="field"><label>身份（如 店主 / 管理员 / 群友）</label><input class="input" id="epRole" value="${esc(sel.role || "")}" /></div>
        </div>
        <div class="field"><label>档案摘要</label><textarea class="textarea" id="epProfile">${esc(sel.profile || "")}</textarea></div>
        <div class="field"><label>备注（每行一条）</label><textarea class="textarea" style="min-height:70px" id="epNotes">${esc((sel.notes || []).join("\n"))}</textarea></div>
        <button class="btn btn-primary" id="btnSavePlayer">保存到数据库</button>
      </div>
    ` : ""}

    <div class="list">
      ${players.length ? players.map(p => `
        <div class="list-row">
          <div class="list-main">
            <div class="list-title">${esc(p.name || p.qq)} <span class="badge">${esc(p.role || "群友")}</span> <span class="muted">${esc(p.qq)}</span></div>
            <div class="list-meta">${esc(p.profile || "暂无档案摘要")}</div>
          </div>
          <button class="btn btn-sm" data-edit-player="${esc(p.qq)}">编辑</button>
        </div>
      `).join("") : `<div class="empty">没有匹配的玩家</div>`}
    </div>
  `;
}

function renderMemories(d) {
  const items = d.memories || [];
  return `
    <div class="plate-head">
      <div>
        <div class="plate-eyebrow">MODULE 04 // LONG-TERM MEMORY</div>
        <h2 class="plate-title">小奏长期记忆库（共 ${esc(d.total ?? items.length)} 条）</h2>
      </div>
    </div>

    <div class="card featured">
      <div class="card-h"><h3>新增群通用记忆</h3></div>
      <div class="bar" style="margin-bottom:0">
        <input class="input" id="newMemInput" placeholder="输入希望小奏长期记住的店规、机台常识或群梗…" />
        <button class="btn btn-primary" id="btnAddMem">写入记忆</button>
      </div>
    </div>

    <div class="bar">
      <div class="search-box">${SEARCH_ICO}<input class="input" id="memSearch" value="${esc(state.memoryQuery)}" placeholder="搜索记忆关键词，回车过滤…" /></div>
      <button class="btn" id="btnMemSearch">搜索</button>
    </div>

    <div class="list">
      ${items.length ? items.map(m => `
        <div class="list-row">
          <div class="list-main">
            <div class="list-title">${esc(m.content)}</div>
            <div class="list-meta">#${m.id} · scope=${esc(m.scope)} · source=${esc(m.source)}</div>
          </div>
          <button class="btn btn-danger btn-sm" data-del-mem="${m.id}">删除</button>
        </div>
      `).join("") : `<div class="empty">暂无匹配的记忆</div>`}
    </div>
  `;
}

function renderProviders(d) {
  const list = d.providers || [];
  return `
    <div class="plate-head">
      <div>
        <div class="plate-eyebrow">MODULE 05 // MODEL PROVIDERS</div>
        <h2 class="plate-title">远程 OpenAI 兼容模型源（密钥已脱敏）</h2>
      </div>
    </div>
    <div class="svc-grid">
      ${list.map(p => {
        const test = state.providerTest[p.id];
        return `
          <div class="svc-card ${p.enabled ? "on" : "off"}">
            <div class="svc-top">
              <span class="svc-name">${esc(p.id)}</span>
              <div>
                ${p.is_default ? `<span class="badge accent">DEFAULT</span>` : ""}
                <span class="badge ${p.enabled ? "on" : "off"}">${p.enabled ? "ENABLED" : "OFF"}</span>
              </div>
            </div>
            <div class="svc-meta">model: ${esc(p.model)}</div>
            <div class="svc-meta">${esc(p.base_url)} · key ${esc(p.key_hint || "—")}</div>
            ${test ? `<div class="svc-meta" style="color:${test.ok ? "var(--cyan)" : "var(--red)"}">${esc(test.msg)}</div>` : ""}
            <div class="svc-actions">
              <button class="btn btn-sm" data-prov-toggle="${esc(p.id)}" data-next="${p.enabled ? "0" : "1"}">${p.enabled ? "停用" : "启用"}</button>
              ${!p.is_default && p.enabled ? `<button class="btn btn-sm btn-primary" data-prov-def="${esc(p.id)}">设为默认</button>` : ""}
              <button class="btn btn-sm btn-cyan" data-prov-test="${esc(p.id)}">测速</button>
            </div>
          </div>
        `;
      }).join("")}
    </div>
  `;
}

function renderVoiceLive2D(d) {
  const th = d.tts_health || {};
  const motions = d.motions || [];
  const curId = state.selectedMotionId;
  const curMeta = motions.find(m => m.id === curId) || motions[0];
  const media = state.motionMedia[curId];
  const vram = th.vram?.alloc_mb != null ? `${th.vram.alloc_mb} MB (峰值 ${th.vram.peak_mb} MB)` : "—";

  return `
    <div class="plate-head">
      <div>
        <div class="plate-eyebrow">MODULE 06 // VOICE SYNTHESIS &amp; LIVE2D</div>
        <h2 class="plate-title">小奏常驻低显存语音 (:9880) &amp; 18 组官方 Live2D 动作台</h2>
      </div>
      <span class="badge ${th.online ? "on" : "off"}">TTS 9880: ${th.online ? "ONLINE · " + vram : "OFFLINE"}</span>
    </div>

    <div class="card featured">
      <div class="card-h">
        <h3>日语语音极速合成测试台</h3>
        <button class="btn btn-sm btn-cyan" data-act="start_tts">唤醒看门狗</button>
      </div>
      <div class="bar" style="margin-bottom:6px">
        <input class="input" id="ttsInput" value="おはよう…今日も無理しないでね。" placeholder="输入日语台词测试本机 9880 语音引擎…" />
        <button class="btn btn-primary" id="btnTestTts">立即合成</button>
      </div>
      ${state.ttsResult ? `<div class="muted" style="color:${state.ttsResult.ok ? "var(--cyan)" : "var(--red)"}">${esc(state.ttsResult.msg)}</div>` : `<div class="muted">走常驻 HTTP 引擎（约 2~3 秒出声，显存固定 ~530 MB）。</div>`}
    </div>

    <div class="card">
      <div class="card-h"><h3>官方 Project SEKAI 宵崎奏 Live2D 动图画廊（点击实时播放）</h3><span class="badge accent">${motions.filter(m => m.ready).length}/${motions.length} READY</span></div>
      <div class="l2d-layout">
        <div class="l2d-stage">
          ${media?.data_url
            ? `<img src="${media.data_url}" alt="${esc(curId)}" />`
            : `<div class="empty" style="margin-bottom:8px">点击右侧任意动作加载动图预览…</div>`
          }
          <div class="list-title" style="color:#fbf8f1">${esc(curMeta?.label || curId)} (${esc(curId)})</div>
          <div class="list-meta" style="color:#9d988e">${esc(curMeta?.motion || "")} + ${esc(curMeta?.facial || "")} · ${esc(curMeta?.size_kb || 0)} KB</div>
        </div>
        <div class="l2d-grid">
          ${motions.map(m => `
            <button class="m-chip ${m.id === curId ? "active" : ""}" data-motion="${esc(m.id)}">
              <b>${esc(m.label)}</b>
              <span>/${esc(m.id)}</span>
              <em>${esc(m.size_kb)} KB</em>
            </button>
          `).join("")}
        </div>
      </div>
    </div>
  `;
}

function renderSessions(d) {
  const sessions = d.sessions || [];
  const audit = d.audit || [];
  return `
    <div class="plate-head">
      <div>
        <div class="plate-eyebrow">MODULE 07 // SESSIONS &amp; AUDIT</div>
        <h2 class="plate-title">最近会话与工具执行审计</h2>
      </div>
    </div>
    <div class="grid-2">
      <div class="card featured">
        <div class="card-h"><h3>会话列表（点击查看消息）</h3><span class="badge">${sessions.length}</span></div>
        <div class="list">
          ${sessions.map(s => `
            <div class="list-row">
              <div class="list-main">
                <div class="list-title">${esc(s.umo)}</div>
                <div class="list-meta">消息数: ${esc(s.message_count ?? s.cnt ?? "—")}</div>
              </div>
              <button class="btn btn-sm" data-open-sess="${esc(s.umo)}">查看</button>
            </div>
          `).join("") || `<div class="empty">暂无会话</div>`}
        </div>
        ${state.selectedSessionUmo ? `
          <div style="margin-top:10px">
            <div class="plate-eyebrow">SESSION // ${esc(state.selectedSessionUmo)}</div>
            <div class="list" style="max-height:240px;overflow:auto">
              ${state.sessionMsgs.map(m => `
                <div class="list-row"><div class="list-main">
                  <div class="list-title">${esc(m.sender_name || m.role)} <span class="muted">(${esc(m.role)})</span></div>
                  <div class="list-meta">${esc(m.content)}</div>
                </div></div>
              `).join("") || `<div class="empty">空会话</div>`}
            </div>
          </div>
        ` : ""}
      </div>

      <div class="card">
        <div class="card-h"><h3>工具调用审计（最近 40 条）</h3><span class="badge">${audit.length}</span></div>
        <div class="list" style="max-height:420px;overflow:auto">
          ${audit.map(a => `
            <div class="list-row"><div class="list-main">
              <div class="list-title"><span class="badge accent">${esc(a.tool)}</span> QQ ${esc(a.sender)}</div>
              <div class="list-meta">${esc(String(a.args || "").slice(0, 100))}</div>
            </div></div>
          `).join("") || `<div class="empty">暂无审计记录</div>`}
        </div>
      </div>
    </div>
  `;
}

function renderLogs(d) {
  const lines = d.lines || [];
  return `
    <div class="plate-head">
      <div>
        <div class="plate-eyebrow">MODULE 08 // LIVE LOG STREAM</div>
        <h2 class="plate-title">运行日志检查器</h2>
      </div>
      <div class="plate-actions">
        ${["kanade", "astrbot", "tts"].map(src => `
          <button class="btn btn-sm ${state.logSource === src ? "btn-primary" : ""}" data-log-src="${src}">${src.toUpperCase()}</button>
        `).join("")}
      </div>
    </div>
    <div class="muted" style="margin-bottom:8px">来源：${esc(d.path || "")}</div>
    <div class="log-box">
      ${lines.map(ln => {
        const cls = /\[ERRO\]|ERROR|Traceback|Exception/i.test(ln) ? "log-err" : (/\[WARN\]|WARN/i.test(ln) ? "log-warn" : "");
        return `<div class="${cls}">${esc(ln)}</div>`;
      }).join("")}
    </div>
  `;
}

function renderSettings(d) {
  const bot = d.bot || {};
  const tts = d.tts || {};
  const l2d = d.live2d || {};
  const persona = (d.persona || {}).system_prompt || "";
  return `
    <div class="plate-head">
      <div>
        <div class="plate-eyebrow">MODULE 09 // PERSONA &amp; CORE CONFIG</div>
        <h2 class="plate-title">小奏人格、唤醒与语音/Live2D 配置</h2>
      </div>
      <button class="btn btn-primary" id="btnSaveSettings">保存全部配置</button>
    </div>
    <div class="grid-2">
      <div class="card featured">
        <div class="card-h"><h3>基础身份与路由</h3></div>
        <div class="field"><label>Bot 名称</label><input class="input" id="cfgBotName" value="${esc(bot.name || "小奏")}" /></div>
        <div class="field"><label>唤醒前缀（逗号分隔）</label><input class="input" id="cfgWake" value="${esc((bot.wake_prefixes || []).join(", "))}" /></div>
        <div class="field"><label>允许的群（每行一个，留空=不限）</label><textarea class="textarea" style="min-height:68px" id="cfgGroups">${esc((bot.allowed_groups || []).join("\n"))}</textarea></div>
        <div class="field"><label>常驻 TTS 地址</label><input class="input" id="cfgTtsUrl" value="${esc(tts.http_url || "http://127.0.0.1:9880")}" /></div>
        <div class="bar">
          <label><input type="checkbox" id="cfgTtsEn" ${tts.enabled ? "checked" : ""} /> 启用本地语音</label>
          <label><input type="checkbox" id="cfgL2dEn" ${l2d.enabled !== false ? "checked" : ""} /> 启用官方 Live2D</label>
        </div>
      </div>

      <div class="card">
        <div class="card-h"><h3>小奏 System Prompt（人格设定）</h3></div>
        <textarea class="textarea" style="min-height:280px" id="cfgPersona">${esc(persona)}</textarea>
      </div>
    </div>
  `;
}

function renderStage() {
  const stage = document.getElementById("stage");
  const d = state.cache[state.tab] || {};
  if (state.tab === "overview") stage.innerHTML = renderOverview(d);
  else if (state.tab === "whosin") stage.innerHTML = renderWhosin(d);
  else if (state.tab === "players") stage.innerHTML = renderPlayers(d);
  else if (state.tab === "memories") stage.innerHTML = renderMemories(d);
  else if (state.tab === "providers") stage.innerHTML = renderProviders(d);
  else if (state.tab === "voice_live2d") stage.innerHTML = renderVoiceLive2D(d);
  else if (state.tab === "sessions") stage.innerHTML = renderSessions(d);
  else if (state.tab === "logs") stage.innerHTML = renderLogs(d);
  else if (state.tab === "settings") stage.innerHTML = renderSettings(d);
  bindEvents();
}

function bindEvents() {
  const stage = document.getElementById("stage");
  if (!stage) return;

  stage.querySelectorAll("[data-act]").forEach(btn => {
    btn.onclick = async () => {
      const a = btn.dataset.act;
      if (a === "start_kc") { toast("正在启动 KanadeCore (6201)…"); await runAction("start_kanade_core", {}, "overview"); toast("KanadeCore 启动指令已执行"); }
      if (a === "stop_kc") { await runAction("stop_kanade_core", {}, "overview"); toast("已停止 6201 服务"); }
      if (a === "start_tts") { toast("正在唤醒 9880 常驻语音看门狗…"); await runAction("start_tts", {}, state.tab); toast("语音看门狗已触发"); }
    };
  });

  // Whosin
  const btnB = document.getElementById("btnAddBooking");
  if (btnB) btnB.onclick = async () => {
    const text = document.getElementById("bookingInput").value.trim();
    if (!text) return;
    const r = await runAction("add_booking", { text }, "whosin");
    if (r.ok) toast("包场登记成功");
  };
  stage.querySelectorAll("[data-del-booking]").forEach(b => {
    b.onclick = async () => { await runAction("delete_booking", { id: Number(b.dataset.delBooking) }, "whosin"); toast("已删除包场"); };
  });
  const btnP = document.getElementById("btnAddPoints");
  if (btnP) btnP.onclick = async () => {
    const qq = document.getElementById("ptQq").value.trim();
    const delta = Number(document.getElementById("ptDelta").value || 0);
    const r = await runAction("add_points", { qq, delta }, "whosin");
    if (r.ok) toast(`点数已更新，当前余额 ${r.balance}`);
  };

  // Players
  const pSearch = document.getElementById("playerSearch");
  const btnPS = document.getElementById("btnPlayerSearch");
  if (btnPS && pSearch) {
    const go = () => { state.playerQuery = pSearch.value.trim(); loadTab("players", state.playerQuery); };
    btnPS.onclick = go;
    pSearch.onkeydown = (e) => { if (e.key === "Enter") go(); };
  }
  stage.querySelectorAll("[data-edit-player]").forEach(btn => {
    btn.onclick = () => {
      const qq = btn.dataset.editPlayer;
      const list = (state.cache.players || {}).players || [];
      state.selectedPlayer = list.find(x => String(x.qq) === String(qq)) || null;
      renderStage();
    };
  });
  const btnCloseP = document.getElementById("btnClosePlayer");
  if (btnCloseP) btnCloseP.onclick = () => { state.selectedPlayer = null; renderStage(); };
  const btnSaveP = document.getElementById("btnSavePlayer");
  if (btnSaveP && state.selectedPlayer) btnSaveP.onclick = async () => {
    const r = await runAction("update_player", {
      qq: state.selectedPlayer.qq,
      name: document.getElementById("epName").value.trim(),
      role: document.getElementById("epRole").value.trim(),
      profile: document.getElementById("epProfile").value.trim(),
      notes: document.getElementById("epNotes").value,
    }, "players");
    if (r.ok) { state.selectedPlayer = r.player; toast("玩家档案已保存"); }
  };

  // Memories
  const btnAM = document.getElementById("btnAddMem");
  if (btnAM) btnAM.onclick = async () => {
    const content = document.getElementById("newMemInput").value.trim();
    if (!content) return;
    const r = await runAction("add_memory", { content, scope: "group" }, "memories");
    if (r.ok) toast("已写入长期记忆");
  };
  const mSearch = document.getElementById("memSearch");
  const btnMS = document.getElementById("btnMemSearch");
  if (btnMS && mSearch) {
    const go = () => { state.memoryQuery = mSearch.value.trim(); loadTab("memories", state.memoryQuery); };
    btnMS.onclick = go;
    mSearch.onkeydown = (e) => { if (e.key === "Enter") go(); };
  }
  stage.querySelectorAll("[data-del-mem]").forEach(b => {
    b.onclick = async () => { await runAction("delete_memory", { id: Number(b.dataset.delMem) }, "memories"); toast("记忆已删除"); };
  });

  // Providers
  stage.querySelectorAll("[data-prov-toggle]").forEach(b => {
    b.onclick = async () => {
      await runAction("toggle_provider", { id: b.dataset.provToggle, enabled: b.dataset.next === "1" }, "providers");
      toast("模型源状态已切换");
    };
  });
  stage.querySelectorAll("[data-prov-def]").forEach(b => {
    b.onclick = async () => {
      await runAction("set_default_provider", { id: b.dataset.provDef }, "providers");
      toast("已更新默认模型源");
    };
  });
  stage.querySelectorAll("[data-prov-test]").forEach(b => {
    b.onclick = async () => {
      const id = b.dataset.provTest;
      state.providerTest[id] = { ok: true, msg: "测速中…" };
      renderStage();
      const r = await runAction("test_provider", { id });
      state.providerTest[id] = r.ok
        ? { ok: true, msg: `OK ${r.latency_ms}ms: ${r.reply}` }
        : { ok: false, msg: `FAIL: ${r.error}` };
      renderStage();
    };
  });

  // Voice & Live2D
  const btnTts = document.getElementById("btnTestTts");
  if (btnTts) btnTts.onclick = async () => {
    const text = document.getElementById("ttsInput").value.trim();
    state.ttsResult = { ok: true, msg: "合成中（约 2~3 秒）…" };
    renderStage();
    const r = await runAction("test_tts", { text, lang: "ja" });
    state.ttsResult = r.ok
      ? { ok: true, msg: `合成成功：${r.elapsed_ms}ms · ${(r.bytes / 1024).toFixed(1)} KB → ${r.file}` }
      : { ok: false, msg: r.error || "合成失败" };
    renderStage();
  };
  stage.querySelectorAll("[data-motion]").forEach(b => {
    b.onclick = () => loadMotionPreview(b.dataset.motion);
  });

  // Sessions
  stage.querySelectorAll("[data-open-sess]").forEach(b => {
    b.onclick = async () => {
      const umo = b.dataset.openSess;
      state.selectedSessionUmo = umo;
      const r = await runAction("session_messages", { umo });
      state.sessionMsgs = r.messages || [];
      renderStage();
    };
  });

  // Logs
  stage.querySelectorAll("[data-log-src]").forEach(b => {
    b.onclick = () => { state.logSource = b.dataset.logSrc; loadTab("logs", state.logSource); };
  });

  // Settings
  const btnSS = document.getElementById("btnSaveSettings");
  if (btnSS) btnSS.onclick = async () => {
    const patch = {
      bot: {
        name: document.getElementById("cfgBotName").value.trim() || "小奏",
        wake_prefixes: document.getElementById("cfgWake").value.split(",").map(s => s.trim()).filter(Boolean),
        allowed_groups: document.getElementById("cfgGroups").value.split("\n").map(s => s.trim()).filter(Boolean),
      },
      tts: {
        http_url: document.getElementById("cfgTtsUrl").value.trim() || "http://127.0.0.1:9880",
        enabled: document.getElementById("cfgTtsEn").checked,
      },
      live2d: {
        enabled: document.getElementById("cfgL2dEn").checked,
      },
      persona: {
        system_prompt: document.getElementById("cfgPersona").value,
      },
    };
    const r = await runAction("save_settings", patch, "settings");
    if (r.ok) toast("配置与人格已保存至 kanade.db");
  };
}

// Header controls
document.getElementById("btnTheme").onclick = () => setTheme(state.theme === "dark" ? "light" : "dark", true);
document.getElementById("btnRefresh").onclick = () => loadTab(state.tab, state.tab === "logs" ? state.logSource : "");
document.getElementById("btnContext").onclick = async () => {
  const ov = state.cache.overview;
  if (!ov) return;
  try {
    await app.updateModelContext({
      content: [{
        type: "text",
        text: `Kanade Core 当前状态：玩家 ${ov.stats?.players}、记忆 ${ov.stats?.memories}、KanadeCore(6201)=${ov.services?.kanade_core?.online ? "在线" : "离线"}、TTS(9880)=${ov.services?.kanade_tts?.online ? "在线" : "离线"}、Live2D=${ov.services?.live2d?.ready_count}/${ov.services?.live2d?.total_count}。`,
      }],
    });
    toast("已将 Kanade Core 状态附加到下条对话上下文");
  } catch (e) {
    toast("无法附加上下文", true);
  }
};

// Register MCP App lifecycle handlers BEFORE connect()!
app.ontoolinput = ({ arguments: args }) => {
  if (args && args.tab) state.tab = String(args.tab);
  renderTabs();
};

app.ontoolresult = (result) => {
  const sc = result?.structuredContent;
  if (sc && sc.overview) {
    state.cache.overview = sc.overview;
    if (sc.activeTab) state.tab = sc.activeTab;
    renderTabs();
    if (state.tab === "overview") {
      renderStage();
    } else {
      loadTab(state.tab);
    }
  }
};

app.onhostcontextchanged = (ctx) => {
  if (ctx?.styles?.variables) applyHostStyleVariables(ctx.styles.variables);
  if (ctx?.theme && !state.userPinnedTheme) {
    applyDocumentTheme(ctx.theme);
    setTheme(ctx.theme, false);
  }
};

// Boot
renderTabs();
(async () => {
  // Support direct standalone preview in headless browser QA when not inside an MCP iframe
  if (window.parent === window && window.__PREVIEW_DATA__) {
    state.cache.overview = window.__PREVIEW_DATA__.overview;
    state.cache.voice_live2d = window.__PREVIEW_DATA__.voice_live2d;
    if (window.__PREVIEW_DATA__.theme) setTheme(window.__PREVIEW_DATA__.theme, true);
    if (window.__PREVIEW_DATA__.tab) state.tab = window.__PREVIEW_DATA__.tab;
    renderTabs();
    renderStage();
    return;
  }

  try {
    await app.connect();
    state.connected = true;
    const ctx = app.getHostContext();
    if (ctx?.styles?.variables) applyHostStyleVariables(ctx.styles.variables);
    if (ctx?.theme && !state.userPinnedTheme) {
      applyDocumentTheme(ctx.theme);
      setTheme(ctx.theme, false);
    }
    const caps = app.getHostCapabilities() || {};
    const ctxBtn = document.getElementById("btnContext");
    if (ctxBtn && caps.updateModelContext) ctxBtn.hidden = false;

    // If opened directly from aux_pane / global sidebar before ontoolresult arrives, load overview cleanly
    if (!state.cache[state.tab]) {
      await loadTab(state.tab);
    }
  } catch (err) {
    document.getElementById("stage").innerHTML = `<div class="empty">MCP App 初始化等待中：${esc(err.message || err)}</div>`;
  }
})();
