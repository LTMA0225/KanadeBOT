from __future__ import annotations

import asyncio
import json
import logging
import time
from typing import Any

import aiohttp

logger = logging.getLogger("kanade.provider")


class ProviderError(RuntimeError):
    pass


class ProviderService:
    def __init__(self, db):
        self.db = db

    def provider_list(self) -> list[dict]:
        return [p for p in self.db.list_providers() if p.get("enabled")]

    def default_provider(self) -> dict | None:
        return self.db.get_default_provider()

    def _ordered(self, preferred: str = "") -> list[dict]:
        providers = self.provider_list()
        if not providers:
            return []
        if preferred:
            for p in providers:
                if p["id"] == preferred:
                    return [p] + [x for x in providers if x["id"] != preferred]
        default = self.default_provider()
        if default:
            return [default] + [p for p in providers if p["id"] != default["id"]]
        return providers

    async def chat(
        self,
        messages: list[dict],
        tools: list[dict] | None = None,
        provider_id: str = "",
        timeout: int | None = None,
    ) -> dict:
        providers = self._ordered(provider_id)
        if not providers:
            raise ProviderError("没有启用的模型源，请先在控制台「模型源」里添加")
        errors = []
        for provider in providers:
            try:
                return await self._one(provider, messages, tools, timeout)
            except Exception as exc:
                logger.warning("provider %s failed: %s", provider.get("id"), exc)
                errors.append(f"{provider.get('id')}: {exc}")
        raise ProviderError("所有模型源都失败了：" + " | ".join(errors))

    async def _one(
        self,
        provider: dict,
        messages: list[dict],
        tools: list[dict] | None,
        timeout: int | None,
    ) -> dict:
        base = str(provider.get("base_url") or "").rstrip("/")
        model = str(provider.get("model") or "")
        key = str(provider.get("api_key") or "")
        if not base or not model:
            raise ProviderError("base_url/model 未配置")
        url = base + "/chat/completions"
        headers = {"Content-Type": "application/json", "Authorization": f"Bearer {key}"}
        headers.update(provider.get("headers") or {})
        payload: dict[str, Any] = {"model": model, "messages": messages, "stream": False}
        if tools:
            payload["tools"] = tools
            payload["tool_choice"] = "auto"
        extra = provider.get("extra_body") or {}
        for k, v in extra.items():
            payload.setdefault(k, v)
        total_timeout = int(timeout or 120)
        client_timeout = aiohttp.ClientTimeout(total=total_timeout)
        last_exc: Exception | None = None
        for attempt in range(2):
            try:
                async with aiohttp.ClientSession(timeout=client_timeout) as session:
                    async with session.post(url, headers=headers, json=payload) as resp:
                        text = await resp.text()
                        if resp.status != 200:
                            raise ProviderError(f"HTTP {resp.status}: {text[:600]}")
                        try:
                            return json.loads(text)
                        except json.JSONDecodeError as exc:
                            raise ProviderError(f"invalid JSON: {exc}") from exc
            except ProviderError:
                raise
            except Exception as exc:
                last_exc = exc
                if attempt == 0:
                    await asyncio.sleep(1.0)
                    continue
                raise ProviderError(str(exc)) from exc
        raise ProviderError(str(last_exc or "unknown error"))

    async def test(self, provider_id: str = "") -> dict:
        started = time.time()
        result = await self.chat(
            [
                {"role": "system", "content": "你是一个用于连通性测试的助手，只回复一句简短中文。"},
                {"role": "user", "content": "请回复：模型连接成功。"},
            ],
            provider_id=provider_id,
            timeout=60,
        )
        text = extract_text(result)
        return {"reply": text[:300], "latency_ms": int((time.time() - started) * 1000)}


def extract_text(response: dict) -> str:
    try:
        message = response["choices"][0]["message"]
    except (KeyError, IndexError, TypeError) as exc:
        raise ProviderError(f"模型返回格式异常：{response}") from exc
    content = message.get("content")
    if isinstance(content, str):
        return content.strip()
    if isinstance(content, list):
        parts = []
        for item in content:
            if isinstance(item, dict) and item.get("type") == "text":
                parts.append(str(item.get("text") or ""))
        return "".join(parts).strip()
    return ""
