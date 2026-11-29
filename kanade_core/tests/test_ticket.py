from __future__ import annotations

import asyncio
import tempfile
import unittest
from pathlib import Path

from app.commands import CommandRegistry
from app.db import Database
from app.ticket import TicketService, parse_day, summarize

GROUP = "200000002"


class FakeOneBot:
    connected = True

    def __init__(self):
        self.sent: list[tuple[list[str], str]] = []

    async def send_to_target(self, targets, text):
        self.sent.append((list(targets), text))
        return True


class TicketTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db = Database(Path(self.tmp.name) / "t.db")
        self.db.init()
        self.db.patch_settings({"ticket": {"target_groups": [GROUP]}})
        self.tickets = TicketService(self.db)
        self.registry = CommandRegistry(self.db, tickets=self.tickets)
        self.bot = FakeOneBot()

    def tearDown(self):
        self.db.close()
        self.tmp.cleanup()

    def evt(self, text, sender="20001", group=GROUP):
        return {
            "type": "group",
            "group_id": group,
            "sender_id": sender,
            "sender_name": f"u{sender}",
            "sender_role": "",
            "text": text,
        }

    def test_summary_truncates(self):
        self.assertEqual(summarize("  a \n b  "), "a b")
        self.assertTrue(summarize("x" * 200).endswith("…"))
        self.assertEqual(len(summarize("x" * 200)), 81)

    def test_parse_day(self):
        self.assertEqual(parse_day("工单删 2026-11-14"), "2026-11-14")
        self.assertEqual(parse_day("工单删 2026/1/5"), "2026-01-05")
        self.assertIsNone(parse_day("工单删"))

    def test_submit_only_in_target_group(self):
        ok = asyncio.run(self.registry.dispatch(self.evt("工单 机台A漏电"), self.bot))
        self.assertIn("工单 #1", ok.text)
        self.assertEqual(len(self.db.list_tickets()), 1)
        other = asyncio.run(self.registry.dispatch(self.evt("工单 别的群", group="999"), self.bot))
        self.assertIn("策划群", other.text)
        self.assertEqual(len(self.db.list_tickets()), 1)

    def test_ack_flow_archives_and_clears(self):
        asyncio.run(self.registry.dispatch(self.evt("工单 机台A漏电"), self.bot))
        asyncio.run(self.tickets.send_digest(self.bot, "2026-11-14"))
        self.assertTrue(self.bot.sent[0][0][0].endswith(GROUP))
        self.assertTrue(self.tickets.wants_ack(GROUP, "收到"))
        self.assertTrue(self.tickets.wants_ack(GROUP, "收到，这就去"))
        self.assertFalse(self.tickets.wants_ack(GROUP, "收到谢谢谢谢谢谢谢"))
        self.assertFalse(self.tickets.wants_ack("999", "收到"))
        self.assertTrue(asyncio.run(self.tickets.on_ack(GROUP, "20002", "u20002", self.bot)))
        self.assertEqual(self.db.list_tickets("2026-11-14"), [])
        self.assertEqual(self.db.get_digest("2026-11-14")["status"], "acked")
        self.assertFalse(self.tickets.wants_ack(GROUP, "收到"))

    def test_delete_command(self):
        asyncio.run(self.registry.dispatch(self.evt("工单 机台A漏电"), self.bot))
        empty = asyncio.run(self.registry.dispatch(self.evt("工单删"), self.bot))
        self.assertIn("要删哪一天", empty.text)
        gone = asyncio.run(self.registry.dispatch(self.evt("工单删 1999-01-01"), self.bot))
        self.assertIn("没有工单记录", gone.text)
        today = self.db.ticket_days()[0]["day"]
        asyncio.run(self.tickets.send_digest(self.bot, today))
        out = asyncio.run(self.registry.dispatch(self.evt(f"工单删 {today}"), self.bot))
        self.assertIn("已经删掉", out.text)
        self.assertEqual(self.db.list_tickets(today), [])
        self.assertIsNone(self.db.get_digest(today))

    def test_digest_reminds_only_once_per_day(self):
        from datetime import datetime, timedelta

        yesterday = (datetime.now() - timedelta(days=1)).strftime("%Y-%m-%d")
        self.db.add_ticket("20001", "u20001", GROUP, "old", "old", yesterday)
        self.assertTrue(asyncio.run(self.tickets.send_digest(self.bot, yesterday, 1)))
        sent_before = len(self.bot.sent)
        state = asyncio.run(self.tickets.tick(self.bot))
        self.assertEqual(sent_before, len(self.bot.sent))
        self.assertEqual(state.get("sent"), [])


if __name__ == "__main__":
    unittest.main()
