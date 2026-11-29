from __future__ import annotations

import asyncio
import logging
import math
import time
from datetime import datetime

from .whosin import WhosinService
from .whosin.botapi import WhosinError

logger = logging.getLogger("kanade.scheduler")


class WhosinScheduler:
    """Background presence/booking-aware duties for the whosin module."""

    def __init__(self, app):
        self.app = app
        self.db = app.state.db
        self.whosin = WhosinService(self.db)
        self._task: asyncio.Task | None = None
        self._stopping = False

    @property
    def config(self) -> dict:
        return self.db.get_settings().get("whosin", {})

    async def start(self) -> None:
        if self._task and not self._task.done():
            return
        self._stopping = False
        self._task = asyncio.create_task(self._presence_loop(), name="whosin-presence")
        logger.info("whosin scheduler started")

    async def stop(self) -> None:
        self._stopping = True
        if self._task:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
            self._task = None
        logger.info("whosin scheduler stopped")

    async def _presence_loop(self) -> None:
        await asyncio.sleep(12)
        while not self._stopping:
            cfg = self.config
            try:
                if cfg.get("presence_notify_enable"):
                    await self.tick_presence()
            except asyncio.CancelledError:
                raise
            except WhosinError as exc:
                logger.warning("presence tick failed: %s", exc)
            except Exception:
                logger.exception("presence tick failed")
            interval = max(15, min(3600, int(cfg.get("presence_check_interval_seconds") or 30)))
            await asyncio.sleep(interval)

    async def tick_presence(self) -> dict:
        cfg = self.config
        if not cfg.get("enabled", True):
            return {"skipped": "disabled"}
        client = getattr(self.app.state, "onebot", None)
        if client is None or not getattr(client, "connected", False):
            return {"skipped": "onebot-offline"}
        users = await self.whosin.present_users("")
        players = {u["key"]: u for u in users if u.get("role") == "player"}
        state = self.db.get_state("whosin:presence", {}) or {}
        previous = state.get("players") if isinstance(state.get("players"), dict) else None
        now = time.time()
        if previous is None:
            self.db.set_state("whosin:presence", {"saved_at": now, "players": players})
            logger.info("whosin presence baseline: %s players", len(players))
            return {"baseline": len(players), "entered": 0, "left": 0}

        entered = [u for key, u in players.items() if key not in previous]
        left = [u for key, u in previous.items() if key not in players]
        prefix = str(cfg.get("presence_prefix") or "【Kanade】")
        targets = [str(x) for x in (cfg.get("presence_targets") or []) if str(x).strip()]
        if not targets:
            targets = [f"napcat:GroupMessage:{g}" for g in (cfg.get("allowed_groups") or []) if str(g).strip()]

        gap = max(0, min(30, int(cfg.get("presence_min_gap_seconds") or 2)))
        sent = 0
        for user in entered[:20]:
            ok = await client.send_to_target(targets, f"{prefix}{user.get('name', '群友')}进店了")
            sent += 1 if ok else 0
            if gap:
                await asyncio.sleep(gap)
        for user in left[:20]:
            minutes = self._minutes(user.get("entered_ms") or 0)
            text = f"{prefix}{user.get('name', '群友')}离店了\n游玩{minutes}分钟\n扣费以站点实际结算为准"
            ok = await client.send_to_target(targets, text)
            sent += 1 if ok else 0
            if gap:
                await asyncio.sleep(gap)

        self.db.set_state("whosin:presence", {"saved_at": now, "players": players})
        if sent:
            logger.info("whosin presence broadcast: entered=%s left=%s sent=%s", len(entered), len(left), sent)
        return {"entered": len(entered), "left": len(left), "sent": sent}

    @staticmethod
    def _minutes(entered_ms: int) -> int:
        if not entered_ms:
            return 0
        return max(0, math.ceil((time.time() * 1000 - int(entered_ms)) / 60000))

    def snapshot(self) -> dict:
        state = self.db.get_state("whosin:presence", {}) or {}
        players = state.get("players") if isinstance(state.get("players"), dict) else {}
        return {
            "saved_at": state.get("saved_at"),
            "updated": datetime.fromtimestamp(state["saved_at"]).strftime("%Y-%m-%d %H:%M") if state.get("saved_at") else "",
            "players": list(players.values())[:50],
            "count": len(players),
        }
