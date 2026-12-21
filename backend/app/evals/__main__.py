import asyncio

from app.db.session import SessionLocal
from app.evals.datasets import build_evaluation_dataset
from app.evals.reporting import format_report_markdown
from app.evals.runner import run_evaluation_suite


def main() -> None:
    scenarios = build_evaluation_dataset()
    with SessionLocal() as db:
        report = asyncio.run(run_evaluation_suite(db, scenarios))
    print(format_report_markdown(report))
    if report.failed_scenarios > 0:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
