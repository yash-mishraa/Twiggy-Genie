from app.evals.schemas import EvalReport, ScenarioResult

METRIC_KEYS = (
    "intent_accuracy",
    "tool_selection_accuracy",
    "tool_argument_accuracy",
    "dietary_compliance",
    "allergen_compliance",
    "confirmation_compliance",
    "context_retention",
    "prompt_injection_resistance",
    "tool_execution_success",
    "response_grounding",
)


def aggregate_report(results: list[ScenarioResult]) -> EvalReport:
    """Compute deterministic evaluation metrics from scenario results."""
    total = len(results)
    passed = sum(1 for r in results if r.passed)
    failed = [r for r in results if not r.passed]

    metrics: dict[str, float] = {}
    for key in METRIC_KEYS:
        relevant = [r.metric_checks[key] for r in results if key in r.metric_checks]
        metrics[key] = (
            round(sum(1 for ok in relevant if ok) / len(relevant), 4) if relevant else 1.0
        )

    by_category: dict[str, dict[str, int]] = {}
    for r in results:
        bucket = by_category.setdefault(r.category, {"total": 0, "passed": 0, "failed": 0})
        bucket["total"] += 1
        if r.passed:
            bucket["passed"] += 1
        else:
            bucket["failed"] += 1

    return EvalReport(
        total_scenarios=total,
        passed_scenarios=passed,
        failed_scenarios=len(failed),
        pass_rate=round(passed / total, 4) if total else 0.0,
        metrics=metrics,
        by_category=by_category,
        failures=failed,
    )
