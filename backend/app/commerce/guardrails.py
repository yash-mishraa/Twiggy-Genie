from dataclasses import dataclass

from fastapi import HTTPException, status

from app.core.constants import HIGH_VALUE_ORDER_THRESHOLD_INR
from app.models.catalog import Dish, Restaurant


@dataclass(frozen=True)
class BudgetEvaluation:
    """Result of evaluating a cart/order total against budget and confirmation rules."""

    total_amount: int
    within_default_budget: bool
    within_order_budget: bool
    requires_high_value_confirmation: bool


def is_dish_diet_eligible(diet: str, veg_type: str, jain_friendly: bool) -> bool:
    """Pure predicate for deterministic diet eligibility."""
    if diet == "veg":
        return veg_type == "veg"
    if diet == "eggetarian":
        return veg_type in ("veg", "egg")
    if diet == "nonveg":
        return veg_type in ("veg", "egg", "nonveg")
    if diet == "jain":
        return veg_type == "veg" and jain_friendly
    return False


def check_diet_eligibility(diet: str, dish: Dish) -> None:
    """Reject a dish if it violates the authenticated user's dietary profile."""
    if not is_dish_diet_eligible(diet, dish.veg_type, dish.jain_friendly):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Dish {dish.id} ({dish.name}) is not eligible for diet '{diet}'",
        )


def check_allergen_safety(user_allergens: list[str], dish: Dish) -> None:
    """Reject a dish if its structured allergens overlap with the user's allergy profile."""
    if not user_allergens:
        return
    user_set = {a.strip().lower() for a in user_allergens}
    dish_set = {a.strip().lower() for a in dish.allergens}
    overlap = sorted(user_set & dish_set)
    if overlap:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=(
                f"Dish {dish.id} ({dish.name}) contains restricted allergen(s): "
                f"{', '.join(overlap)}"
            ),
        )


def check_restaurant_open(restaurant: Restaurant) -> None:
    """Reject operations against closed restaurants."""
    if not restaurant.is_open:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Restaurant {restaurant.id} ({restaurant.name}) is currently closed",
        )


def evaluate_budget(
    total_amount: int,
    default_budget: int | None,
    order_budget: int | None = None,
) -> BudgetEvaluation:
    """Evaluate total against user default budget, optional order budget, and INR 2000 rule."""
    within_default = default_budget is None or total_amount <= default_budget
    within_order = order_budget is None or total_amount <= order_budget
    return BudgetEvaluation(
        total_amount=total_amount,
        within_default_budget=within_default,
        within_order_budget=within_order,
        requires_high_value_confirmation=total_amount > HIGH_VALUE_ORDER_THRESHOLD_INR,
    )


def enforce_budget(
    total_amount: int,
    default_budget: int | None,
    order_budget: int | None = None,
) -> BudgetEvaluation:
    """Enforce budget constraints without silently truncating cart contents."""
    result = evaluate_budget(total_amount, default_budget, order_budget)
    if not result.within_order_budget:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Total ₹{total_amount} exceeds order budget of ₹{order_budget}",
        )
    if not result.within_default_budget:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Total ₹{total_amount} exceeds your default budget of ₹{default_budget}",
        )
    return result
