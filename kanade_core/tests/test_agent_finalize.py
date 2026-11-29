import unittest
from app.agent import BotAgent


class FakeDB:
    def __init__(self):
        self.saved = []
        self.audit = []

    def get_settings(self):
        return {
            "bot": {
                "context_messages": 10,
                "memory_max_chars": 3000,
                "name": "小奏",
                "reply_prefix": "",
                "max_reply_chars": 1200,
            },
            "persona": {"system_prompt": "测试人格"},
            "tools": {"vision_enabled": False},
        }

    def get_messages(self, *args, **kwargs):
        return []

    def list_memories(self):
        return []

    def get_player(self, *args, **kwargs):
        return None

    def add_message(self, *args):
        self.saved.append(args)

    def add_audit(self, *args):
        self.audit.append(args)


class FakeProviders:
    def __init__(self, stop_after=12):
        self.tool_calls = 0
        self.final_calls = 0
        self.stop_after = stop_after

    async def chat(self, messages, tools=None, provider_id="", timeout=None):
        if tools:
            self.tool_calls += 1
            if self.tool_calls >= self.stop_after:
                return {"choices": [{"message": {"role": "assistant", "content": "工具结果已汇总。"}}]}
            return {
                "choices": [
                    {
                        "message": {
                            "role": "assistant",
                            "content": "",
                            "tool_calls": [
                                {
                                    "id": f"call-{self.tool_calls}",
                                    "type": "function",
                                    "function": {"name": "noop", "arguments": "{}"},
                                }
                            ],
                        }
                    }
                ]
            }
        self.final_calls += 1
        return {"choices": [{"message": {"role": "assistant", "content": "工具结果已汇总。"}}]}


class FakeToolbox:
    def schemas(self):
        return [
            {
                "type": "function",
                "function": {
                    "name": "noop",
                    "description": "测试工具",
                    "parameters": {"type": "object", "properties": {}},
                },
            }
        ]

    async def execute(self, name, args, ctx):
        return "ok"


class FakeOneBot:
    def __init__(self):
        self.text = ""

    async def send_text(self, evt, text):
        self.text = text


class AgentFinalizeTest(unittest.IsolatedAsyncioTestCase):
    async def test_tool_loop_gets_final_text(self):
        db = FakeDB()
        providers = FakeProviders(stop_after=12)
        onebot = FakeOneBot()
        agent = BotAgent(db, providers, FakeToolbox())
        evt = {
            "umo": "napcat:private:test",
            "platform": "napcat",
            "type": "private",
            "sender_id": "100000002",
            "sender_name": "测试",
            "group_id": "",
            "text": "检查一下项目",
            "images": [],
        }
        await agent.respond(evt, onebot)
        self.assertEqual(providers.tool_calls, 12)
        self.assertEqual(providers.final_calls, 0)
        self.assertEqual(onebot.text, "工具结果已汇总。")
        self.assertNotEqual(onebot.text, "……")

    async def test_empty_final_gets_non_ellipsis_fallback(self):
        class EmptyProviders(FakeProviders):
            async def chat(self, messages, tools=None, provider_id="", timeout=None):
                if tools:
                    self.tool_calls += 1
                    if self.tool_calls >= self.stop_after:
                        return {"choices": [{"message": {"role": "assistant", "content": "……"}}]}
                    return {
                        "choices": [
                            {
                                "message": {
                                    "role": "assistant",
                                    "content": "",
                                    "tool_calls": [
                                        {
                                            "id": f"call-{self.tool_calls}",
                                            "type": "function",
                                            "function": {"name": "noop", "arguments": "{}"},
                                        }
                                    ],
                                }
                            }
                        ]
                    }
                self.final_calls += 1
                return {"choices": [{"message": {"role": "assistant", "content": "……"}}]}

        db = FakeDB()
        providers = EmptyProviders(stop_after=3)
        onebot = FakeOneBot()
        agent = BotAgent(db, providers, FakeToolbox())
        evt = {
            "umo": "napcat:private:test2",
            "platform": "napcat",
            "type": "private",
            "sender_id": "100000002",
            "sender_name": "测试",
            "group_id": "",
            "text": "再检查一下",
            "images": [],
        }
        await agent.respond(evt, onebot)
        self.assertNotEqual(onebot.text, "……")
        self.assertIn("工具调用", onebot.text)


if __name__ == "__main__":
    unittest.main()