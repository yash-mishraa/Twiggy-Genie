from fastapi import HTTPException, status
from sqlalchemy import Select, func, select
from sqlalchemy.orm import Session

from app.commerce.eta import calculate_eta_minutes
from app.core.constants import CITY_FALLBACK_COORDS
from app.models.catalog import Dish, Restaurant
from app.schemas.commerce import (
    DishOut,
    DishSearchItemOut,
    PaginatedDishes,
    PaginatedDishSearch,
    PaginatedRestaurants,
    RestaurantOut,
)


def list_restaurants(
    db: Session,
    *,
    city: str | None = None,
    cuisine: str | None = None,
    min_rating: float | None = None,
    is_open: bool | None = None,
    price_band: int | None = None,
    limit: int = 20,
    offset: int = 0,
) -> PaginatedRestaurants:
    """List restaurants with optional filters and pagination."""
    stmt: Select[tuple[Restaurant]] = select(Restaurant)
    if city is not None:
        stmt = stmt.where(Restaurant.city == city)
    if cuisine is not None:
        stmt = stmt.where(Restaurant.cuisine.ilike(f"%{cuisine}%"))
    if min_rating is not None:
        stmt = stmt.where(Restaurant.rating >= min_rating)
    if is_open is not None:
        stmt = stmt.where(Restaurant.is_open.is_(is_open))
    if price_band is not None:
        stmt = stmt.where(Restaurant.price_band == price_band)

    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    rows = db.scalars(
        stmt.order_by(Restaurant.rating.desc(), Restaurant.id).limit(limit).offset(offset)
    ).all()
    return PaginatedRestaurants(
        total=total,
        limit=limit,
        offset=offset,
        items=[RestaurantOut.model_validate(r) for r in rows],
    )


def get_restaurant(db: Session, restaurant_id: str) -> RestaurantOut:
    """Fetch a single restaurant by dataset ID (e.g. R001)."""
    restaurant = db.get(Restaurant, restaurant_id)
    if restaurant is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Restaurant {restaurant_id} not found",
        )
    return RestaurantOut.model_validate(restaurant)


def get_restaurant_menu(
    db: Session,
    restaurant_id: str,
    *,
    limit: int = 50,
    offset: int = 0,
) -> PaginatedDishes:
    """Fetch paginated menu dishes for a restaurant."""
    if db.get(Restaurant, restaurant_id) is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Restaurant {restaurant_id} not found",
        )
    stmt = select(Dish).where(Dish.restaurant_id == restaurant_id)
    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    rows = db.scalars(stmt.order_by(Dish.id).limit(limit).offset(offset)).all()
    return PaginatedDishes(
        total=total,
        limit=limit,
        offset=offset,
        items=[DishOut.model_validate(d) for d in rows],
    )


def get_dish(db: Session, dish_id: str) -> DishOut:
    """Fetch a single dish by dataset ID (e.g. D0001)."""
    dish = db.get(Dish, dish_id)
    if dish is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Dish {dish_id} not found",
        )
    return DishOut.model_validate(dish)


def search_dishes(
    db: Session,
    *,
    city: str | None = None,
    cuisine: str | None = None,
    diet: str | None = None,
    veg_type: str | None = None,
    jain_friendly: bool | None = None,
    min_restaurant_rating: float | None = None,
    min_dish_rating: float | None = None,
    max_price: int | None = None,
    min_spice_level: int | None = None,
    max_spice_level: int | None = None,
    exclude_allergens: list[str] | None = None,
    max_eta_minutes: int | None = None,
    is_open: bool | None = None,
    q: str | None = None,
    dest_lat: float | None = None,
    dest_lng: float | None = None,
    limit: int = 20,
    offset: int = 0,
) -> PaginatedDishSearch:
    """Search dishes joined with restaurants across dietary, allergen, price, and ETA filters."""
    stmt = select(Dish, Restaurant).join(Restaurant, Dish.restaurant_id == Restaurant.id)

    if city is not None:
        stmt = stmt.where(Restaurant.city == city)
    if cuisine is not None:
        stmt = stmt.where(Restaurant.cuisine.ilike(f"%{cuisine}%"))
    if is_open is not None:
        stmt = stmt.where(Restaurant.is_open.is_(is_open))
    if min_restaurant_rating is not None:
        stmt = stmt.where(Restaurant.rating >= min_restaurant_rating)
    if min_dish_rating is not None:
        stmt = stmt.where(Dish.rating >= min_dish_rating)
    if max_price is not None:
        stmt = stmt.where(Dish.price <= max_price)
    if min_spice_level is not None:
        stmt = stmt.where(Dish.spice_level >= min_spice_level)
    if max_spice_level is not None:
        stmt = stmt.where(Dish.spice_level <= max_spice_level)
    if veg_type is not None:
        stmt = stmt.where(Dish.veg_type == veg_type)
    if jain_friendly is not None:
        stmt = stmt.where(Dish.jain_friendly.is_(jain_friendly))
    if diet == "veg":
        stmt = stmt.where(Dish.veg_type == "veg")
    elif diet == "eggetarian":
        stmt = stmt.where(Dish.veg_type.in_(["veg", "egg"]))
    elif diet == "jain":
        stmt = stmt.where(Dish.veg_type == "veg", Dish.jain_friendly.is_(True))
    if q is not None and q.strip():
        term = f"%{q.strip()}%"
        stmt = stmt.where(Dish.name.ilike(term) | Restaurant.name.ilike(term))

    rows = db.execute(stmt.order_by(Dish.rating.desc(), Dish.price.asc(), Dish.id)).all()

    excluded = {a.strip().lower() for a in (exclude_allergens or [])}
    coords = (
        (dest_lat, dest_lng)
        if dest_lat is not None and dest_lng is not None
        else (CITY_FALLBACK_COORDS[city] if city in CITY_FALLBACK_COORDS else None)
    )

    matched: list[DishSearchItemOut] = []
    for dish, restaurant in rows:
        if excluded and excluded.intersection(a.lower() for a in dish.allergens):
            continue
        eta: int | None = None
        if coords is not None:
            eta = calculate_eta_minutes(
                dish.prep_minutes,
                restaurant.latitude,
                restaurant.longitude,
                coords[0],
                coords[1],
            )
            if max_eta_minutes is not None and eta > max_eta_minutes:
                continue
        elif max_eta_minutes is not None:
            # Without destination coordinates, filter conservatively against city fallback coords.
            city_lat, city_lng = CITY_FALLBACK_COORDS[restaurant.city]
            eta = calculate_eta_minutes(
                dish.prep_minutes, restaurant.latitude, restaurant.longitude, city_lat, city_lng
            )
            if eta > max_eta_minutes:
                continue

        matched.append(
            DishSearchItemOut(
                dish=DishOut.model_validate(dish),
                restaurant_name=restaurant.name,
                city=restaurant.city,
                cuisine=restaurant.cuisine,
                restaurant_rating=restaurant.rating,
                is_open=restaurant.is_open,
                estimated_eta_minutes=eta,
            )
        )

    total = len(matched)
    return PaginatedDishSearch(
        total=total,
        limit=limit,
        offset=offset,
        items=matched[offset : offset + limit],
    )
