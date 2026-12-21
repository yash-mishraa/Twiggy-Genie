import asyncio
import logging
import random
from collections.abc import AsyncIterator
from typing import Any, Protocol

from openai import (
    APIConnectionError,
    APIError,
    APITimeoutError,
    AsyncOpenAI,
    InternalServerError,
    OpenAIError,
    RateLimitError,
)

from app.agent.schemas import LLMStreamChunk, LLMToolCall
from app.core.config import settings


class LLMConfigurationError(RuntimeError):
    """Raised when LLM provider credentials or configuration are missing."""


class LLMProviderError(RuntimeError):
    """Raised when the upstream LLM provider fails or times out."""


class _EmptyLLMResponseError(RuntimeError):
    """Internal sentinel for transient empty streams that should be retried."""


class LLMProvider(Protocol):
    """Provider-independent interface for streaming tool-capable chat completions."""

    def stream_chat(
        self,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]],
    ) -> AsyncIterator[LLMStreamChunk]: ...


class OpenAICompatibleProvider:
    """OpenAI-compatible streaming provider with bounded retries before stream output."""

    def __init__(
        self,
        *,
        api_key: str | None = None,
        base_url: str | None = None,
        model: str | None = None,
        timeout_seconds: float | None = None,
        max_retries: int = 2,
        base_backoff_seconds: float = 0.25,
    ) -> None:
        self.api_key = (api_key if api_key is not None else settings.llm_api_key).strip()
        self.base_url = (base_url if base_url is not None else settings.llm_base_url).strip()
        self.model = (model if model is not None else settings.llm_model).strip()
        self.timeout_seconds = (
            timeout_seconds if timeout_seconds is not None else settings.llm_timeout_seconds
        )
        self.max_retries = max_retries
        self.base_backoff_seconds = base_backoff_seconds

    async def stream_chat(
        self,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]],
    ) -> AsyncIterator[LLMStreamChunk]:
        if not self.api_key:
            raise LLMConfigurationError(
                "LLM_API_KEY is not configured. Set LLM_API_KEY in your environment "
                "to chat with Genie."
            )

        client = AsyncOpenAI(
            api_key=self.api_key,
            base_url=self.base_url or None,
            timeout=self.timeout_seconds,
            max_retries=0,
        )
        try:
            for attempt in range(self.max_retries + 1):
                emitted_any = False
                tool_acc: dict[int, dict[str, str]] = {}
                finish_reason: str | None = None
                try:
                    create_kwargs: dict[str, Any] = {
                        "model": self.model,
                        "messages": messages,
                        "max_tokens": 1024,
                        "stream": True,
                    }
                    if tools:
                        create_kwargs["tools"] = tools
                        create_kwargs["tool_choice"] = "auto"
                    stream = await client.chat.completions.create(**create_kwargs)
                    async for chunk in stream:
                        if not chunk.choices:
                            continue
                        choice = chunk.choices[0]
                        if choice.finish_reason:
                            finish_reason = choice.finish_reason
                        delta = choice.delta
                        if delta is None:
                            continue
                        if delta.content:
                            emitted_any = True
                            yield LLMStreamChunk(text_delta=delta.content)
                        if delta.tool_calls:
                            emitted_any = True
                            for tc in delta.tool_calls:
                                entry = tool_acc.setdefault(
                                    tc.index, {"id": "", "name": "", "arguments": ""}
                                )
                                if tc.id:
                                    entry["id"] = tc.id
                                if tc.function:
                                    if tc.function.name:
                                        entry["name"] += tc.function.name
                                    if tc.function.arguments:
                                        entry["arguments"] += tc.function.arguments

                    final_calls = [
                        LLMToolCall(
                            id=entry["id"] or f"call_{idx}",
                            name=entry["name"],
                            arguments=entry["arguments"] or "{}",
                        )
                        for idx, entry in sorted(tool_acc.items())
                        if entry["name"]
                    ]
                    if not emitted_any and not final_calls:
                        raise _EmptyLLMResponseError("LLM provider returned an empty response")
                    yield LLMStreamChunk(tool_calls=final_calls, finish_reason=finish_reason)
                    return
                except (
                    APIError,
                    APITimeoutError,
                    APIConnectionError,
                    RateLimitError,
                    InternalServerError,
                    _EmptyLLMResponseError,
                ) as exc:
                    logging.getLogger("twiggy.agent").warning(
                        "LLM stream attempt %s/%s failed (%s): %s",
                        attempt + 1,
                        self.max_retries + 1,
                        type(exc).__name__,
                        str(exc)[:200],
                    )
                    if not emitted_any and attempt >= self.max_retries:
                        # Final fallback to non-streaming for providers with empty SSE quirks.
                        fallback_kwargs = {**create_kwargs, "stream": False}
                        try:
                            comp = await client.chat.completions.create(**fallback_kwargs)
                            if comp.choices:
                                msg_obj = comp.choices[0].message
                                fb_calls = [
                                    LLMToolCall(
                                        id=tc.id or f"call_{i}",
                                        name=tc.function.name,
                                        arguments=tc.function.arguments or "{}",
                                    )
                                    for i, tc in enumerate(msg_obj.tool_calls or [])
                                    if tc.function and tc.function.name
                                ]
                                if msg_obj.content:
                                    yield LLMStreamChunk(text_delta=msg_obj.content)
                                if msg_obj.content or fb_calls:
                                    yield LLMStreamChunk(
                                        tool_calls=fb_calls,
                                        finish_reason=comp.choices[0].finish_reason,
                                    )
                                    return
                        except OpenAIError:
                            pass
                    if emitted_any or attempt >= self.max_retries:
                        msg = (
                            "LLM provider returned an empty response; please retry."
                            if isinstance(exc, _EmptyLLMResponseError)
                            else "LLM provider is temporarily unavailable; please retry."
                        )
                        raise LLMProviderError(msg) from exc
                    jitter = random.uniform(0.0, self.base_backoff_seconds * 0.5)
                    await asyncio.sleep(self.base_backoff_seconds * (2**attempt) + jitter)
                except OpenAIError as exc:
                    logging.getLogger("twiggy.agent").warning(
                        "LLM OpenAIError (%s): %s", type(exc).__name__, str(exc)[:200]
                    )
                    raise LLMProviderError("LLM provider returned an error") from exc
        finally:
            await client.close()
