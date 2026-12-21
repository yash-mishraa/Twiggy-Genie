import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.catalog import Dish, Restaurant

_HERE = Path(__file__).resolve()
DEFAULT_DATA_DIR = next(
    (p / "data" for p in (_HERE.parents[2], _HERE.parents[3]) if (p / "data").is_dir()),
    _HERE.parents[3] / "data",
)


@dataclass(frozen=True)
class SeedStats:
    """Counts of inserted, updated, and unchanged records per entity."""

    restaurants_inserted: int = 0
    restaurants_updated: int = 0
    restaurants_unchanged: int = 0
    dishes_inserted: int = 0
    dishes_updated: int = 0
    dishes_unchanged: int = 0


def _restaurant_fields(raw: dict[str, Any]) -> dict[str, Any]:
    return {
        "name": str(raw["name"]),
        "city": str(raw["city"]),
        "cuisine": str(raw["cuisine"]),
        "description": str(raw["description"]),
        "latitude": float(raw["lat"]),
        "longitude": float(raw["lng"]),
        "rating": float(raw["rating"]),
        "open_hours": str(raw["open_hours"]),
        "is_open": bool(raw["is_open"]),
        "price_band": int(raw["price_band"]),
    }


def _dish_fields(raw: dict[str, Any]) -> dict[str, Any]:
    return {
        "restaurant_id": str(raw["restaurant_id"]),
        "name": str(raw["name"]),
        "veg_type": str(raw["veg_type"]),
        "jain_friendly": bool(raw["jain_friendly"]),
        "spice_level": int(raw["spice_level"]),
        "allergens": [str(a) for a in raw["allergens"]],
        "price": int(raw["price"]),
        "prep_minutes": int(raw["prep_minutes"]),
        "rating": float(raw["rating"]),
    }


def seed_catalog(db: Session, data_dir: Path = DEFAULT_DATA_DIR) -> SeedStats:
    """Idempotently seed restaurants and dishes from canonical JSON files."""
    restaurants_raw: list[dict[str, Any]] = json.loads(
        (data_dir / "restaurants.json").read_text(encoding="utf-8")
    )
    dishes_raw: list[dict[str, Any]] = json.loads(
        (data_dir / "dishes.json").read_text(encoding="utf-8")
    )

    restaurant_ids = {str(r["id"]) for r in restaurants_raw}
    for d in dishes_raw:
        if str(d["restaurant_id"]) not in restaurant_ids:
            raise ValueError(
                f"Dish {d['id']} references unknown restaurant_id {d['restaurant_id']}"
            )

    existing_restaurants = {r.id: r for r in db.scalars(select(Restaurant)).all()}
    r_ins = r_upd = r_unc = 0
    for raw in restaurants_raw:
        rid = str(raw["id"])
        fields = _restaurant_fields(raw)
        existing_r = existing_restaurants.get(rid)
        if existing_r is None:
            db.add(Restaurant(id=rid, **fields))
            r_ins += 1
        elif any(getattr(existing_r, k) != v for k, v in fields.items()):
            for k, v in fields.items():
                setattr(existing_r, k, v)
            r_upd += 1
        else:
            r_unc += 1

    db.flush()

    existing_dishes = {d.id: d for d in db.scalars(select(Dish)).all()}
    d_ins = d_upd = d_unc = 0
    for raw in dishes_raw:
        did = str(raw["id"])
        fields = _dish_fields(raw)
        existing_d = existing_dishes.get(did)
        if existing_d is None:
            db.add(Dish(id=did, **fields))
            d_ins += 1
        elif any(getattr(existing_d, k) != v for k, v in fields.items()):
            for k, v in fields.items():
                setattr(existing_d, k, v)
            d_upd += 1
        else:
            d_unc += 1

    db.commit()
    return SeedStats(
        restaurants_inserted=r_ins,
        restaurants_updated=r_upd,
        restaurants_unchanged=r_unc,
        dishes_inserted=d_ins,
        dishes_updated=d_upd,
        dishes_unchanged=d_unc,
    )
