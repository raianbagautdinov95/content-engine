from __future__ import annotations

import asyncio
import json
from typing import AsyncIterator, Protocol

import httpx


class LlmProvider(Protocol):
    name: str

    async def complete(self, system: str, user: str) -> str:
        ...

    def complete_stream(self, system: str, user: str) -> AsyncIterator[str]:
        ...


class FakeLlm:
    name: str = ""

    async def complete(self, system: str, user: str) -> str:
        await asyncio.sleep(0)
        return (
            f"[fake-llm reply]\n"
            f"system: {system[:80]}…\n"
            f"user: {user[:200]}"
        )

    async def complete_stream(self, system: str, user: str) -> AsyncIterator[str]:
        full = await self.complete(system, user)
        for i, word in enumerate(full.split(" ")):
            if i:
                yield " "
            yield word
            await asyncio.sleep(0)

    async def chat_stream(self, messages: list[dict]) -> AsyncIterator[str]:
        last = next(
            (m for m in reversed(messages) if m.get("role") == "user"),
            {"content": ""},
        )
        full = f"[fake-llm reply]\n{last.get('content', '')[:200]}"
        for i, word in enumerate(full.split(" ")):
            if i:
                yield " "
            yield word
            await asyncio.sleep(0)


class OpenAiLlm:
    def __init__(
        self,
        api_key: str,
        model: str = "gpt-4o-mini",
        endpoint: str = "https://api.openai.com/v1/chat/completions",
        http_client: httpx.AsyncClient | None = None,
        timeout: float = 60.0,
    ) -> None:
        if not api_key:
            raise ValueError("OpenAiLlm requires a non-empty api_key")
        self.api_key = api_key
        self.name = model
        self._endpoint = endpoint
        self._timeout = timeout
        self._http = http_client

    def _payload(self, system: str, user: str, *, stream: bool) -> dict:
        body: dict = {
            "model": self.name,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
        }
        if stream:
            body["stream"] = True
        return body

    @property
    def _headers(self) -> dict:
        return {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }

    def _check_status(self, code: int, body: str) -> None:
        if code == 401:
            raise PermissionError("OpenAI 401 — invalid LLM_API_KEY")
        if code == 429:
            raise RuntimeError("OpenAI 429 — rate limited")
        if code >= 500:
            raise RuntimeError(f"OpenAI {code} — upstream error")
        if code != 200:
            raise RuntimeError(f"OpenAI {code}: {body}")

    async def complete(self, system: str, user: str) -> str:
        if self._http is not None:
            res = await self._http.post(
                self._endpoint, json=self._payload(system, user, stream=False),
                headers=self._headers, timeout=self._timeout,
            )
        else:
            async with httpx.AsyncClient(timeout=self._timeout) as cli:
                res = await cli.post(
                    self._endpoint, json=self._payload(system, user, stream=False),
                    headers=self._headers,
                )
        self._check_status(res.status_code, res.text)

        data = res.json()
        choices = data.get("choices") or []
        if not choices:
            raise RuntimeError("OpenAI response has no choices")
        return choices[0]["message"]["content"]

    async def chat_stream(
        self, messages: list[dict],
    ) -> AsyncIterator[str]:
        body = {"model": self.name, "messages": messages, "stream": True}

        async def _stream(cli: httpx.AsyncClient) -> AsyncIterator[str]:
            async with cli.stream(
                "POST", self._endpoint, json=body,
                headers=self._headers, timeout=self._timeout,
            ) as res:
                if res.status_code != 200:
                    raw_body = await res.aread()
                    self._check_status(res.status_code, raw_body.decode("utf-8", "ignore"))
                async for raw in res.aiter_lines():
                    if not raw.startswith("data:"):
                        continue
                    payload = raw[5:].lstrip()
                    if not payload or payload == "[DONE]":
                        if payload == "[DONE]":
                            return
                        continue
                    try:
                        j = json.loads(payload)
                    except Exception:
                        continue
                    delta = (j.get("choices") or [{}])[0].get("delta") or {}
                    content = delta.get("content")
                    if isinstance(content, str) and content:
                        yield content

        if self._http is not None:
            async for chunk in _stream(self._http):
                yield chunk
        else:
            async with httpx.AsyncClient(timeout=self._timeout) as cli:
                async for chunk in _stream(cli):
                    yield chunk

    async def complete_stream(self, system: str, user: str) -> AsyncIterator[str]:
        async def _stream(cli: httpx.AsyncClient) -> AsyncIterator[str]:
            async with cli.stream(
                "POST", self._endpoint,
                json=self._payload(system, user, stream=True),
                headers=self._headers, timeout=self._timeout,
            ) as res:
                if res.status_code != 200:
                    body = await res.aread()
                    self._check_status(res.status_code, body.decode("utf-8", "ignore"))
                async for raw in res.aiter_lines():
                    if not raw.startswith("data:"):
                        continue
                    payload = raw[5:].lstrip()
                    if not payload or payload == "[DONE]":
                        if payload == "[DONE]":
                            return
                        continue
                    try:
                        j = json.loads(payload)
                    except Exception:
                        continue
                    delta = (j.get("choices") or [{}])[0].get("delta") or {}
                    content = delta.get("content")
                    if isinstance(content, str) and content:
                        yield content

        if self._http is not None:
            async for chunk in _stream(self._http):
                yield chunk
        else:
            async with httpx.AsyncClient(timeout=self._timeout) as cli:
                async for chunk in _stream(cli):
                    yield chunk


def build_default_llm() -> LlmProvider:
    from app.config import get_settings

    cfg = get_settings()
    if cfg.LLM_API_KEY:
        return OpenAiLlm(api_key=cfg.LLM_API_KEY, model=cfg.LLM_MODEL)
    return FakeLlm()
