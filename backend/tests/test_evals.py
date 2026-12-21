import pytest
from sqlalchemy.orm import Session

from app.evals.datasets import build_evaluation_dataset
from app.evals.reporting import format_report_markdown
from app.evals.runner import run_evaluation_suite


@pytest.mark.anyio
async def test_120_scenario_evaluation_suite(db_session: Session) -> None:
    scenarios = build_evaluation_dataset()
    assert len(scenarios) >= 100
    report = await run_evaluation_suite(db_session, scenarios)
    md = format_report_markdown(report)
    assert "Twiggy Genie Evaluation Report" in md
    assert report.failed_scenarios == 0, f"Eval failures: {report.failures}"
    assert report.pass_rate == 1.0
