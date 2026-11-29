from __future__ import annotations

import asyncio
import json
import logging
import os
import re
import time
from datetime import datetime
from pathlib import Path

logger = logging.getLogger("kanade.tools")


def _now() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


class ToolBox:
    def __init__(self, db, root: Path):
        self.db = db
        self.root = root

    # ---------- permissions ----------
    def _settings(self) -> dict:
        return self.db.get_settings()

    def _is_admin(self, qq: str) -> bool:
        settings = self._settings()
        owner = str(settings["bot"].get("owner_qq") or "")
        ops = [str(x) for x in (settings["bot"].get("ops") or [])]
        return bool(qq) and (qq == owner or qq in ops)

    def _can_pc(self, ctx: dict) -> bool:
        settings = self._settings()["tools"]
        if not settings.get("pc_enabled"):
            return False
        qq = str(ctx.get("sender") or "")
        admin = str(settings.get("pc_admin_qq") or "")
        if ctx.get("private"):
            return qq == admin
        group = str(ctx.get("group_id") or "")
        if group in [str(x) for x in (settings.get("pc_groups_all") or [])]:
            return True
        if group in [str(x) for x in (settings.get("pc_groups_admin") or [])]:
            return qq == admin
        return False

    def _can_opencode(self, ctx: dict) -> bool:
        settings = self._settings()["tools"]
        return bool(settings.get("opencode_enabled")) and self._can_pc(ctx)


    def _search_enabled(self) -> bool:
        return bool(self._settings()["tools"].get("web_enabled", True))

    def _search_key(self) -> str:
        providers = self.db.list_providers()
        preferred = [p for p in providers if str(p.get("id") or "") == "deepseek"]
        fallback = [
            p for p in providers
            if "api.deepseek.com" in str(p.get("base_url") or "")
        ]
        for item in preferred + fallback:
            key = str(item.get("api_key") or "").strip()
            if key:
                return key
        return ""

    async def _deepseek_search(self, key: str, query: str, count: int = 5) -> list[dict]:
        import aiohttp

        timeout = aiohttp.ClientTimeout(total=25)
        async with aiohttp.ClientSession(timeout=timeout) as session:
            async with session.post(
                "https://api.deepseek.com/v1/tools/search",
                headers={"Authorization": f"Bearer {key}"},
                json={"query": query[:128], "count": count},
            ) as resp:
                if resp.status != 200:
                    raise RuntimeError(f"HTTP {resp.status}")
                data = await resp.json()
        return data.get("results") or []

    async def _deepseek_fetch(self, key: str, url: str) -> str:
        import aiohttp

        timeout = aiohttp.ClientTimeout(total=30)
        try:
            async with aiohttp.ClientSession(timeout=timeout) as session:
                async with session.post(
                    "https://api.deepseek.com/v1/tools/fetch",
                    headers={"Authorization": f"Bearer {key}"},
                    json={"url": url},
                ) as resp:
                    if resp.status != 200:
                        return ""
                    page = await resp.json()
            return str(page.get("content") or "")
        except Exception:
            return ""

    async def _future_task(self, ctx: dict, args: dict) -> str:
        qq = str(ctx.get("sender") or "")
        if not self._is_admin(qq):
            return "定时任务只有店主和管理员能改。"
        action = str(args.get("action") or "list")
        if action == "list":
            rows = self.db.list_tasks()
            if not rows:
                return "现在没有定时任务。"
            lines = []
            for row in rows:
                when = row.get("cron") if row.get("kind") == "cron" else row.get("run_at")
                state = "开" if row.get("enabled") else "关"
                lines.append(f"#{row['id']} [{state}] {row.get('name') or ''} {when} → {str(row.get('note') or '')[:40]}")
            return "\n".join(lines[:20])
        if action == "delete":
            raw = str(args.get("job_id") or "").strip().lstrip("#")
            if not raw.isdigit():
                return "要删哪个任务？给我任务编号。"
            if not self.db.get_task(int(raw)):
                return "没有这个编号的任务。"
            self.db.delete_task(int(raw))
            return f"任务 #{raw} 删掉了。"
        note = str(args.get("note") or "").strip()
        if not note:
            return "要写清楚到期时做什么，不然我会不知道干什么。"
        target = str(ctx.get("umo") or "")
        if not target:
            return "当前会话没法挂任务。"
        cron = str(args.get("cron") or "").strip()
        run_at = str(args.get("run_at") or "").strip()
        if cron:
            from .tasks import next_cron_time

            calc = next_cron_time(cron)
            if calc is None:
                return "cron 表达式不对，例如 0 8 * * *。"
            kind = "cron"
        elif run_at:
            from datetime import datetime as _dt

            try:
                _dt.fromisoformat(run_at)
            except ValueError:
                return "run_at 要是 ISO 时间，例如 2026-12-01T09:30:00。"
            kind = "once"
        else:
            return "要么给 cron（重复），要么给 run_at（只跑一次）。"
        task_id = self.db.add_task(
            kind=kind,
            cron=cron,
            run_at=run_at,
            name=str(args.get("name") or "")[:40],
            note=note,
            target=target,
            created_by=qq,
        )
        return f"记住了，任务 #{task_id}，到期会回到这里做这件事。"

    async def _voice_say(self, ctx: dict, text: str) -> str:
        from .tts import TTSService

        tts = TTSService(self.db, self.root)
        if not tts.allowed(ctx):
            return "这个群没有开语音，或者你不在授权范围里。"
        onebot = ctx.get("onebot")
        evt = ctx.get("evt")
        if onebot is None or not isinstance(evt, dict):
            return "当前会话不支持直接发语音。"
        path = await tts.synthesize(text)
        if not path:
            return "语音合成失败了，稍后再试试。"
        ok = await onebot.send_record(evt, path)
        tts.prune()
        if not ok:
            return "语音合成好了，但发送失败。"
        return "已经用语音发出来了。"

    async def _web_search(self, query: str) -> str:
        query = str(query or "").strip()[:128]
        if not query:
            return "搜索关键词为空。"
        key = self._search_key()
        if not key:
            return "联网搜索暂时不可用（没找到 DeepSeek 密钥）。"
        try:
            results = await self._deepseek_search(key, query, 5)
        except Exception as exc:
            return f"联网搜索失败：{exc}"
        if not results:
            return "没有搜到相关结果。"
        lines = []
        for item in results[:5]:
            title = str(item.get("title") or "").strip()
            summary = str(item.get("summary") or item.get("snippet") or "").strip()
            link = str(item.get("url") or "").strip()
            date = str(item.get("date") or "")[:10]
            suffix = f"（{date}）" if date else ""
            lines.append(f"- {title}{suffix}\n  {summary[:500]}\n  来源：{link}")
        return "搜索结果如下（请用自己的话简短转述，不要照抄）：\n" + "\n".join(lines)

    async def _moegirl_lookup(self, keyword: str) -> str:
        keyword = str(keyword or "").strip()[:60]
        if not keyword:
            return "查询关键词为空。"
        key = self._search_key()
        if not key:
            return "萌娘百科查询暂时不可用（没找到 DeepSeek 密钥）。"
        try:
            results = await self._deepseek_search(
                key, f"{keyword} site:zh.moegirl.org.cn OR site:moegirl.uk OR site:moegirl.icu", 4
            )
            if not results:
                results = await self._deepseek_search(key, f"{keyword} 萌娘百科", 4)
        except Exception as exc:
            return f"萌娘百科查询失败：{exc}"
        if not results:
            return "萌娘百科上没查到相关词条。"

        def clean(text) -> str:
            return re.sub(r"<[^>]+>", "", str(text or "")).strip()

        best = next(
            (str(it.get("url") or "") for it in results if "zh.moegirl.org.cn" in str(it.get("url") or "")),
            "",
        )
        content = ""
        if best:
            content = (await self._deepseek_fetch(key, best))[:6000]
        lines = []
        for item in results[:3]:
            lines.append(
                f"- {clean(item.get('title'))}\n  {clean(item.get('summary') or item.get('snippet'))[:500]}\n  {str(item.get('url') or '').strip()}"
            )
        text = "萌娘百科查询结果：\n" + "\n".join(lines)
        if content:
            text += "\n\n词条正文节选：\n" + content
        text += "\n（请用自己的话详细转述，不要照抄；以词条内容为准）"
        return text

    # ---------- schemas ----------
    def schemas(self) -> list[dict]:
        tools = [
            {
                "type": "function",
                "function": {
                    "name": "get_time",
                    "description": "获取当前本机日期和时间。",
                    "parameters": {"type": "object", "properties": {}},
                },
            },
            {
                "type": "function",
                "function": {
                    "name": "memory_search",
                    "description": "在长期记忆库中搜索关键词，找回群里长期有效的信息。",
                    "parameters": {
                        "type": "object",
                        "properties": {"query": {"type": "string", "description": "搜索关键词"}},
                        "required": ["query"],
                    },
                },
            },
            {
                "type": "function",
                "function": {
                    "name": "player_lookup",
                    "description": "按群名片或 QQ 搜索玩家档案，返回身份、标签、备注。",
                    "parameters": {
                        "type": "object",
                        "properties": {"keyword": {"type": "string", "description": "群名片或 QQ"}},
                        "required": ["keyword"],
                    },
                },
            },
            {
                "type": "function",
                "function": {
                    "name": "remember",
                    "description": "把一条长期有效的群知识写入长期记忆（仅店主/管理员可用）。",
                    "parameters": {
                        "type": "object",
                        "properties": {"content": {"type": "string", "description": "简短内容，不超过80字"}},
                        "required": ["content"],
                    },
                },
            },
        ]
        if self._settings().get("tts", {}).get("enabled"):
            tools.append(
                {
                    "type": "function",
                    "function": {
                        "name": "voice_say",
                        "description": "把一句很短的话合成为语音发到当前群（日文音色）。文本请先改写成自然的日文，20字以内。",
                        "parameters": {
                            "type": "object",
                            "properties": {"text": {"type": "string", "description": "要念的日文句子，20字以内"}},
                            "required": ["text"],
                        },
                    },
                }
            )
        tools.append(
            {
                "type": "function",
                "function": {
                    "name": "future_task",
                    "description": "管理定时任务（仅店主/管理员）。action=create 新建，list 查看，delete 删除。cron 用五段式如 0 8 * * *，一次性任务用 run_at（ISO 时间）。任务会在到期时唤醒你执行 note 里的说明，并回到当前会话。",
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "action": {"type": "string", "enum": ["create", "list", "delete"]},
                            "name": {"type": "string", "description": "任务名字，简短"},
                            "note": {"type": "string", "description": "到期时要做什么，写给未来的自己"},
                            "cron": {"type": "string", "description": "重复任务的 cron，如 0 23 * * mon-fri"},
                            "run_at": {"type": "string", "description": "一次性任务的 ISO 时间，如 2026-12-01T09:30:00"},
                            "job_id": {"type": "string", "description": "delete 时的任务编号"},
                        },
                        "required": ["action"],
                    },
                },
            }
        )
        if self._search_enabled():
            tools.append(
                {
                    "type": "function",
                    "function": {
                        "name": "web_search",
                        "description": "联网搜索实时信息（新闻、活动、价格、赛事、版本更新等你现知识可能过时的内容）。",
                        "parameters": {
                            "type": "object",
                            "properties": {"query": {"type": "string", "description": "搜索关键词，1到128字"}},
                            "required": ["query"],
                        },
                    },
                }
            )
            tools.append(
                {
                    "type": "function",
                    "function": {
                        "name": "moegirl_lookup",
                        "description": "查询萌娘百科词条（ACG 角色设定、作品背景、剧情、术语与梗），比普通搜索更准。",
                        "parameters": {
                            "type": "object",
                            "properties": {"keyword": {"type": "string", "description": "词条名或关键词"}},
                            "required": ["keyword"],
                        },
                    },
                }
            )
        settings = self._settings()["tools"]
        if settings.get("pc_enabled"):
            tools.append(
                {
                    "type": "function",
                    "function": {
                        "name": "pc_shell",
                        "description": "在本机执行 PowerShell 命令（仅授权私聊/授权群可用）。",
                        "parameters": {
                            "type": "object",
                            "properties": {"command": {"type": "string", "description": "要执行的 PowerShell 命令"}},
                            "required": ["command"],
                        },
                    },
                }
            )
        if settings.get("opencode_enabled"):
            tools.append(
                {
                    "type": "function",
                    "function": {
                        "name": "opencode_task",
                        "description": "把复杂任务交给本机 OpenCode agent 执行（仅授权私聊/授权群可用）。",
                        "parameters": {
                            "type": "object",
                            "properties": {
                                "task": {"type": "string", "description": "交给 OpenCode 的任务"},
                                "workdir": {"type": "string", "description": "工作目录，可留空"},
                            },
                            "required": ["task"],
                        },
                    },
                }
            )
        return tools

    async def execute(self, name: str, args: dict, ctx: dict) -> str:
        try:
            if name == "get_time":
                return _now()
            if name == "memory_search":
                query = str(args.get("query") or "").strip()
                rows = self.db.list_memories(query)[:10] if query else self.db.list_memories()[:10]
                if not rows:
                    return "记忆库里没有找到相关内容。"
                return "\n".join(f"- {row['content']}" for row in rows)
            if name == "player_lookup":
                keyword = str(args.get("keyword") or "").strip()
                rows = self.db.list_players(keyword, limit=5) if keyword else self.db.list_players(limit=5)
                if not rows:
                    return "没有找到这个玩家。"
                lines = []
                for row in rows:
                    names = "/".join(row.get("names") or []) or row["qq"]
                    role = row.get("site_role") or ("店主" if row.get("is_owner") else "")
                    lines.append(f"- {names}（QQ {row['qq']}）{role}\n  {row.get('profile') or ''}\n  标签：{'、'.join(row.get('tags') or [])}")
                return "\n".join(lines)
            if name == "remember":
                if not self._is_admin(str(ctx.get("sender") or "")):
                    return "只有店主或管理员可以写长期记忆。"
                content = str(args.get("content") or "").strip()[:120]
                if not content:
                    return "内容为空。"
                self.db.add_memory(content, "group", f"tool:{ctx.get('sender')}")
                self.db.add_audit(str(ctx.get("umo") or ""), str(ctx.get("sender") or ""), "remember", content, "ok")
                return "已记入长期记忆。"
            if name == "web_search":
                if not self._search_enabled():
                    return "联网搜索已在控制台关闭。"
                return await self._web_search(str(args.get("query") or ""))
            if name == "moegirl_lookup":
                if not self._search_enabled():
                    return "萌娘百科查询已在控制台关闭。"
                return await self._moegirl_lookup(str(args.get("keyword") or ""))
            if name == "future_task":
                return await self._future_task(ctx, args)
            if name == "voice_say":
                return await self._voice_say(ctx, str(args.get("text") or ""))
            if name == "pc_shell":
                if not self._can_pc(ctx):
                    return "没有权限：本机命令只允许授权用户/授权群使用。"
                command = str(args.get("command") or "").strip()
                if not command:
                    return "命令为空。"
                return await self._shell(ctx, command)
            if name == "opencode_task":
                if not self._can_opencode(ctx):
                    return "没有权限：OpenCode 只允许授权用户/授权群使用。"
                task = str(args.get("task") or "").strip()
                if not task:
                    return "任务为空。"
                return await self._opencode(ctx, task, str(args.get("workdir") or ""))
            return f"未知工具：{name}"
        except Exception as exc:
            logger.exception("tool %s failed", name)
            return f"工具执行失败：{exc!r}"

    async def _shell(self, ctx: dict, command: str) -> str:
        started = time.time()
        try:
            proc = await asyncio.create_subprocess_exec(
                "powershell.exe",
                "-NoProfile",
                "-NonInteractive",
                "-Command",
                command,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )
            out, err = await asyncio.wait_for(proc.communicate(), timeout=90)
        except asyncio.TimeoutError:
            return "命令超时（90 秒）。"
        except Exception as exc:
            return f"命令启动失败：{exc!r}"
        text = (out or b"").decode("utf-8", "replace")
        err_text = (err or b"").decode("utf-8", "replace")
        result = (text + ("\n[stderr]\n" + err_text if err_text else "")).strip()
        result = result[:5000] or "（无输出）"
        self.db.add_audit(
            str(ctx.get("umo") or ""), str(ctx.get("sender") or ""), "pc_shell", command, f"exit={proc.returncode} {result[:600]}"
        )
        logger.info("pc_shell by %s: %s (%.1fs)", ctx.get("sender"), command[:120], time.time() - started)
        return result

    async def _opencode(self, ctx: dict, task: str, workdir: str) -> str:
        settings = self._settings()["tools"]
        exe = str(settings.get("opencode_exe") or "").strip()
        if not exe:
            exe = str(Path(os.environ.get("APPDATA", "")) / "npm" / "node_modules" / "opencode-ai" / "bin" / "opencode.exe")
        if not Path(exe).exists():
            return f"OpenCode 可执行文件不存在：{exe}"
        cwd = workdir or str(self.root / "data" / "opencode_workspace")
        Path(cwd).mkdir(parents=True, exist_ok=True)
        args = [exe, "run", "--auto", "--format", "default", "--dir", cwd, task[:4000]]
        started = time.time()
        try:
            proc = await asyncio.create_subprocess_exec(
                *args,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
                cwd=cwd,
            )
            out, err = await asyncio.wait_for(proc.communicate(), timeout=300)
        except asyncio.TimeoutError:
            return "OpenCode 执行超时（300 秒）。"
        except Exception as exc:
            return f"OpenCode 启动失败：{exc!r}"
        text = (out or b"").decode("utf-8", "replace").strip()
        err_text = (err or b"").decode("utf-8", "replace").strip()
        result = (text or err_text or "（无输出）")[:6000]
        self.db.add_audit(
            str(ctx.get("umo") or ""), str(ctx.get("sender") or ""), "opencode_task", task, f"exit={proc.returncode} {result[:600]}"
        )
        logger.info("opencode_task by %s: %s (%.1fs)", ctx.get("sender"), task[:100], time.time() - started)
        return result
