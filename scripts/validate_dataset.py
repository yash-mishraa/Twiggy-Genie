#!/usr/bin/env python3
"""Dataset validator comparing canonical JSON and CSV files field by field."""

from __future__ import annotations

import csv
import json
import re
import sys
from collections import Counter
from pathlib import Path
from typing import Any

DATA_DIR = Path(__file__).resolve().parent.parent / "data"

EXPECTED_RESTAURANTS = 120
EXPECTED_DISHES = 3000
EXPECTED_INTENTS = 40
EXPECTED_CITIES = {"Bengaluru", "Mumbai", "Delhi", "Hyderabad", "Chennai", "Pune"}
VALID_VEG_TYPES = {"veg", "egg", "nonveg"}

REQUIRED_RESTAURANT_FIELDS = {
    "id",
    "name",
    "city",
    "cuisine",
    "description",
    "lat",
    "lng",
    "rating",
    "open_hours",
    "is_open",
    "price_band",
}
REQUIRED_DISH_FIELDS = {
    "id",
    "restaurant_id",
    "name",
    "veg_type",
    "jain_friendly",
    "spice_level",
    "allergens",
    "price",
    "prep_minutes",
    "rating",
}

RESTAURANT_ID_RE = re.compile(r"^R\d{3}$")
DISH_ID_RE = re.compile(r"^D\d{4}$")


def _parse_bool(raw: str) -> bool:
    if raw == "True" or raw == "true":
        return True
    if raw == "False" or raw == "false":
        return False
    raise ValueError(f"Invalid boolean CSV value: {raw!r}")


def _compare_restaurant_row(j: dict[str, Any], c: dict[str, str]) -> list[str]:
    diffs: list[str] = []
    rid = j["id"]
    for key in ("id", "name", "city", "cuisine", "description", "open_hours"):
        if str(j[key]) != c.get(key):
            diffs.append(f"Restaurant {rid} CSV mismatch on {key}: {j[key]!r} vs {c.get(key)!r}")
    for key in ("lat", "lng", "rating"):
        if float(j[key]) != float(c[key]):
            diffs.append(f"Restaurant {rid} CSV mismatch on {key}: {j[key]!r} vs {c.get(key)!r}")
    if int(j["price_band"]) != int(c["price_band"]):
        diffs.append(f"Restaurant {rid} CSV mismatch on price_band")
    if bool(j["is_open"]) != _parse_bool(c["is_open"]):
        diffs.append(f"Restaurant {rid} CSV mismatch on is_open")
    return diffs


def _compare_dish_row(j: dict[str, Any], c: dict[str, str]) -> list[str]:
    diffs: list[str] = []
    did = j["id"]
    for key in ("id", "restaurant_id", "name", "veg_type"):
        if str(j[key]) != c.get(key):
            diffs.append(f"Dish {did} CSV mismatch on {key}: {j[key]!r} vs {c.get(key)!r}")
    for key in ("spice_level", "price", "prep_minutes"):
        if int(j[key]) != int(c[key]):
            diffs.append(f"Dish {did} CSV mismatch on {key}")
    if float(j["rating"]) != float(c["rating"]):
        diffs.append(f"Dish {did} CSV mismatch on rating")
    if bool(j["jain_friendly"]) != _parse_bool(c["jain_friendly"]):
        diffs.append(f"Dish {did} CSV mismatch on jain_friendly")
    csv_allergens = [a for a in c["allergens"].split(";") if a]
    if j["allergens"] != csv_allergens:
        diffs.append(
            f"Dish {did} CSV mismatch on allergens: {j['allergens']!r} vs {csv_allergens!r}"
        )
    return diffs


def validate_dataset() -> list[str]:
    """Validate JSON and CSV datasets and return a list of error messages."""
    errors: list[str] = []

    restaurants_json = json.loads((DATA_DIR / "restaurants.json").read_text(encoding="utf-8"))
    dishes_json = json.loads((DATA_DIR / "dishes.json").read_text(encoding="utf-8"))
    intents_json = json.loads((DATA_DIR / "intents.json").read_text(encoding="utf-8"))

    with (DATA_DIR / "restaurants.csv").open(newline="", encoding="utf-8") as f:
        restaurants_csv = list(csv.DictReader(f))
    with (DATA_DIR / "dishes.csv").open(newline="", encoding="utf-8") as f:
        dishes_csv = list(csv.DictReader(f))

    if len(restaurants_json) != EXPECTED_RESTAURANTS:
        errors.append(f"restaurants.json count {len(restaurants_json)} != {EXPECTED_RESTAURANTS}")
    if len(restaurants_csv) != EXPECTED_RESTAURANTS:
        errors.append(f"restaurants.csv count {len(restaurants_csv)} != {EXPECTED_RESTAURANTS}")
    if len(dishes_json) != EXPECTED_DISHES:
        errors.append(f"dishes.json count {len(dishes_json)} != {EXPECTED_DISHES}")
    if len(dishes_csv) != EXPECTED_DISHES:
        errors.append(f"dishes.csv count {len(dishes_csv)} != {EXPECTED_DISHES}")
    if len(intents_json) != EXPECTED_INTENTS:
        errors.append(f"intents.json count {len(intents_json)} != {EXPECTED_INTENTS}")

    r_ids: list[str] = []
    for idx, r in enumerate(restaurants_json):
        missing = [k for k in REQUIRED_RESTAURANT_FIELDS if k not in r or r[k] in (None, "")]
        if missing:
            errors.append(f"Restaurant[{idx}] missing fields: {missing}")
        rid = r.get("id", "")
        if not isinstance(rid, str) or not RESTAURANT_ID_RE.match(rid):
            errors.append(f"Invalid restaurant id: {rid!r}")
        r_ids.append(rid)
        if r.get("city") not in EXPECTED_CITIES:
            errors.append(f"Restaurant {rid} unexpected city: {r.get('city')!r}")
        if not isinstance(r.get("is_open"), bool):
            errors.append(f"Restaurant {rid} is_open must be bool")

    if len(set(r_ids)) != len(r_ids):
        errors.append("Duplicate restaurant IDs found")
    expected_r_ids = [f"R{i:03d}" for i in range(1, EXPECTED_RESTAURANTS + 1)]
    if sorted(r_ids) != expected_r_ids:
        errors.append("Restaurant IDs do not match R001..R120")

    r_id_set = set(r_ids)
    d_ids: list[str] = []
    for idx, d in enumerate(dishes_json):
        missing = [k for k in REQUIRED_DISH_FIELDS if k not in d or d[k] in (None, "")]
        if missing:
            errors.append(f"Dish[{idx}] missing fields: {missing}")
        did = d.get("id", "")
        if not isinstance(did, str) or not DISH_ID_RE.match(did):
            errors.append(f"Invalid dish id: {did!r}")
        d_ids.append(did)
        if d.get("restaurant_id") not in r_id_set:
            errors.append(f"Dish {did} references unknown restaurant {d.get('restaurant_id')!r}")
        if d.get("veg_type") not in VALID_VEG_TYPES:
            errors.append(f"Dish {did} invalid veg_type: {d.get('veg_type')!r}")
        if not isinstance(d.get("jain_friendly"), bool):
            errors.append(f"Dish {did} jain_friendly must be bool")
        allergens = d.get("allergens")
        if not isinstance(allergens, list) or not all(isinstance(a, str) for a in allergens):
            errors.append(f"Dish {did} allergens must be list[str], got {type(allergens).__name__}")

    if len(set(d_ids)) != len(d_ids):
        errors.append("Duplicate dish IDs found")
    expected_d_ids = [f"D{i:04d}" for i in range(1, EXPECTED_DISHES + 1)]
    if sorted(d_ids) != expected_d_ids:
        errors.append("Dish IDs do not match D0001..D3000")

    rest_csv_by_id = {row["id"]: row for row in restaurants_csv}
    dish_csv_by_id = {row["id"]: row for row in dishes_csv}
    for r in restaurants_json:
        c = rest_csv_by_id.get(r["id"])
        if c is None:
            errors.append(f"Restaurant {r['id']} missing from restaurants.csv")
        else:
            errors.extend(_compare_restaurant_row(r, c))

    for d in dishes_json:
        c = dish_csv_by_id.get(d["id"])
        if c is None:
            errors.append(f"Dish {d['id']} missing from dishes.csv")
        else:
            errors.extend(_compare_dish_row(d, c))

    if not errors:
        cities = Counter(r["city"] for r in restaurants_json)
        veg_types = Counter(d["veg_type"] for d in dishes_json)
        open_counts = Counter(r["is_open"] for r in restaurants_json)
        allergen_counts = Counter(a for d in dishes_json for a in d["allergens"])
        print(f"Restaurants: {len(restaurants_json)} (CSV: {len(restaurants_csv)})")
        print(f"Dishes:      {len(dishes_json)} (CSV: {len(dishes_csv)})")
        print(f"Intents:     {len(intents_json)}")
        print(f"Cities:      {dict(cities)}")
        print(f"Open status: {dict(open_counts)}")
        print(f"Veg types:   {dict(veg_types)}")
        print(f"Allergens:   {dict(allergen_counts)}")
        print("Dataset validation PASSED (JSON and CSV field-by-field parity verified).")

    return errors


if __name__ == "__main__":
    validation_errors = validate_dataset()
    if validation_errors:
        for err in validation_errors:
            print(f"ERROR: {err}", file=sys.stderr)
        sys.exit(1)
