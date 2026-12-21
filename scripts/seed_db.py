#!/usr/bin/env python3
"""CLI entrypoint to idempotently seed the PostgreSQL catalog from canonical JSON."""

from __future__ import annotations

import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent.parent / "backend"
sys.path.insert(0, str(BACKEND_DIR))

from app.db.session import SessionLocal  # noqa: E402
from app.services.seed_service import seed_catalog  # noqa: E402


def main() -> None:
    with SessionLocal() as db:
        stats = seed_catalog(db)
    print(
        f"Restaurants: inserted={stats.restaurants_inserted}, "
        f"updated={stats.restaurants_updated}, unchanged={stats.restaurants_unchanged}"
    )
    print(
        f"Dishes:      inserted={stats.dishes_inserted}, "
        f"updated={stats.dishes_updated}, unchanged={stats.dishes_unchanged}"
    )


if __name__ == "__main__":
    main()
