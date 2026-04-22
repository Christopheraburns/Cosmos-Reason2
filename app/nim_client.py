from __future__ import annotations

import asyncio
import base64
import json
import time
from dataclasses import dataclass
from typing import Any

import httpx


@dataclass
class NimConfig:
    base_url: str
    api_key: str | None
    model: str
    timeout_seconds: float
    max_retries: int
    video_part_type: str = "video_url"


class NimClient:
    def __init__(self, config: NimConfig) -> None:
        self._config = config

    async def healthcheck(self) -> tuple[bool, str]:
        url = f"{self._config.base_url.rstrip('/')}/v1/models"
        headers = self._auth_headers()
        try:
            async with httpx.AsyncClient(timeout=self._config.timeout_seconds) as client:
                response = await client.get(url, headers=headers)
            if response.is_success:
                return True, "NIM reachable"
            return False, f"NIM returned HTTP {response.status_code}"
        except Exception as exc:
            return False, f"NIM unreachable: {exc}"

    async def available_models(self) -> list[str]:
        url = f"{self._config.base_url.rstrip('/')}/v1/models"
        headers = self._auth_headers()
        async with httpx.AsyncClient(timeout=self._config.timeout_seconds) as client:
            response = await client.get(url, headers=headers)
        response.raise_for_status()
        data = response.json()
        models = data.get("data") if isinstance(data, dict) else []
        ids: list[str] = []
        if isinstance(models, list):
            for item in models:
                if isinstance(item, dict) and isinstance(item.get("id"), str):
                    ids.append(item["id"])
        return ids

    async def infer_with_video(
        self,
        video_bytes: bytes | None,
        video_mime: str | None,
        prompt: str,
        temperature: float,
        top_p: float,
        max_tokens: int,
    ) -> tuple[dict[str, Any], int]:
        payload = self._build_payload(
            video_bytes=video_bytes,
            video_mime=video_mime,
            prompt=prompt,
            temperature=temperature,
            top_p=top_p,
            max_tokens=max_tokens,
        )
        headers = {"Content-Type": "application/json", **self._auth_headers()}
        url = f"{self._config.base_url.rstrip('/')}/v1/chat/completions"
        started = time.perf_counter()
        last_error: Exception | None = None

        for attempt in range(self._config.max_retries + 1):
            try:
                async with httpx.AsyncClient(timeout=self._config.timeout_seconds) as client:
                    response = await client.post(url, headers=headers, json=payload)
                response.raise_for_status()
                latency_ms = int((time.perf_counter() - started) * 1000)
                return response.json(), latency_ms
            except httpx.HTTPStatusError as exc:
                detail = exc.response.text
                if exc.response.status_code == 404 and "model" in detail.lower():
                    available = []
                    try:
                        available = await self.available_models()
                    except Exception:
                        available = []
                    suffix = f" Available models: {', '.join(available)}." if available else ""
                    raise RuntimeError(
                        f"Configured model '{self._config.model}' was not found on NIM.{suffix}"
                    ) from exc
                try:
                    parsed = exc.response.json()
                    detail = json.dumps(parsed, ensure_ascii=True)
                except Exception:
                    detail = exc.response.text
                raise RuntimeError(
                    f"NIM returned HTTP {exc.response.status_code}: {detail[:1000]}"
                ) from exc
            except Exception as exc:
                last_error = exc
                if attempt >= self._config.max_retries:
                    break
                await asyncio.sleep(min(2**attempt, 5))

        raise RuntimeError(f"NIM inference failed after retries: {last_error}") from last_error

    @staticmethod
    def extract_output_text(raw: dict[str, Any]) -> str:
        choices = raw.get("choices") or []
        if choices:
            first = choices[0]
            message = first.get("message") or {}
            content = message.get("content")
            if isinstance(content, str):
                return content
            if isinstance(content, list):
                parts: list[str] = []
                for item in content:
                    if isinstance(item, dict) and isinstance(item.get("text"), str):
                        parts.append(item["text"])
                if parts:
                    return "\n".join(parts)
        if isinstance(raw.get("output_text"), str):
            return raw["output_text"]
        return ""

    def _auth_headers(self) -> dict[str, str]:
        if self._config.api_key:
            return {"Authorization": f"Bearer {self._config.api_key}"}
        return {}

    def _build_payload(
        self,
        video_bytes: bytes | None,
        video_mime: str | None,
        prompt: str,
        temperature: float,
        top_p: float,
        max_tokens: int,
    ) -> dict[str, Any]:
        content: list[dict[str, Any]] = [{"type": "text", "text": prompt}]
        if video_bytes is not None and video_mime is not None:
            b64 = base64.b64encode(video_bytes).decode("ascii")
            data_url = f"data:{video_mime};base64,{b64}"
            content.append(
                {
                    "type": self._config.video_part_type,
                    "video_url": {"url": data_url},
                }
            )

        return {
            "model": self._config.model,
            "messages": [{"role": "user", "content": content}],
            "temperature": temperature,
            "top_p": top_p,
            "max_tokens": max_tokens,
        }
