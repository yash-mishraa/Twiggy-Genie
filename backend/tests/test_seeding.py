from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.catalog import Dish, Restaurant
from app.services.seed_service import seed_catalog


def test_seeded_counts_and_referential_integrity(db_session: Session) -> None:
    rest_count = db_session.scalar(select(func.count()).select_from(Restaurant))
    dish_count = db_session.scalar(select(func.count()).select_from(Dish))
    assert rest_count == 120
    assert dish_count == 3000

    orphan_count = db_session.scalar(
        select(func.count())
        .select_from(Dish)
        .outerjoin(Restaurant, Dish.restaurant_id == Restaurant.id)
        .where(Restaurant.id.is_(None))
    )
    assert orphan_count == 0


def test_seeder_is_idempotent(db_session: Session) -> None:
    stats = seed_catalog(db_session)
    assert stats.restaurants_inserted == 0
    assert stats.restaurants_updated == 0
    assert stats.restaurants_unchanged == 120
    assert stats.dishes_inserted == 0
    assert stats.dishes_updated == 0
    assert stats.dishes_unchanged == 3000
