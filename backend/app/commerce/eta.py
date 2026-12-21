import math

from app.core.constants import (
    EARTH_RADIUS_KM,
    PICKUP_HANDOFF_BUFFER_MINUTES,
    URBAN_DELIVERY_SPEED_KMH,
)


def haversine_km(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    """Compute great-circle distance in kilometers between two WGS84 coordinates."""
    phi1 = math.radians(lat1)
    phi2 = math.radians(lat2)
    d_phi = math.radians(lat2 - lat1)
    d_lambda = math.radians(lng2 - lng1)

    a = (
        math.sin(d_phi / 2.0) ** 2
        + math.cos(phi1) * math.cos(phi2) * math.sin(d_lambda / 2.0) ** 2
    )
    c = 2.0 * math.atan2(math.sqrt(a), math.sqrt(1.0 - a))
    return EARTH_RADIUS_KM * c


def travel_minutes(distance_km: float) -> int:
    """Deterministic travel time from distance at constant urban speed plus handoff buffer."""
    ride_minutes = math.ceil((distance_km / URBAN_DELIVERY_SPEED_KMH) * 60.0)
    return ride_minutes + PICKUP_HANDOFF_BUFFER_MINUTES


def calculate_eta_minutes(
    prep_minutes: int,
    restaurant_lat: float,
    restaurant_lng: float,
    dest_lat: float,
    dest_lng: float,
) -> int:
    """Deterministic delivery ETA: max dish prep time + distance-based travel time."""
    distance = haversine_km(restaurant_lat, restaurant_lng, dest_lat, dest_lng)
    return prep_minutes + travel_minutes(distance)
