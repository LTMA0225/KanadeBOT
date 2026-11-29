from __future__ import annotations

import asyncio
import tempfile
import time
import unittest
from pathlib import Path

from app.commands import CommandRegistry
from app.db import Database
from app.whosin.booking import active_bookings, parse_booking
from app.whosin.botapi import parse_present_users
from app.whosin.render import render_present_card
from app.whosin.service import mask_config


class CoreTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db = Database(Path(self.tmp.name) / "test.db")
        self.db.init()
        self.registry = CommandRegistry(self.db)

    def tearDown(self):
        self.db.close()
        self.tmp.cleanup()

    def evt(self, text: str, role: str = "admin") -> dict:
        return {
            "type": "group",
            "group_id": "200000001",
            "sender_id": "100000002",
            "sender_name": "tester",
            "sender_role": role,
            "text": text,
        }

    def test_booking_parser_and_window(self):
        booking, err = parse_booking("包场 舞萌 10日14时~16时", now_ms=int(time.time() * 1000))
        self.assertIsNone(err)
        self.assertEqual(booking["machine"], "舞萌")
        self.assertEqual(booking["end_ms"] - booking["start_ms"], 2 * 3600000)
        self.assertEqual(len(active_bookings([{**booking, "id": 1}], now_ms=booking["start_ms"] + 1)), 1)

    def test_extended_player_roundtrip(self):
        self.db.upsert_player(
            "10001",
            {
                "names": ["测试"],
                "profile": "档案",
                "tags": ["tag"],
                "notes": ["note"],
                "active_hours": ["21", "22"],
                "count": 42,
                "group_role": "admin",
                "site_nick": "昵称",
                "last_seen": "2026-11-13 10:00",
                "source": "unit",
            },
        )
        item = self.db.get_player("10001")
        self.assertEqual(item["count"], 42)
        self.assertEqual(item["active_hours"], ["21", "22"])
        self.assertEqual(item["site_nick"], "昵称")

    def test_points_and_booking_commands(self):
        r = asyncio.run(self.registry.dispatch(self.evt("bz 10001 5")))
        self.assertIn("增加 5 点", r.text)
        self.assertEqual(self.db.get_points("10001"), 5)
        r = asyncio.run(self.registry.dispatch(self.evt("包场 舞萌 10日14时~16时")))
        self.assertIn("已登记", r.text)
        self.assertEqual(len(self.db.list_bookings()), 1)

    def test_non_admin_booking_denied(self):
        r = asyncio.run(self.registry.dispatch(self.evt("包场 舞萌 10日14时~16时", role="member")))
        self.assertIn("管理员", r.text)
        self.assertEqual(self.db.list_bookings(), [])

    def test_parse_present_and_mask(self):
        users = parse_present_users(
            [{"id": 1, "nickname": "甲", "role": "CUSTOMER", "enteredAt": "2026-11-13T10:00:00Z"}]
        )
        self.assertEqual(users[0]["role"], "player")
        safe = mask_config({"bot_api_key": "secret", "target_urls": ["https://x"]})
        self.assertNotIn("bot_api_key", safe)
        self.assertTrue(safe["bot_api_key_set"])

    def test_render_card(self):
        out = Path(self.tmp.name) / "card.png"
        render_present_card(
            [{"name": "甲", "role": "player", "entered_ms": int(time.time() * 1000) - 60000}],
            out,
            "【Kanade】",
        )
        self.assertTrue(out.exists())
        self.assertGreater(out.stat().st_size, 10000)


if __name__ == "__main__":
    unittest.main()
