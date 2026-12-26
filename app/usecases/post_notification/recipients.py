"""Pick the agents and builders to notify: same city or within the radius, nearest first."""
from __future__ import annotations

from typing import Dict, Iterable, List, Optional, Tuple

from app.core.geo import GeoPoint, haversine_km
from app.domain.models import Professional

_CITY_ALIASES = {
    "bangalore": "bengaluru",
    "bombay": "mumbai",
    "madras": "chennai",
    "secunderabad": "hyderabad",
    "gurgaon": "gurugram",
    "new delhi": "delhi",
}


def normalize_city(city: Optional[str]) -> str:
    key = (city or "").strip().lower()
    return _CITY_ALIASES.get(key, key)


def select_recipients(
    professionals: Iterable[Professional],
    *,
    author_id: str,
    city: str,
    pin: Optional[GeoPoint],
    radius_km: float,
    max_recipients: int,
    leads_today: Dict[str, int],
    daily_limit: int,
) -> List[Tuple[Professional, Optional[float]]]:
    target_city = normalize_city(city)
    picked: List[Tuple[Professional, Optional[float]]] = []
    for pro in professionals:
        if pro.user_id == author_id or leads_today.get(pro.user_id, 0) >= daily_limit:
            continue
        distance = haversine_km(pin, pro.location) if pin and pro.location else None
        same_city = bool(target_city) and normalize_city(pro.city) == target_city
        nearby = distance is not None and distance <= radius_km
        if same_city or nearby:
            picked.append((pro, round(distance, 1) if distance is not None else None))
    picked.sort(key=lambda item: (item[1] is None, item[1] or 0.0, item[0].name.lower()))
    return picked[:max_recipients]
