"""Domain constants shared across services and validation."""

SUPPORTED_CITIES: frozenset[str] = frozenset(
    {"Bengaluru", "Mumbai", "Delhi", "Hyderabad", "Chennai", "Pune"}
)

# Deterministic city-center coordinates used as fallback evaluation delivery locations.
CITY_FALLBACK_COORDS: dict[str, tuple[float, float]] = {
    "Bengaluru": (12.9716, 77.5946),
    "Mumbai": (19.0760, 72.8777),
    "Delhi": (28.6139, 77.2090),
    "Hyderabad": (17.3850, 78.4867),
    "Chennai": (13.0827, 80.2707),
    "Pune": (18.5204, 73.8567),
}

SUPPORTED_DIETS: frozenset[str] = frozenset({"veg", "nonveg", "jain", "eggetarian"})

SUPPORTED_ALLERGENS: frozenset[str] = frozenset(
    {"gluten", "tree_nut", "peanut", "soy", "dairy", "egg", "shellfish"}
)

# Delivery ETA model constants (deterministic, no live traffic).
URBAN_DELIVERY_SPEED_KMH: float = 25.0
PICKUP_HANDOFF_BUFFER_MINUTES: int = 5
EARTH_RADIUS_KM: float = 6371.0

# High-value order confirmation threshold (INR) enforced in M3.
HIGH_VALUE_ORDER_THRESHOLD_INR: int = 2000
CONFIRMATION_TTL_MINUTES: int = 5

# Order lifecycle states and allowed transitions.
ORDER_STATUS_PLACED = "PLACED"
ORDER_STATUS_ACCEPTED = "ACCEPTED"
ORDER_STATUS_PREPARING = "PREPARING"
ORDER_STATUS_OUT_FOR_DELIVERY = "OUT_FOR_DELIVERY"
ORDER_STATUS_DELIVERED = "DELIVERED"
ORDER_STATUS_CANCELLED = "CANCELLED"

ALLOWED_ORDER_TRANSITIONS: dict[str, frozenset[str]] = {
    ORDER_STATUS_PLACED: frozenset({ORDER_STATUS_ACCEPTED, ORDER_STATUS_CANCELLED}),
    ORDER_STATUS_ACCEPTED: frozenset({ORDER_STATUS_PREPARING, ORDER_STATUS_CANCELLED}),
    ORDER_STATUS_PREPARING: frozenset({ORDER_STATUS_OUT_FOR_DELIVERY}),
    ORDER_STATUS_OUT_FOR_DELIVERY: frozenset({ORDER_STATUS_DELIVERED}),
    ORDER_STATUS_DELIVERED: frozenset(),
    ORDER_STATUS_CANCELLED: frozenset(),
}

CANCELLABLE_ORDER_STATUSES: frozenset[str] = frozenset(
    {ORDER_STATUS_PLACED, ORDER_STATUS_ACCEPTED}
)
