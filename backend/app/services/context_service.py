import time
from dataclasses import dataclass
from datetime import datetime
from typing import Protocol
from zoneinfo import ZoneInfo

import httpx

from app.core.config import settings

_CITY_TIMEZONES: dict[str, str] = {
    "Bengaluru": "Asia/Kolkata",
    "Mumbai": "Asia/Kolkata",
    "Delhi": "Asia/Kolkata",
    "Hyderabad": "Asia/Kolkata",
    "Chennai": "Asia/Kolkata",
    "Pune": "Asia/Kolkata",
}


@dataclass(frozen=True)
class WeatherContext:
    """Normalized optional weather summary."""

    condition: str
    temperature_c: float
    suggestion_hint: str


class WeatherProvider(Protocol):
    """Abstraction for fetching optional local weather."""

    def get_weather(self, latitude: float, longitude: float) -> WeatherContext | None: ...


class OpenMeteoWeatherProvider:
    """Cached, bounded-timeout weather provider with graceful fallback."""

    def __init__(self) -> None:
        self._cache: dict[tuple[float, float], tuple[float, WeatherContext]] = {}

    def get_weather(self, latitude: float, longitude: float) -> WeatherContext | None:
        if not settings.weather_provider_enabled:
            return None
        key = (round(latitude, 2), round(longitude, 2))
        now_mono = time.monotonic()
        cached = self._cache.get(key)
        if cached is not None and (now_mono - cached[0]) < settings.weather_cache_ttl_seconds:
            return cached[1]

        try:
            params: dict[str, str | float] = {
                "latitude": latitude,
                "longitude": longitude,
                "current": "temperature_2m,weather_code",
            }
            if settings.weather_api_key:
                params["apikey"] = settings.weather_api_key
            with httpx.Client(timeout=settings.weather_timeout_seconds) as client:
                resp = client.get(settings.weather_base_url, params=params)
                resp.raise_for_status()
                current = resp.json().get("current", {})
                temp = float(current["temperature_2m"])
                code = int(current["weather_code"])
        except Exception:
            return None

        ctx = classify_weather(code, temp)
        self._cache[key] = (now_mono, ctx)
        return ctx


_default_weather_provider: WeatherProvider = OpenMeteoWeatherProvider()


def set_weather_provider(provider: WeatherProvider) -> None:
    """Override weather provider (used in deterministic tests)."""
    global _default_weather_provider
    _default_weather_provider = provider


def classify_weather(weather_code: int, temperature_c: float) -> WeatherContext:
    """Map WMO weather code + temperature into a soft food-suggestion hint."""
    if weather_code >= 51:
        return WeatherContext(
            condition="rainy",
            temperature_c=temperature_c,
            suggestion_hint="warm meals, soups, or hot beverages",
        )
    if temperature_c >= 32.0:
        return WeatherContext(
            condition="hot",
            temperature_c=temperature_c,
            suggestion_hint="lighter meals and cooling drinks or desserts",
        )
    if temperature_c <= 18.0:
        return WeatherContext(
            condition="cool",
            temperature_c=temperature_c,
            suggestion_hint="warm, comforting dishes",
        )
    return WeatherContext(
        condition="pleasant",
        temperature_c=temperature_c,
        suggestion_hint="balanced everyday favourites",
    )


def get_meal_period(city: str, now_utc: datetime | None = None) -> tuple[str, str]:
    """Return (local_time_str, meal_period_description) using the city's IANA timezone."""
    tz_name = _CITY_TIMEZONES.get(city, "Asia/Kolkata")
    tz = ZoneInfo(tz_name)
    local_dt = (now_utc or datetime.now(tz)).astimezone(tz)
    hour_min = local_dt.hour * 60 + local_dt.minute
    if 300 <= hour_min < 690:
        period = "morning (breakfast / lighter options)"
    elif 690 <= hour_min < 960:
        period = "afternoon (lunch)"
    elif 960 <= hour_min < 1140:
        period = "evening (snacks / tea-time)"
    elif 1140 <= hour_min < 1380:
        period = "night (dinner)"
    else:
        period = "late night (light / quick meals)"
    return local_dt.strftime("%H:%M %Z"), period


def build_time_weather_context(
    city: str,
    latitude: float | None = None,
    longitude: float | None = None,
    now_utc: datetime | None = None,
) -> str:
    """Build non-authoritative time and optional weather context lines."""
    local_time_str, period = get_meal_period(city, now_utc=now_utc)
    lines = [f"- Local time ({city}): {local_time_str} — {period}"]
    if latitude is not None and longitude is not None:
        weather = _default_weather_provider.get_weather(latitude, longitude)
        if weather is not None:
            lines.append(
                f"- Local weather ({city}): {weather.condition}, "
                f"{weather.temperature_c:.0f}°C ({weather.suggestion_hint})"
            )
    return "\n".join(lines)
