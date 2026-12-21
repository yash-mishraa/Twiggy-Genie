from app.evals.schemas import EvalReport


def format_report_markdown(report: EvalReport) -> str:
    """Render a deterministic evaluation report in Markdown."""
    lines = [
        "# Twiggy Genie Evaluation Report",
        "",
        f"- **Total Scenarios**: {report.total_scenarios}",
        f"- **Passed**: {report.passed_scenarios}",
        f"- **Failed**: {report.failed_scenarios}",
        f"- **Pass Rate**: {report.pass_rate * 100:.2f}%",
        "",
        "## Metrics (Deterministic MockProvider + Real Commerce Backend)",
        "",
        "| Metric | Score |",
        "|---|---|",
    ]
    for k, v in report.metrics.items():
        lines.append(f"| `{k}` | {v * 100:.2f}% |")

    lines.extend(
        ["", "## By Category", "", "| Category | Total | Passed | Failed |", "|---|---|---|---|"]
    )
    for cat, stats in report.by_category.items():
        lines.append(f"| `{cat}` | {stats['total']} | {stats['passed']} | {stats['failed']} |")
    return "\n".join(lines)
