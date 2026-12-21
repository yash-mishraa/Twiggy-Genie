from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.schemas.commerce import (
    DishOut,
    PaginatedDishes,
    PaginatedDishSearch,
    PaginatedRestaurants,
    RestaurantOut,
)
from app.services.catalog_service import (
    get_dish,
    get_restaurant,
    get_restaurant_menu,
    list_restaurants,
    search_dishes,
)

router = APIRouter(tags=["catalog"])


@router.get("/api/restaurants", response_model=PaginatedRestaurants)
def get_restaurants(
    city: str | None = None,
    cuisine: str | None = None,
    min_rating: float | None = Query(default=None, ge=0.0, le=5.0),
    is_open: bool | None = None,
    price_band: int | None = Query(default=None, ge=1, le=4),
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
) -> PaginatedRestaurants:
    """List restaurants with optional filters and pagination."""
    return list_restaurants(
        db,
        city=city,
        cuisine=cuisine,
        min_rating=min_rating,
        is_open=is_open,
        price_band=price_band,
        limit=limit,
        offset=offset,
    )


@router.get("/api/restaurants/search", response_model=PaginatedDishSearch)
def search_catalog(
    city: str | None = None,
    cuisine: str | None = None,
    diet: str | None = Query(default=None, pattern="^(veg|nonveg|jain|eggetarian)$"),
    veg_type: str | None = Query(default=None, pattern="^(veg|egg|nonveg)$"),
    jain_friendly: bool | None = None,
    min_restaurant_rating: float | None = Query(default=None, ge=0.0, le=5.0),
    min_dish_rating: float | None = Query(default=None, ge=0.0, le=5.0),
    max_price: int | None = Query(default=None, ge=0),
    min_spice_level: int | None = Query(default=None, ge=1, le=5),
    max_spice_level: int | None = Query(default=None, ge=1, le=5),
    exclude_allergens: list[str] | None = Query(default=None),
    max_eta_minutes: int | None = Query(default=None, ge=1),
    is_open: bool | None = None,
    q: str | None = None,
    dest_lat: float | None = Query(default=None, ge=-90.0, le=90.0),
    dest_lng: float | None = Query(default=None, ge=-180.0, le=180.0),
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
) -> PaginatedDishSearch:
    """Search dishes and restaurants by diet, allergens, price, rating, spice, and ETA."""
    return search_dishes(
        db,
        city=city,
        cuisine=cuisine,
        diet=diet,
        veg_type=veg_type,
        jain_friendly=jain_friendly,
        min_restaurant_rating=min_restaurant_rating,
        min_dish_rating=min_dish_rating,
        max_price=max_price,
        min_spice_level=min_spice_level,
        max_spice_level=max_spice_level,
        exclude_allergens=exclude_allergens,
        max_eta_minutes=max_eta_minutes,
        is_open=is_open,
        q=q,
        dest_lat=dest_lat,
        dest_lng=dest_lng,
        limit=limit,
        offset=offset,
    )


@router.get("/api/restaurants/{restaurant_id}", response_model=RestaurantOut)
def get_restaurant_detail(
    restaurant_id: str,
    db: Session = Depends(get_db),
) -> RestaurantOut:
    """Get a single restaurant by ID (e.g. R001)."""
    return get_restaurant(db, restaurant_id)


@router.get("/api/restaurants/{restaurant_id}/menu", response_model=PaginatedDishes)
def get_menu(
    restaurant_id: str,
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
) -> PaginatedDishes:
    """Get paginated menu dishes for a restaurant."""
    return get_restaurant_menu(db, restaurant_id, limit=limit, offset=offset)


@router.get("/api/dishes/{dish_id}", response_model=DishOut)
def get_dish_detail(dish_id: str, db: Session = Depends(get_db)) -> DishOut:
    """Get a single dish by ID (e.g. D0001)."""
    return get_dish(db, dish_id)
