from __future__ import annotations

import asyncio
import json
from urllib.parse import urlparse
from collections.abc import Callable, Mapping
from typing import Any

import aiohttp

from .client import extract_chat_content
from .config import _validate_endpoint
from .contracts import LLMContractError, LLMProfile


class LLMRequestError(RuntimeError):
    def __init__(self, message: str, code: str, *, retryable: bool = False):
        super().__init__(message)
        self.code = code
        self.retryable = retryable


async def post_chat(session, endpoint: str, payload: Mapping[str, Any], api_key: str = "", *, extra_headers=None):
    """One sanitized OpenAI-compatible transport for translation and vision."""
    headers = {"Content-Type": "application/json", "Accept": "application/json"}
    headers.update(extra_headers or {})
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"
    async with session.post(endpoint, json=dict(payload), headers=headers, allow_redirects=False) as response:
        if response.status in {401, 403}:
            raise LLMRequestError("LLM rejected the configured credentials", "llm_auth_failed")
        if response.status == 429 or response.status >= 500:
            raise LLMRequestError(f"LLM returned retryable HTTP {response.status}", "llm_request_failed", retryable=True)
        if response.status != 200:
            raise LLMRequestError(f"LLM returned HTTP {response.status}", "llm_request_failed")
        try:
            envelope = json.loads(await response.text())
        except (ValueError, aiohttp.ContentTypeError) as exc:
            raise LLMContractError("LLM response is not valid JSON") from exc
        if not isinstance(envelope, dict):
            raise LLMContractError("LLM response envelope must be an object")
        return envelope, extract_chat_content(envelope)


async def chat_completion(
    profile: LLMProfile,
    payload: Mapping[str, Any],
    *,
    session_factory: Callable[..., Any] = aiohttp.ClientSession,
    timeout_seconds: float = 180,
    retries: int = 1,
) -> tuple[dict[str, Any], str]:
    if not profile.is_remote and urlparse(profile.endpoint).hostname not in {"127.0.0.1", "::1", "localhost"}:
        raise LLMRequestError("Local inference requires a loopback endpoint", "llm_not_configured")
    if not profile.endpoint:
        raise LLMRequestError("profile endpoint is empty", "llm_not_configured")
    headers = {"Content-Type": "application/json", "Accept": "application/json"}
    if profile.api_key:
        headers["Authorization"] = f"Bearer {profile.api_key}"
    timeout = aiohttp.ClientTimeout(total=timeout_seconds)
    last_error: Exception | None = None
    for attempt in range(max(0, retries) + 1):
        try:
            async with session_factory(timeout=timeout, trust_env=profile.is_remote) as session:
                return await post_chat(session, profile.endpoint, payload, profile.api_key)
        except LLMRequestError as exc:
            last_error = exc
            if not exc.retryable or attempt >= retries:
                raise
        except (aiohttp.ClientError, asyncio.TimeoutError) as exc:
            last_error = exc
            if attempt >= retries:
                raise LLMRequestError("LLM endpoint is unreachable", "llm_unreachable", retryable=True) from exc
        await asyncio.sleep(min(2 ** attempt, 8))
    raise LLMRequestError(str(last_error or "LLM request failed"), "llm_request_failed", retryable=True)


_MODEL_URLS = {
    "OpenAI": "https://api.openai.com/v1/models",
    "Gemini": "https://generativelanguage.googleapis.com/v1beta/openai/models",
}


async def provider_models(provider: str, key: str, endpoint: str = "") -> list[str]:
    """Use the same endpoint policy as inference. Never follow redirects with a draft key."""
    url = _MODEL_URLS.get(provider)
    if provider in {"custom", "local"}:
        if len(endpoint) > 500 or any(c in endpoint for c in "\\?#") or any(c.isspace() for c in endpoint):
            return []
        try:
            _validate_endpoint(endpoint)
        except LLMContractError:
            return []
        if provider == "local" and urlparse(endpoint).hostname not in {"127.0.0.1", "localhost", "::1"}:
            return []
        if not endpoint.endswith("/chat/completions"):
            return []
        url = endpoint.removesuffix("/chat/completions") + "/models"
    if not url or (not key and provider != "local") or len(key) > 8192 or not key.isascii() or not key.isprintable():
        return []
    try:
        async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=8), trust_env=provider in _MODEL_URLS) as session:
            headers = {"Authorization": f"Bearer {key}"} if key else {}
            async with session.get(url, headers=headers, allow_redirects=False) as response:
                if response.status != 200:
                    return []
                payload = await response.json()
    except (asyncio.TimeoutError, aiohttp.ClientError, ValueError):
        return []
    rows = payload.get("data") if isinstance(payload, dict) else None
    if not isinstance(rows, list):
        return []
    ids = {}
    for row in rows:
        model = row.get("id") if isinstance(row, dict) else None
        if not isinstance(model, str) or not model.isprintable() or (key and key in model):
            continue
        model = model.strip().removeprefix("models/") if provider == "Gemini" else model.strip()
        if model and len(model) <= 256:
            ids[model] = None
    return list(ids)
