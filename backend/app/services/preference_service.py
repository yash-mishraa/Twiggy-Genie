import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.constants import ORDER_STATUS_CANCELLED
from app.models.catalog import Dish, Restaurant
from app.models.order import Order
from app.models.preference import UserPreferenceMemory
from app.models.user import User

_DECAY = 0.8


def _decay_and_add(scores: dict[str, float], key: str, weight: float) -> dict[str, float]:
    updated = {k: round(v * _DECAY, 4) for k, v in scores.items() if v * _DECAY >= 0.05}
    updated[key] = round(updated.get(key, 0.0) + weight, 4)
    return updated


def _top_keys(scores: dict[str, float], limit: int = 3) -> list[str]:
    return [k for k, _ in sorted(scores.items(), key=lambda kv: kv[1], reverse=True)[:limit]]


def get_or_create_preference_memory(db: Session, user: User) -> UserPreferenceMemory:
    """Fetch or initialize the authenticated user's preference memory."""
    mem = db.scalar(
        select(UserPreferenceMemory).where(UserPreferenceMemory.user_id == user.id)
    )
    if mem is None:
        mem = UserPreferenceMemory(
            user_id=user.id,
            cuisine_scores={},
            dish_scores={},
            restaurant_scores={},
            spice_scores={},
            explicit_likes=[],
            explicit_dislikes=[],
        )
        db.add(mem)
        db.flush()
    return mem


def record_order_preferences(db: Session, order: Order) -> UserPreferenceMemory | None:
    """Update structured preference memory from an eligible (non-cancelled) order idempotently."""
    if order.status == ORDER_STATUS_CANCELLED or not order.items:
        return None

    user = db.scalar(select(User).where(User.id == order.user_id))
    if user is None:
        return None

    mem = get_or_create_preference_memory(db, user)
    if mem.last_order_id == order.id:
        return mem

    restaurant = db.scalar(select(Restaurant).where(Restaurant.id == order.restaurant_id))
    dish_ids = [item.dish_id for item in order.items]
    dishes_by_id = {
        d.id: d for d in db.scalars(select(Dish).where(Dish.id.in_(dish_ids))).all()
    }

    cuisines = dict(mem.cuisine_scores)
    restaurants = dict(mem.restaurant_scores)
    dishes = dict(mem.dish_scores)
    spices = dict(mem.spice_scores)

    if restaurant is not None:
        cuisines = _decay_and_add(cuisines, restaurant.cuisine, 1.0)
    restaurants = _decay_and_add(restaurants, order.restaurant_name, 1.0)

    veg_counts: dict[str, int] = {}
    for item in order.items:
        dishes = _decay_and_add(dishes, item.dish_name, float(item.quantity))
        dish = dishes_by_id.get(item.dish_id)
        if dish is not None:
            spices = _decay_and_add(spices, str(dish.spice_level), float(item.quantity))
            veg_counts[dish.veg_type] = veg_counts.get(dish.veg_type, 0) + item.quantity

    mem.cuisine_scores = cuisines
    mem.restaurant_scores = restaurants
    mem.dish_scores = dishes
    mem.spice_scores = spices
    mem.order_count += 1
    mem.avg_spend = (
        float(order.total_amount)
        if mem.avg_spend is None
        else round(mem.avg_spend * 0.7 + float(order.total_amount) * 0.3, 2)
    )
    if veg_counts:
        top_veg = max(veg_counts.items(), key=lambda kv: kv[1])[0]
        if user.profile is None or user.profile.diet == "nonveg" or top_veg == "veg":
            mem.veg_preference = top_veg
    mem.last_order_id = order.id
    db.flush()
    return mem


def update_explicit_preferences(
    db: Session,
    user: User,
    *,
    explicit_likes: list[str] | None = None,
    explicit_dislikes: list[str] | None = None,
) -> UserPreferenceMemory:
    """Update user-confirmed likes/dislikes cleanly separated from inferred history."""
    mem = get_or_create_preference_memory(db, user)
    if explicit_likes is not None:
        mem.explicit_likes = [x.strip() for x in explicit_likes if x.strip()][:20]
    if explicit_dislikes is not None:
        mem.explicit_dislikes = [x.strip() for x in explicit_dislikes if x.strip()][:20]
    db.commit()
    db.refresh(mem)
    return mem


def clear_preference_memory(db: Session, user: User) -> UserPreferenceMemory:
    """Clear all learned and explicit preference memory for the authenticated user."""
    mem = get_or_create_preference_memory(db, user)
    mem.cuisine_scores = {}
    mem.dish_scores = {}
    mem.restaurant_scores = {}
    mem.spice_scores = {}
    mem.veg_preference = None
    mem.avg_spend = None
    mem.order_count = 0
    mem.explicit_likes = []
    mem.explicit_dislikes = []
    mem.last_order_id = uuid.UUID(int=0)
    db.commit()
    db.refresh(mem)
    return mem


def format_preference_context(mem: UserPreferenceMemory | None) -> str:
    """Format compact, non-authoritative preference hints for the agent system prompt."""
    if mem is None or (
        mem.order_count == 0 and not mem.explicit_likes and not mem.explicit_dislikes
    ):
        return "None yet."

    parts: list[str] = []
    if mem.explicit_likes:
        parts.append(f"User-confirmed likes: {', '.join(mem.explicit_likes)}")
    if mem.explicit_dislikes:
        parts.append(f"User-confirmed dislikes: {', '.join(mem.explicit_dislikes)}")
    if mem.order_count > 0:
        cuisines = _top_keys(mem.cuisine_scores)
        dishes = _top_keys(mem.dish_scores)
        rests = _top_keys(mem.restaurant_scores)
        spices = _top_keys(mem.spice_scores, limit=1)
        inferred: list[str] = []
        if cuisines:
            inferred.append(f"cuisines={', '.join(cuisines)}")
        if dishes:
            inferred.append(f"dishes={', '.join(dishes)}")
        if rests:
            inferred.append(f"restaurants={', '.join(rests)}")
        if spices:
            inferred.append(f"typical_spice={spices[0]}/5")
        if mem.avg_spend is not None:
            inferred.append(f"typical_spend=₹{round(mem.avg_spend)}")
        if inferred:
            parts.append(f"Inferred from {mem.order_count} past order(s): {'; '.join(inferred)}")
    return " | ".join(parts) if parts else "None yet."
