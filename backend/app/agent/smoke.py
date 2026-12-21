"""Minimal non-commerce LLM provider smoke test (never prints credentials)."""

import asyncio
import sys
import time

from app.agent.provider import LLMConfigurationError, LLMProviderError, OpenAICompatibleProvider
from app.core.config import settings


async def run_smoke_test() -> int:
    provider = OpenAICompatibleProvider(
        timeout_seconds=min(settings.llm_timeout_seconds, 15.0),
        max_retries=1,
    )
    print(f"Provider base URL: {provider.base_url}")
    print(f"Model:             {provider.model}")
    t0 = time.monotonic()
    try:
        chunks: list[str] = []
        async for chunk in provider.stream_chat(
            [{"role": "user", "content": "Reply with OK."}],
            [],
        ):
            if chunk.text_delta:
                chunks.append(chunk.text_delta)
        latency_ms = round((time.monotonic() - t0) * 1000.0, 2)
        print(f"Status:            PASS ({latency_ms} ms)")
        print(f"Response preview:  {''.join(chunks).strip()[:40]}")
        return 0
    except (LLMConfigurationError, LLMProviderError) as exc:
        latency_ms = round((time.monotonic() - t0) * 1000.0, 2)
        print(f"Status:            FAIL ({latency_ms} ms) - {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(asyncio.run(run_smoke_test()))
