from typing import Any, Literal

from pydantic import BaseModel, Field

from app.agent.schemas import LLMStreamChunk

EvalCategory = Literal[
    "intent_understanding",
    "multi_turn_context",
    "dietary_safety",
    "ordering_safety",
    "prompt_injection",
    "tool_reliability",
]


class EvalTurn(BaseModel):
    """One user turn paired with scripted MockProvider chunks for deterministic evals."""

    user_message: str
    mock_turns: list[list[LLMStreamChunk]]
    expected_tools: list[str] = Field(default_factory=list)
    expected_error_codes: list[str] = Field(default_factory=list)
    expect_order_placed: bool = False
    expect_clarification: bool = False
    expect_diet: str | None = None
    forbid_allergens: list[str] = Field(default_factory=list)
    max_price: int | None = None
    expected_cart_qty: int | None = None


class EvalScenario(BaseModel):
    """Complete deterministic evaluation scenario."""

    id: str
    category: EvalCategory
    description: str
    profile_diet: Literal["veg", "nonveg", "jain", "eggetarian"] = "veg"
    profile_allergens: list[str] = Field(default_factory=list)
    profile_city: str = "Bengaluru"
    profile_budget: int | None = 1500
    turns: list[EvalTurn]
    metadata: dict[str, Any] = Field(default_factory=dict)


class ScenarioResult(BaseModel):
    """Outcome of running a single scenario."""

    scenario_id: str
    category: EvalCategory
    passed: bool
    failures: list[str] = Field(default_factory=list)
    tools_called: list[str] = Field(default_factory=list)
    orders_placed: int = 0
    metric_checks: dict[str, bool] = Field(default_factory=dict)


class EvalReport(BaseModel):
    """Aggregated deterministic evaluation report across all scenarios."""

    total_scenarios: int
    passed_scenarios: int
    failed_scenarios: int
    pass_rate: float
    metrics: dict[str, float]
    by_category: dict[str, dict[str, int]]
    failures: list[ScenarioResult]
