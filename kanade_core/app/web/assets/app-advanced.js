/* Kanade Core — advanced console layer */
(() => {
  const $ = (sel, root = document) => root.querySelector(sel);
  const $$ = (sel, root = document) => Array.from(root.querySelectorAll(sel));
  const escHtml = (value) => String(value ?? "").replace(/[&<>"']/g, (m) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[m]));
  const PAGE_IDS = ["overview", "whosin", "sessions", "providers", "memory", "players", "tasks", "tools", "logs", "settings"];
  const PAGE_LABELS = {
    overview: "总览", whosin: "店务", sessions: "会话", providers: "模型源", memory: "记忆库",
    players: "玩家档案", tasks: "定时任务", tools: "工具与权限", logs: "运行日志", settings: "设置"
  };
  const ALIASES = {
    overview: ["总览", "首页", "home", "o"], whosin: ["店务", "店", "w"], sessions: ["会话", "聊天", "s"],
    providers: ["模型源", "模型", "provider", "p"], memory: ["记忆库", "记忆", "m"], players: ["玩家档案", "玩家", "u"],
    tasks: ["定时任务", "定时", "任务", "t"], tools: ["工具", "权限", "x"], logs: ["运行日志", "日志", "l"],
    settings: ["设置", "配置", "c"]
  };

  let selected = 0;
  let filtered = [];
  let gPrefix = false;
  let gTimer = 0;
  const history = [];
  let historyIndex = 0;

  function advToast(message, type = "info") {
    const root = $("#toastRoot");
    if (!root) return;
    const node = document.createElement("div");
    node.className = "toast-dot" + (type === "error" ? " error" : "");
    node.textContent = message;
    root.appendChild(node);
    setTimeout(() => node.remove(), 4200);
  }

  function go(page) {
    if (!PAGE_IDS.includes(page)) return;
    location.hash = "#/" + page;
  }

  function setPath(page) {
    const el = $("#statusPath");
    if (el) el.textContent = PAGE_LABELS[page] || page;
  }

  async function action(name) {
    if (name === "reload") {
      try {
        const r = await fetch("/api/onebot/reload", { method: "POST", credentials: "same-origin" });
        const data = await r.json().catch(() => ({}));
        advToast(data.action === "closed" ? "OneBot 已断开，等待重连…" : data.action === "start_napcat" ? "NapCat 未运行，已尝试拉起…" : "NapCat 已在线，等待 OneBot 连接…");
      } catch (err) {
        advToast("重载失败：" + err.message, "error");
      }
      return;
    }
    if (name === "refresh") { $("#refreshBtn")?.click(); return; }
    if (name === "theme") { $("#themeBtn")?.click(); return; }
    if (name === "import") {
      if (!confirm("导入 AstrBot 数据？已有数据不会被清空。")) return;
      try {
        const r = await fetch("/api/import/astrbot", { method: "POST", credentials: "same-origin", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ force: false }) });
        const data = await r.json();
        if (!r.ok) throw new Error(data.detail || "导入失败");
        advToast(`导入完成：${data.summary.providers || 0} 个模型源 / ${data.summary.players || 0} 位玩家 / ${data.summary.memories || 0} 条记忆`);
      } catch (err) {
        advToast(err.message, "error");
      }
      return;
    }
    if (name === "logout") {
      try { await fetch("/api/logout", { method: "POST", credentials: "same-origin" }); } catch (_) {}
      location.href = "/login.html";
      return;
    }
    if (name === "help") { openHelp(); return; }
    if (name === "clear") {
      const view = $("#logView");
      if (view) { view.textContent = ""; view.dataset.raw = ""; }
      else { $("#view")?.scrollTo({ top: 0, behavior: "smooth" }); }
      return;
    }
  }

  const COMMANDS = [
    ...PAGE_IDS.map((page) => ({
      id: "go:" + page,
      label: "go " + page,
      hint: PAGE_LABELS[page],
      run: () => go(page)
    })),
    { id: "act:reload", label: "reload onebot", hint: "重连协议端 / 拉起 NapCat", run: () => action("reload") },
    { id: "act:refresh", label: "refresh", hint: "重新加载当前页", run: () => action("refresh") },
    { id: "act:theme", label: "toggle theme", hint: "暗 / 亮", run: () => action("theme") },
    { id: "act:import", label: "import astrbot", hint: "导入档案 / 记忆 / 模型源", run: () => action("import") },
    { id: "act:logs", label: "open logs", hint: "运行日志", run: () => go("logs") },
    { id: "act:help", label: "keyboard help", hint: "快捷键与命令", run: () => action("help") },
    { id: "act:logout", label: "logout", hint: "退出控制台", run: () => action("logout") }
  ];

  /* ---------------- palette ---------------- */
  function paletteOpen() {
    return $("#palette") && !$("#palette").hidden;
  }

  function renderPalette(query = "") {
    const list = $("#paletteList");
    if (!list) return;
    const q = query.trim().toLowerCase();
    filtered = COMMANDS.filter((c) => !q || (c.label + " " + c.hint).toLowerCase().includes(q)).slice(0, 14);
    if (!filtered.length) { list.innerHTML = '<div class="palette-item">no matches</div>'; return; }
    if (selected >= filtered.length) selected = 0;
    list.innerHTML = filtered.map((c, i) => `<div class="palette-item ${i === selected ? "sel" : ""}" data-idx="${i}"><span class="pi-left">${c.label}</span><em>${c.hint}</em></div>`).join("");
    $$(".palette-item[data-idx]", list).forEach((el) => {
      el.onclick = () => runPalette(Number(el.dataset.idx));
    });
  }

  function openPalette() {
    const box = $("#palette");
    const input = $("#paletteInput");
    if (!box || !input) return;
    box.hidden = false;
    input.value = "";
    selected = 0;
    renderPalette();
    setTimeout(() => input.focus(), 0);
  }

  function closePalette() {
    const box = $("#palette");
    if (box) box.hidden = true;
  }

  function runPalette(index) {
    const cmd = filtered[index];
    if (!cmd) return;
    closePalette();
    cmd.run();
  }

  /* ---------------- help ---------------- */
  function openHelp() {
    const node = $("#help");
    if (node) node.hidden = false;
  }
  function closeHelp() {
    const node = $("#help");
    if (node) node.hidden = true;
  }

  /* ---------------- prompt ---------------- */
  function promptInput() { return $("#promptInput"); }

  function focusPrompt() {
    promptInput()?.focus();
  }

  function promptCompletions(value) {
    const raw = value.replace(/^[:>]\s*/, "").trim().toLowerCase();
    if (!raw) return [];
    const hits = [];
    for (const [page, aliases] of Object.entries(ALIASES)) {
      if (page.startsWith(raw) || aliases.some((a) => a.toLowerCase().startsWith(raw))) hits.push(":" + page);
    }
    for (const a of ["reload", "refresh", "theme", "import", "help", "clear", "logout"]) {
      if (a.startsWith(raw)) hits.push(":" + a);
    }
    return hits;
  }

  async function runPrompt() {
    const input = promptInput();
    if (!input) return;
    const raw = input.value.trim();
    if (!raw) return;
    history.push(raw);
    historyIndex = history.length;
    input.value = "";
    const text = raw.replace(/^[:>]\s*/, "").trim();
    const low = text.toLowerCase();
    if (!low) return;
    for (const [page, aliases] of Object.entries(ALIASES)) {
      if (low === page || aliases.some((a) => a.toLowerCase() === low)) { go(page); return; }
    }
    if (["reload", "重载", "reconnect"].includes(low)) { await action("reload"); return; }
    if (["refresh", "刷新", "r"].includes(low)) { await action("refresh"); return; }
    if (["theme", "主题"].includes(low)) { await action("theme"); return; }
    if (["import", "导入", "迁移"].includes(low)) { await action("import"); return; }
    if (["help", "帮助", "?"].includes(low)) { await action("help"); return; }
    if (["clear", "清屏"].includes(low)) { await action("clear"); return; }
    if (["logout", "退出"].includes(low)) { await action("logout"); return; }
    advToast("command not found: " + raw, "error");
  }

  /* ---------------- inspector ---------------- */
  function fmtDuration(sec) {
    sec = Math.max(0, Number(sec || 0));
    const d = Math.floor(sec / 86400), h = Math.floor(sec % 86400 / 3600), m = Math.floor(sec % 3600 / 60);
    if (d) return `${d}d ${h}h`;
    if (h) return `${h}h ${m}m`;
    return `${m}m ${Math.floor(sec % 60)}s`;
  }

  async function refreshInspector() {
    if (document.hidden || $("#appShell")?.hidden) return;
    try {
      const res = await fetch("/api/overview", { credentials: "same-origin" });
      if (!res.ok) return;
      const ov = await res.json();
      const s = ov.stats || {};
      const connected = ov.onebot && ov.onebot.connected;
      const dot = $("#inspDot");
      if (dot) dot.classList.toggle("off", !connected);
      const onebot = $("#inspOnebot");
      if (onebot) { onebot.textContent = connected ? (ov.onebot.self_id || "online") : "offline"; onebot.className = connected ? "green" : "red"; }
      const model = $("#inspModel"); if (model) model.textContent = ov.provider ? ov.provider.model : "none";
      const up = $("#inspUptime"); if (up) up.textContent = fmtDuration(ov.uptime);
      const sessions = $("#inspSessions"); if (sessions) sessions.textContent = s.total_sessions ?? "—";
      const memories = $("#inspMemories"); if (memories) memories.textContent = s.total_memories ?? "—";
      const players = $("#inspPlayers"); if (players) players.textContent = s.total_players ?? "—";
      const spark = $("#inspSpark");
      if (spark) {
        const daily = (s.daily || []).slice(-7);
        const max = Math.max(1, ...daily.map((d) => Number(d.count || 0)));
        spark.innerHTML = daily.map((d) => `<i style="height:${Math.max(4, Math.round(Number(d.count || 0) / max * 100))}%" title="${d.date}: ${d.count}"></i>`).join("");
      }
      const recent = $("#inspRecent");
      if (recent) {
        const rows = (ov.recent || []).slice(-3).reverse();
        recent.innerHTML = rows.length
          ? rows.map((m) => {
              const who = escHtml(m.sender_name || m.sender_id || "?");
              const text = escHtml(String(m.content || "").slice(0, 70));
              return `<div title="${who}: ${text}"><b>${who}</b>${text}</div>`;
            }).join("")
          : '<span class="muted">waiting…</span>';
      }
    } catch (_) {}
  }

  /* ---------------- log toolbar / line numbers ---------------- */
  function enhanceLogs(logView) {
    if (logView.dataset.enhanced) return;
    logView.dataset.enhanced = "1";
    logView.classList.add("lines");
    const card = logView.closest(".card");
    if (card) {
      const tools = document.createElement("div");
      tools.className = "log-tools";
      tools.innerHTML = '<label><input type="checkbox" id="advAuto" checked> autoscroll</label><label>filter <input type="text" id="advFilter" placeholder="grep…"></label><span id="advCount"></span><span id="advErrors"></span><button class="log-jump" id="advNextErr" type="button">next error</button>';
      card.insertBefore(tools, logView);
      tools.querySelector("#advFilter").addEventListener("input", () => applyLogFilter(logView));
      tools.querySelector("#advAuto").addEventListener("change", (e) => { if (e.target.checked) logView.scrollTop = logView.scrollHeight; });
      tools.querySelector("#advNextErr").addEventListener("click", () => jumpError(logView));
    }
    const render = () => {
      const raw = logView.textContent || "";
      if (logView.dataset.raw === raw) return;
      logView.dataset.raw = raw;
      const lines = raw.split("\n");
      logView.innerHTML = lines.map((line) => {
        let cls = "log-line";
        if (/\[(ERROR|ERRO)\]/.test(line)) cls += " lv-error";
        else if (/\[(WARN|WARNING)\]/.test(line)) cls += " lv-warn";
        else cls += " lv-info";
        return `<span class="${cls}">${line.replace(/&/g, "&amp;").replace(/</g, "&lt;")}</span>`;
      }).join("\n");
      applyLogFilter(logView);
      const auto = $("#advAuto");
      if (!auto || auto.checked) logView.scrollTop = logView.scrollHeight;
    };
    new MutationObserver(render).observe(logView, { childList: true, characterData: true, subtree: true });
    render();
  }

  function applyLogFilter(logView) {
    const q = ($("#advFilter")?.value || "").trim().toLowerCase();
    let shown = 0;
    let errors = 0;
    $$(".log-line", logView).forEach((line) => {
      const hit = !q || line.textContent.toLowerCase().includes(q);
      line.classList.toggle("hide", !hit);
      if (hit) shown++;
      if (line.classList.contains("lv-error") && hit) errors++;
    });
    const count = $("#advCount");
    if (count) count.textContent = q ? `${shown} match` : "";
    const err = $("#advErrors");
    if (err) err.textContent = errors ? `${errors} error` : "";
  }

  let errCursor = -1;
  function jumpError(logView) {
    const all = $$(".log-line.lv-error", logView).filter((el) => !el.classList.contains("hide"));
    if (!all.length) return;
    errCursor = (errCursor + 1) % all.length;
    $$(".log-line.lv-focus", logView).forEach((el) => el.classList.remove("lv-focus"));
    const target = all[errCursor];
    target.classList.add("lv-focus");
    target.scrollIntoView({ block: "center", behavior: "smooth" });
  }

  /* ---------------- view observer ---------------- */
  const view = $("#view");
  if (view) {
    new MutationObserver(() => {
      const logView = $("#logView");
      if (logView) enhanceLogs(logView);
      $$(".stat-value", view).forEach((el) => {
        if (el.dataset.animated) return;
        const target = Number(String(el.textContent || "").replace(/[^\d.]/g, ""));
        if (!Number.isFinite(target) || target <= 0) return;
        el.dataset.animated = "1";
        const start = performance.now();
        const step = (now) => {
          const p = Math.min(1, (now - start) / 620);
          const eased = 1 - Math.pow(1 - p, 3);
          el.textContent = new Intl.NumberFormat("zh-CN").format(Math.round(target * eased));
          if (p < 1) requestAnimationFrame(step);
        };
        el.textContent = "0";
        requestAnimationFrame(step);
      });
    }).observe(view, { childList: true, subtree: true });
  }

  /* ---------------- wiring ---------------- */
  $("#paletteInput")?.addEventListener("input", (e) => { selected = 0; renderPalette(e.target.value); });
  $("#palette")?.addEventListener("click", (e) => { if (e.target.id === "palette") closePalette(); });
  $("#help")?.addEventListener("click", (e) => { if (e.target.id === "help") closeHelp(); });
  $("#promptInput")?.addEventListener("keydown", (e) => {
    if (e.key === "Enter") { e.preventDefault(); runPrompt(); return; }
    if (e.key === "ArrowUp") { e.preventDefault(); if (historyIndex > 0) { historyIndex--; e.target.value = history[historyIndex]; } return; }
    if (e.key === "ArrowDown") { e.preventDefault(); if (historyIndex < history.length - 1) { historyIndex++; e.target.value = history[historyIndex]; } else { historyIndex = history.length; e.target.value = ""; } return; }
    if (e.key === "Tab") {
      e.preventDefault();
      const hits = promptCompletions(e.target.value);
      if (hits.length) e.target.value = hits[0] + " ";
    }
  });
  $("#inspReload")?.addEventListener("click", () => action("reload"));
  $("#inspLogs")?.addEventListener("click", () => go("logs"));
  $("#inspSettings")?.addEventListener("click", () => go("settings"));

  document.addEventListener("keydown", (e) => {
    const typing = /^(INPUT|TEXTAREA|SELECT)$/.test(e.target.tagName) || e.target.isContentEditable;
    if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k") {
      e.preventDefault();
      paletteOpen() ? closePalette() : openPalette();
      return;
    }
    if (paletteOpen()) {
      if (e.key === "Escape") { closePalette(); }
      else if (e.key === "ArrowDown") { e.preventDefault(); selected = Math.min(filtered.length - 1, selected + 1); renderPalette($("#paletteInput").value); }
      else if (e.key === "ArrowUp") { e.preventDefault(); selected = Math.max(0, selected - 1); renderPalette($("#paletteInput").value); }
      else if (e.key === "Enter") { e.preventDefault(); runPalette(selected); }
      return;
    }
    if (!$("#help")?.hidden) {
      if (e.key === "Escape") closeHelp();
      return;
    }
    if (e.key === "Escape") { e.target.blur?.(); $("#sidebar")?.classList.remove("open"); return; }
    if (typing) return;
    if (e.key === "?") { e.preventDefault(); openHelp(); return; }
    if (e.key === "/") { e.preventDefault(); focusPrompt(); return; }
    if (e.key.toLowerCase() === "r") { action("refresh"); return; }
    if (e.key.toLowerCase() === "t") { action("theme"); return; }
    if (e.key.toLowerCase() === "g") {
      gPrefix = true;
      clearTimeout(gTimer);
      gTimer = setTimeout(() => { gPrefix = false; }, 900);
      return;
    }
    if (gPrefix) {
      gPrefix = false;
      clearTimeout(gTimer);
      const map = { o: "overview", w: "whosin", s: "sessions", p: "providers", m: "memory", u: "players", t: "tasks", x: "tools", l: "logs", c: "settings" };
      const page = map[e.key.toLowerCase()];
      if (page) { e.preventDefault(); go(page); }
    }
  });

  window.addEventListener("hashchange", () => {
    const page = (location.hash || "#/overview").replace(/^#\//, "");
    setPath(page);
    if (view) {
      view.classList.remove("page-in");
      void view.offsetWidth;
      view.classList.add("page-in");
    }
    $("#sidebar")?.classList.remove("open");
    setTimeout(() => view?.classList.remove("page-in"), 260);
    setTimeout(refreshInspector, 500);
  });

  function tickClock() {
    const el = $("#statusClock");
    if (el) el.textContent = new Date().toLocaleTimeString("zh-CN", { hour12: false });
  }
  setInterval(tickClock, 1000);
  tickClock();
  setPath((location.hash || "#/overview").replace(/^#\//, ""));
  setInterval(refreshInspector, 5000);
  setTimeout(refreshInspector, 800);
  refreshInspector();
})();
