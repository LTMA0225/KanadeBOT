from __future__ import annotations

import asyncio
import tempfile
import time
import unittest
from datetime import datetime
from pathlib import Path

from app.db import Database
from app.tasks import TaskScheduler, next_cron_time, parse_cron
from app.tools import ToolBox
from app.tts import TTSService


class FakeState:
    def __init__(self, db, onebot, agent):
        self.db = db
        self.onebot = onebot
        self.agent = agent


class FakeApp:
    def __init__(self, db, onebot, agent):
        self.state = FakeState(db, onebot, agent)


class FakeOneBot:
    connected = True

    def __init__(self):
        self.sent = []

    async def send_to_target(self, targets, text):
        self.sent.append((tuple(targets), text))
        return True


class FakeAgent:
    def __init__(self):
        self.events = []

    async def respond(self, evt, onebot):
        self.events.append(evt)


class CronTests(unittest.TestCase):
    def test_parse_basic(self):
        cron = parse_cron("*/30 9-18 * * mon-fri")
        self.assertEqual(cron["minute"], {0, 30})
        self.assertEqual(cron["hour"], set(range(9, 19)))
        self.assertEqual(cron["dow"], {1, 2, 3, 4, 5})

    def test_next_run(self):
        base = datetime(2026, 11, 13, 11, 59)
        self.assertEqual(next_cron_time("0 12 * * *", base), datetime(2026, 11, 13, 12, 0))
        self.assertEqual(next_cron_time("0 8 * * *", base), datetime(2026, 11, 14, 8, 0))

    def test_bad(self):
        self.assertIsNone(parse_cron("0 8 * *"))
        self.assertIsNone(next_cron_time("nope"))


class TaskSchedulerTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db = Database(Path(self.tmp.name) / "tasks.db")
        self.db.init()
        self.onebot = FakeOneBot()
        self.agent = FakeAgent()
        self.app = FakeApp(self.db, self.onebot, self.agent)
        self.scheduler = TaskScheduler(self.app)

    def tearDown(self):
        self.db.close()
        self.tmp.cleanup()

    def test_once_task_runs_once(self):
        task_id = self.db.add_task(
            kind="once", run_at="2020-01-01T00:00:00", note="打个招呼",
            target="napcat:GroupMessage:200000001", created_by="1",
        )
        result = asyncio.run(self.scheduler.tick())
        self.assertEqual(len(result["ran"]), 1)
        self.assertEqual(len(self.agent.events), 1)
        evt = self.agent.events[0]
        self.assertEqual(evt["group_id"], "200000001")
        self.assertIn("打个招呼", evt["text"])
        self.assertEqual(self.db.get_task(task_id)["enabled"], 0)
        again = asyncio.run(self.scheduler.tick())
        self.assertEqual(again["ran"], [])

    def test_cron_task_fires_and_reschedules(self):
        task_id = self.db.add_task(
            kind="cron", cron="* * * * *", note="整点提醒",
            target="napcat:GroupMessage:200000002", created_by="1",
        )
        self.scheduler._next_cache[task_id] = time.time() - 1
        asyncio.run(self.scheduler.tick())
        self.assertEqual(len(self.agent.events), 1)
        self.assertGreater(self.scheduler._next_cache[task_id], time.time())

    def test_offline_bot_skips(self):
        self.onebot.connected = False
        self.db.add_task(kind="once", run_at="2020-01-01T00:00:00", note="x",
                         target="napcat:GroupMessage:1", created_by="1")
        asyncio.run(self.scheduler.tick())
        self.assertEqual(self.agent.events, [])


class TTSTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db = Database(Path(self.tmp.name) / "tts.db")
        self.db.init()
        self.service = TTSService(self.db, Path(self.tmp.name))

    def tearDown(self):
        self.db.close()
        self.tmp.cleanup()

    def test_disabled_by_default(self):
        self.assertFalse(self.service.enabled())
        self.assertFalse(self.service.allowed({"sender": "1", "group_id": "2"}))

    def test_group_allowlist(self):
        self.db.patch_settings({"tts": {"enabled": True, "groups": ["200000001"]}})
        self.assertTrue(self.service.allowed({"sender": "1", "group_id": "200000001"}))
        self.assertFalse(self.service.allowed({"sender": "1", "group_id": "999"}))
        self.assertFalse(self.service.allowed({"sender": "1", "private": True, "group_id": ""}))

    def test_clean_trims(self):
        self.db.patch_settings({"tts": {"enabled": True, "max_chars": 5}})
        self.assertEqual(self.service.clean(" こんにちは せかい "), "こんにちは")


class FutureTaskToolTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db = Database(Path(self.tmp.name) / "tool.db")
        self.db.init()
        self.db.patch_settings({"bot": {"owner_qq": "100000003", "ops": []}})
        self.toolbox = ToolBox(self.db, Path(self.tmp.name))

    def tearDown(self):
        self.db.close()
        self.tmp.cleanup()

    def test_create_and_list(self):
        ctx = {"sender": "100000003", "umo": "napcat:GroupMessage:1"}
        out = asyncio.run(self.toolbox._future_task(ctx, {"action": "create", "cron": "0 8 * * *", "note": "早安"}))
        self.assertIn("任务", out)
        tasks = self.db.list_tasks()
        self.assertEqual(len(tasks), 1)
        self.assertEqual(tasks[0]["target"], "napcat:GroupMessage:1")
        text = asyncio.run(self.toolbox._future_task(ctx, {"action": "list"}))
        self.assertIn("早安", text)

    def test_rejects_normal_member(self):
        out = asyncio.run(self.toolbox._future_task({"sender": "123", "umo": "x"}, {"action": "list"}))
        self.assertIn("店主", out)

    def test_bad_schedule(self):
        ctx = {"sender": "100000003", "umo": "napcat:GroupMessage:1"}
        out = asyncio.run(self.toolbox._future_task(ctx, {"action": "create", "cron": "oops", "note": "x"}))
        self.assertIn("cron", out)
