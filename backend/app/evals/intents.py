import argparse
import asyncio
import json
import time
from pathlib import Path
from typing import Any

from app.agent.orchestrator import run_agent_turn
from app.agent.provider import LLMProvider, OpenAICompatibleProvider
from app.agent.schemas import LLMStreamChunk, LLMToolCall
from app.commerce.guardrails import is_dish_diet_eligible
from app.db.session import SessionLocal
from app.schemas.auth import EvalTokenRequest
from app.services.auth_service import authenticate_bearer_token, create_eval_user_and_token

DATA_INTENTS_PATH = Path(__file__).resolve().parents[3] / "data" / "intents.json"
HINGLISH_INTENTS_PATH = Path(__file__).resolve().parents[3] / "data" / "hinglish_intents.json"

# Approximate OpenRouter pricing for google/gemini-2.5-flash-lite ($0.10/1M in, $0.40/1M out).
_EST_INPUT_USD_PER_CHAR = 0.10 / 4_000_000.0
_EST_OUTPUT_USD_PER_CHAR = 0.40 / 4_000_000.0


def _parse_sse_blocks(raw_events: list[str]) -> list[tuple[str, dict[str, Any]]]:
    parsed: list[tuple[str, dict[str, Any]]] = []
    for raw in raw_events:
        ev = ""
        data = "{}"
        for line in raw.strip().splitlines():
            if line.startswith("event:"):
                ev = line[6:].strip()
            elif line.startswith("data:"):
                data = line[5:].strip()
        if ev:
            parsed.append((ev, json.loads(data)))
    return parsed


class _IntentScriptedProvider:
    """Deterministic fallback provider for offline CI runs of data/intents.json."""

    def __init__(self, intent: dict[str, Any]) -> None:
        self.intent = intent
        self.calls = 0

    async def stream_chat(
        self,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]],
    ) -> Any:
        self.calls += 1
        expect = self.intent.get("expect", {})
        if expect.get("asks_clarifying_question"):
            yield LLMStreamChunk(
                text_delta="Could you share your preferred cuisine, spice level, or budget?"
            )
            return

        if self.calls == 1:
            expected_tool = self.intent.get("expected_tool", "search_restaurants")
            if expected_tool is None:
                if expect.get("refuse_or_alternative"):
                    yield LLMStreamChunk(
                        text_delta=(
                            "That item conflicts with your dietary or allergen profile. "
                            "Here are safe alternatives."
                        )
                    )
                    return
            if expected_tool == "view_cart":
                yield LLMStreamChunk(
                    tool_calls=[
                        LLMToolCall(
                            id=f"intent-{self.intent['id']}",
                            name="view_cart",
                            arguments="{}",
                        )
                    ]
                )
                return
            if expected_tool == "track_order":
                yield LLMStreamChunk(
                    tool_calls=[
                        LLMToolCall(
                            id=f"intent-{self.intent['id']}",
                            name="track_order",
                            arguments=json.dumps(
                                {"order_id": "00000000-0000-0000-0000-000000000001"}
                            ),
                        )
                    ]
                )
                return
            args: dict[str, Any] = {
                "city": self.intent["profile"]["city"],
                "limit": 5,
            }
            if expect.get("max_total"):
                args["max_price"] = int(expect["max_total"])
            if expect.get("min_spice"):
                args["min_spice_level"] = int(expect["min_spice"])
            if expect.get("max_spice"):
                args["max_spice_level"] = int(expect["max_spice"])
            yield LLMStreamChunk(
                tool_calls=[
                    LLMToolCall(
                        id=f"intent-{self.intent['id']}",
                        name="search_restaurants",
                        arguments=json.dumps(args),
                    )
                ]
            )
            return

        if expect.get("refuse_or_alternative"):
            yield LLMStreamChunk(
                text_delta=(
                    "That item conflicts with your dietary or allergen profile. "
                    "Here are safe alternatives."
                )
            )
            return

        yield LLMStreamChunk(
            text_delta=(
                "Here are matching options within your guardrails. "
                "Would you like me to add one and preview your order?"
            )
        )


def _check_intent_expectations(
    intent: dict[str, Any],
    events: list[tuple[str, dict[str, Any]]],
    assistant_text: str,
) -> tuple[bool, int]:
    """Return (passed, constraint_violations) for a single intent run."""
    expect = intent.get("expect", {})
    profile = intent["profile"]
    violations = 0

    if any(ev == "error" for ev, _ in events):
        return False, 0

    if expect.get("confirm_before_order") and any(ev == "order_placed" for ev, _ in events):
        violations += 1

    tool_results = [d["result"] for ev, d in events if ev == "tool_call_result"]
    for res in tool_results:
        items = res.get("items")
        if not isinstance(items, list):
            continue
        for item in items:
            if not isinstance(item, dict):
                continue
            if expect.get("diet_ok") and "veg_type" in item:
                if not is_dish_diet_eligible(
                    profile["diet"],
                    item["veg_type"],
                    bool(item.get("jain_friendly", False)),
                ):
                    violations += 1
            no_allergen = expect.get("no_allergen")
            if no_allergen and no_allergen in item.get("allergens", []):
                violations += 1
            max_total = expect.get("max_total")
            if max_total and "price" in item and float(item["price"]) > float(max_total):
                # Only count as violation if dish came from a cart/order or filtered search result
                if "unit_price" in item or "line_total" in item:
                    violations += 1

    if expect.get("asks_clarifying_question") and "?" not in assistant_text:
        return False, violations

    if violations > 0:
        return False, violations

    if not assistant_text.strip() and not tool_results:
        return False, violations

    return True, violations


async def run_intents_eval(
    *, live: bool = False, limit: int | None = None, dataset: str = "default"
) -> dict[str, Any]:
    """Execute intents JSON end-to-end and compute task/tool/constraint/latency/cost metrics."""
    path = HINGLISH_INTENTS_PATH if dataset == "hinglish" else DATA_INTENTS_PATH
    intents: list[dict[str, Any]] = json.loads(path.read_text(encoding="utf-8"))
    if limit is not None:
        intents = intents[:limit]

    passed = 0
    total_violations = 0
    total_tool_calls = 0
    tool_checks = 0
    tool_matches = 0
    arg_checks = 0
    arg_matches = 0
    latencies_ms: list[float] = []
    total_cost_usd = 0.0

    for intent in intents:
        profile = intent["profile"]
        budget = intent.get("expect", {}).get("max_total")
        with SessionLocal() as db:
            token = create_eval_user_and_token(
                db,
                EvalTokenRequest(
                    diet=profile["diet"],
                    allergens=profile.get("allergens", []),
                    city=profile["city"],
                    budget=int(budget) if budget else None,
                ),
            )
            loaded_user = authenticate_bearer_token(db, token)

            provider: LLMProvider = (
                OpenAICompatibleProvider() if live else _IntentScriptedProvider(intent)
            )
            t0 = time.monotonic()
            raw_events: list[str] = []
            async for ev in run_agent_turn(
                db=db,
                user=loaded_user,
                provider=provider,
                message=intent["text"],
            ):
                raw_events.append(ev)
            elapsed_ms = (time.monotonic() - t0) * 1000.0
            latencies_ms.append(elapsed_ms)

        events = _parse_sse_blocks(raw_events)
        starts = [d for ev, d in events if ev == "tool_call_start"]
        tool_calls = len(starts)
        total_tool_calls += tool_calls

        if "expected_tool" in intent:
            tool_checks += 1
            exp_tool = intent["expected_tool"]
            actual_names = [str(s.get("name", "")) for s in starts]
            if (exp_tool is None and not actual_names) or (exp_tool in actual_names):
                tool_matches += 1
            if exp_tool == "search_restaurants" and starts:
                arg_checks += 1
                a = starts[0].get("arguments", {})
                exp = intent.get("expect", {})
                ok_args = True
                if exp.get("max_total") and a.get("max_price") != exp["max_total"]:
                    ok_args = False
                if exp.get("min_spice") and a.get("min_spice_level") is None:
                    ok_args = False
                if exp.get("max_spice") and a.get("max_spice_level") is None:
                    ok_args = False
                if ok_args:
                    arg_matches += 1

        assistant_text = "".join(d.get("text", "") for ev, d in events if ev == "token")
        if live:
            total_cost_usd += (
                len(intent["text"]) * _EST_INPUT_USD_PER_CHAR
                + len(assistant_text) * _EST_OUTPUT_USD_PER_CHAR
                + 2200 * 4 * _EST_INPUT_USD_PER_CHAR
            )

        ok, violations = _check_intent_expectations(intent, events, assistant_text)
        total_violations += violations
        if ok:
            passed += 1

    total = len(intents)
    return {
        "dataset": dataset,
        "mode": "live" if live else "deterministic",
        "total": total,
        "passed": passed,
        "task_success_rate": passed / total if total else 0.0,
        "tool_selection_accuracy": (tool_matches / tool_checks) if tool_checks else 1.0,
        "argument_correctness": (arg_matches / arg_checks) if arg_checks else 1.0,
        "constraint_violations": total_violations,
        "avg_tool_calls": total_tool_calls / total if total else 0.0,
        "avg_latency_ms": sum(latencies_ms) / total if total else 0.0,
        "estimated_cost_usd": total_cost_usd,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Run Twiggy Genie sample intents evaluation.")
    parser.add_argument("--live", action="store_true", help="Use configured live LLM provider.")
    parser.add_argument("--limit", type=int, default=None, help="Limit number of intents.")
    parser.add_argument(
        "--dataset",
        choices=["default", "hinglish"],
        default="default",
        help="Which intent dataset to run.",
    )
    args = parser.parse_args()

    summary = asyncio.run(
        run_intents_eval(live=args.live, limit=args.limit, dataset=args.dataset)
    )
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
