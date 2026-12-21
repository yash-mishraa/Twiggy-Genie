from collections.abc import AsyncIterator
from typing import Any, Protocol

from openai import APITimeoutError, AsyncOpenAI, OpenAIError

from app.agent.schemas import LLMStreamChunk, LLMToolCall
from app.core.config import settings


class LLMConfigurationError(RuntimeError):
    """Raised when LLM provider credentials or configuration are missing."""


class LLMProviderError(RuntimeError):
    """Raised when the upstream LLM provider fails or times out."""


class LLMProvider(Protocol):
    """Provider-independent interface for streaming tool-capable chat completions."""

    def stream_chat(
        self,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]],
    ) -> AsyncIterator[LLMStreamChunk]: ...


class OpenAICompatibleProvider:
    """OpenAI-compatible streaming provider (OpenRouter, Groq, Gemini, OpenAI)."""

    def __init__(
        self,
        *,
        api_key: str | None = None,
        base_url: str | None = None,
        model: str | None = None,
        timeout_seconds: float | None = None,
    ) -> None:
        self.api_key = (api_key if api_key is not None else settings.llm_api_key).strip()
        self.base_url = (base_url if base_url is not None else settings.llm_base_url).strip()
        self.model = (model if model is not None else settings.llm_model).strip()
        self.timeout_seconds = (
            timeout_seconds if timeout_seconds is not None else settings.llm_timeout_seconds
        )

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
        )
        tool_acc: dict[int, dict[str, str]] = {}
        finish_reason: str | None = None

        try:
            stream = await client.chat.completions.create(  # type: ignore[call-overload]
                model=self.model,
                messages=messages,
                tools=tools,
                tool_choice="auto",
                stream=True,
            )
            async for chunk in stream:
                if not chunk.choices:
                    continue
                choice = chunk.choices[0]
                if choice.finish_reason:
                    finish_reason = choice.finish_reason
                delta = choice.delta
                if delta.content:
                    yield LLMStreamChunk(text_delta=delta.content)
                if delta.tool_calls:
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
        except APITimeoutError as exc:
            raise LLMProviderError("LLM provider request timed out") from exc
        except OpenAIError as exc:
            raise LLMProviderError("LLM provider returned an error") from exc
        finally:
            await client.close()

        final_calls = [
            LLMToolCall(
                id=entry["id"] or f"call_{idx}",
                name=entry["name"],
                arguments=entry["arguments"] or "{}",
            )
            for idx, entry in sorted(tool_acc.items())
            if entry["name"]
        ]
        yield LLMStreamChunk(tool_calls=final_calls, finish_reason=finish_reason)
