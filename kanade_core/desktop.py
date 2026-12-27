"""Kanade Core desktop control center.

A small native Tkinter shell around the local FastAPI service.  It starts and
stops the backend, opens the dashboard in an Edge app window, and exposes the
backup/import/log operations that used to require PowerShell.
"""
from __future__ import annotations

import json
import os
import socket
import subprocess
import sys
import threading
import time
import urllib.request
import webbrowser
from datetime import datetime
from pathlib import Path
import tkinter as tk
from tkinter import messagebox, ttk

from app.backup import create_backup

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data"
LOG = DATA / "logs" / "kanade.log"
BACKUP_DIR = DATA / "backups"
DEFAULT_PORT = 6201


def _python() -> Path:
    local = ROOT / ".venv" / "Scripts" / "python.exe"
    if local.exists():
        return local
    fallback = Path(os.environ.get("LOCALAPPDATA", "")) / "AstrBot" / "backend" / "python" / "python.exe"
    if fallback.exists():
        return fallback
    return Path(sys.executable)


def _no_proxy_env() -> dict[str, str]:
    env = dict(os.environ)
    for k in ("HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY", "http_proxy", "https_proxy", "all_proxy"):
        env.pop(k, None)
    env["NO_PROXY"] = "*"
    env["no_proxy"] = "*"
    return env


def _health(port: int) -> dict | None:
    try:
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        with opener.open(f"http://127.0.0.1:{port}/api/health", timeout=2) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except Exception:
        return None


def _napcat_running() -> bool:
    try:
        with socket.create_connection(("127.0.0.1", 6099), timeout=0.4):
            return True
    except OSError:
        return False


def _start_napcat() -> bool:
    launcher = Path(os.environ.get("LOCALAPPDATA", "")) / "DCSBot" / "NapCat" / "launcher-user.bat"
    if not launcher.exists():
        return False
    creation = 0x08000000 if os.name == "nt" else 0
    subprocess.Popen(["cmd.exe", "/c", "launcher-user.bat"], cwd=str(launcher.parent), creationflags=creation)
    return True


def _edge() -> Path | None:
    candidates = [
        Path(os.environ.get("PROGRAMFILES(X86)") or r"C:\Program Files (x86)") / "Microsoft" / "Edge" / "Application" / "msedge.exe",
        Path(os.environ.get("PROGRAMFILES") or r"C:\Program Files") / "Microsoft" / "Edge" / "Application" / "msedge.exe",
        Path(os.environ.get("LOCALAPPDATA", "")) / "Microsoft" / "Edge" / "Application" / "msedge.exe",
    ]
    for path in candidates:
        if path.exists():
            return path
    return None


class Desktop(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("♪ Kanade Core · 宵崎奏浅色控制台")
        self.geometry("820x640")
        self.minsize(720, 560)
        self.configure(bg="#f3f7fa")
        self.proc: subprocess.Popen | None = None
        self.port = tk.IntVar(value=DEFAULT_PORT)
        self.auto_open = tk.BooleanVar(value=True)
        self.status = tk.StringVar(value="正在检查后端…")
        self._build()
        self.after(200, self.refresh_status)
        self.protocol("WM_DELETE_WINDOW", self.on_close)

    def _build(self):
        style = ttk.Style(self)
        try:
            style.theme_use("clam")
        except tk.TclError:
            pass
        style.configure("TFrame", background="#f3f7fa")
        style.configure("TLabel", background="#f3f7fa", foreground="#2c3e50", font=("Microsoft YaHei UI", 10))
        style.configure("Title.TLabel", font=("Cascadia Code", 20, "bold"), foreground="#4e79a7")
        style.configure("Sub.TLabel", foreground="#52687d", font=("Microsoft YaHei UI", 9))
        style.configure("TButton", font=("Microsoft YaHei UI", 10), padding=7, background="#ffffff", foreground="#1b2836")
        style.map("TButton", background=[("active", "#e4eef6")], foreground=[("active", "#3a6390")])

        outer = ttk.Frame(self, padding=22)
        outer.pack(fill="both", expand=True)
        ttk.Label(outer, text="♪ KANADE CORE", style="Title.TLabel").pack(anchor="w")
        ttk.Label(outer, text="宵崎奏 · 晨光音盒浅色控制台", style="Sub.TLabel").pack(anchor="w", pady=(2, 16))

        status_card = tk.Frame(outer, bg="#ffffff", highlightbackground="#c5d5e2", highlightthickness=1)
        status_card.pack(fill="x", pady=(0, 14))
        tk.Label(status_card, text="⏺", bg="#ffffff", fg="#248290", font=("Cascadia Code", 14)).pack(side="left", padx=(14, 8), pady=12)
        tk.Label(status_card, textvariable=self.status, bg="#ffffff", fg="#1b2836", font=("Microsoft YaHei UI", 10), anchor="w").pack(side="left", fill="x", expand=True, pady=12)

        row = ttk.Frame(outer)
        row.pack(fill="x", pady=(0, 10))
        ttk.Label(row, text="端口").pack(side="left")
        ttk.Entry(row, textvariable=self.port, width=8).pack(side="left", padx=(6, 16))
        ttk.Checkbutton(row, text="启动后打开控制台", variable=self.auto_open).pack(side="left")

        buttons = ttk.Frame(outer)
        buttons.pack(fill="x", pady=(4, 12))
        for text, command in (
            ("♪ 启动后端", self.start_backend),
            ("■ 停止后端", self.stop_backend),
            ("↻ 重载 OneBot", self.reload_onebot),
            ("✧ 打开控制台", self.open_dashboard),
            ("↓ 立即备份", self.backup),
            ("⇄ 导入 AstrBot", self.import_astrbot),
            ("☰ 打开日志", self.open_logs),
        ):
            ttk.Button(buttons, text=text, command=command).pack(side="left", padx=(0, 8))

        ttk.Label(outer, text="运行记录", style="Sub.TLabel").pack(anchor="w", pady=(8, 4))
        self.log = tk.Text(outer, height=12, bg="#ffffff", fg="#1e2d3b", insertbackground="#4e79a7",
                           highlightbackground="#c5d5e2", highlightthickness=1,
                           relief="flat", font=("Consolas", 9), padx=12, pady=10)
        self.log.pack(fill="both", expand=True)
        self.write("Kanade Core 桌面控制台已就绪。")

    def write(self, message: str):
        stamp = datetime.now().strftime("%H:%M:%S")
        self.log.insert("end", f"❯ [{stamp}] {message}\n")
        self.log.see("end")

    def refresh_status(self):
        health = _health(self.port.get())
        if health:
            self.status.set(f"后端在线 · {health.get('service')} {health.get('version')} · OneBot {'在线' if health.get('onebot') else '离线'}")
        else:
            self.status.set("后端未启动 · 点击「启动后端」")
        self.after(3000, self.refresh_status)

    def start_backend(self):
        if _health(self.port.get()):
            self.write("后端已经在运行。")
            if self.auto_open.get():
                self.open_dashboard()
            return
        py = _python()
        if not py.exists():
            messagebox.showerror("找不到 Python", "请先创建 .venv 或安装 Python 3.10+。")
            return
        DATA.mkdir(parents=True, exist_ok=True)
        (DATA / "logs").mkdir(parents=True, exist_ok=True)
        out = open(DATA / "logs" / "desktop-backend.log", "a", encoding="utf-8")
        creation = 0x08000000 if os.name == "nt" else 0  # CREATE_NO_WINDOW
        try:
            self.proc = subprocess.Popen(
                [str(py), "-B", "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", str(self.port.get())],
                cwd=str(ROOT), stdout=out, stderr=out, creationflags=creation, env=_no_proxy_env(),
            )
        except Exception as exc:
            messagebox.showerror("启动失败", repr(exc))
            return
        self.write(f"已启动后端 PID {self.proc.pid}，等待健康检查…")
        port = self.port.get()
        auto_open = self.auto_open.get()
        threading.Thread(target=self._wait_health, args=(port, auto_open), daemon=True).start()

    def _wait_health(self, port: int, auto_open: bool):
        # Tk variables must be read on the main thread; capture them above.
        for _ in range(40):
            if _health(port):
                self.after(0, lambda: self.write("后端健康检查通过。"))
                if auto_open:
                    self.after(300, self.open_dashboard)
                return
            time.sleep(0.5)
        self.after(0, lambda: self.write("后端启动超时，请查看 data/logs/desktop-backend.log。"))

    def stop_backend(self):
        if not self.proc or self.proc.poll() is not None:
            self.write("没有由本窗口启动的后端进程；如使用 run.ps1 启动，请用 stop.ps1。")
            return
        self.proc.terminate()
        try:
            self.proc.wait(timeout=8)
        except subprocess.TimeoutExpired:
            self.proc.kill()
        self.write("后端已停止。")
        self.proc = None
        self.refresh_status()

    def reload_onebot(self):
        self.write("正在重载 OneBot…")
        threading.Thread(target=self._reload_onebot_worker, daemon=True).start()

    def _reload_onebot_worker(self):
        port = self.port.get()
        if not _health(port):
            self.after(0, self.start_backend)
            return
        if not _napcat_running():
            self.after(0, lambda: self.write("NapCat 未运行，正在拉起…"))
            if not _start_napcat():
                self.after(0, lambda: self.write("未找到 NapCat launcher-user.bat。"))
                return
            for _ in range(20):
                time.sleep(1)
                if _napcat_running():
                    break
        try:
            req = urllib.request.Request(
                f"http://127.0.0.1:{port}/api/onebot/reload", method="POST"
            )
            opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
            with opener.open(req, timeout=15) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            self.after(0, lambda: self.write(f"OneBot 重载请求：{data.get('action')}"))
        except Exception as exc:
            self.after(0, lambda: self.write(f"重载请求失败：{exc!r}"))
            return
        for _ in range(20):
            time.sleep(1)
            health = _health(port)
            if health and health.get("onebot"):
                self.after(0, lambda: self.write("OneBot 已重新连接。"))
                return
        self.after(0, lambda: self.write("OneBot 仍未连接；请检查 NapCat 登录/扫码。"))

    def open_dashboard(self):
        url = f"http://127.0.0.1:{self.port.get()}/"
        edge = _edge()
        if edge:
            try:
                subprocess.Popen([str(edge), f"--app={url}", "--window-size=1440,960"])
                self.write("已在 Edge 应用窗口打开控制台。")
                return
            except Exception:
                pass
        webbrowser.open(url)
        self.write("已用默认浏览器打开控制台。")

    def backup(self):
        try:
            dest = create_backup(DATA, BACKUP_DIR)
            self.write(f"备份完成：{dest}")
            messagebox.showinfo("备份完成", str(dest))
        except Exception as exc:
            messagebox.showerror("备份失败", repr(exc))

    def import_astrbot(self):
        py = _python()
        try:
            result = subprocess.run(
                [str(py), "-B", str(ROOT / "migrate_astrbot.py")],
                cwd=str(ROOT), capture_output=True, text=True, timeout=120,
            )
            text = (result.stdout or result.stderr or "").strip()
            self.write("导入输出：\n" + text[:4000])
            messagebox.showinfo("导入完成", text[:1500] or "已完成，请查看运行记录。")
        except Exception as exc:
            messagebox.showerror("导入失败", repr(exc))

    def open_logs(self):
        LOG.parent.mkdir(parents=True, exist_ok=True)
        LOG.touch(exist_ok=True)
        if os.name == "nt":
            os.startfile(str(LOG))
        else:
            webbrowser.open(LOG.as_uri())

    def on_close(self):
        if self.proc and self.proc.poll() is None:
            if not messagebox.askyesno("退出", "后端仍在运行。要停止它并退出吗？"):
                return
            self.stop_backend()
        self.destroy()


if __name__ == "__main__":
    Desktop().mainloop()
