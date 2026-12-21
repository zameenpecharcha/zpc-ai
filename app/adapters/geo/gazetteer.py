from __future__ import annotations

import re
from collections import defaultdict
from typing import Dict, List, Optional

from app.adapters.geo.gazetteer_data import ALIASES, CITY_CENTERS, PLACES
from app.core.geo import GeoPoint
from app.ports.geocoder import GeocodeCandidate, GeocodeResult


def _norm(value: str) -> str:
    return re.sub(r"\s+", " ", (value or "").strip().lower())


class GazetteerGeocoder:
    def __init__(self) -> None:
        self._by_locality: Dict[str, List[GeocodeCandidate]] = defaultdict(list)
        self._cities = {_norm(city): city for city in CITY_CENTERS}
        for locality, city, lat, lng in PLACES:
            candidate = GeocodeCandidate(
                locality=locality,
                city=city,
                point=GeoPoint(lat, lng),
                label=f"{locality}, {city}",
            )
            self._by_locality[_norm(locality)].append(candidate)
        for alias, locality in ALIASES.items():
            key = _norm(alias)
            if key not in self._by_locality:
                self._by_locality[key] = list(self._by_locality.get(_norm(locality), []))

    def known_locality_names(self) -> List[str]:
        names = {item.locality for group in self._by_locality.values() for item in group}
        names.update(ALIASES.keys())
        return sorted(names, key=len, reverse=True)

    def find_place_in_text(self, text: str) -> Optional[str]:
        blob = _norm(text)
        if not blob:
            return None
        for name in self.known_locality_names():
            token = _norm(name)
            if token and re.search(rf"(?<!\w){re.escape(token)}(?!\w)", blob):
                return ALIASES.get(token, name if name[0].isupper() else ALIASES.get(token, name))
        for city_key, city in self._cities.items():
            if re.search(rf"(?<!\w){re.escape(city_key)}(?!\w)", blob):
                return city
        return None

    def geocode(self, place_name: str, city: Optional[str] = None) -> GeocodeResult:
        raw = (place_name or "").strip()
        if not raw:
            return GeocodeResult(failed=True, reason="empty place")
        locality_part, city_part = raw, city
        if "," in raw and not city:
            left, right = raw.split(",", 1)
            locality_part, city_part = left.strip(), right.strip()
        key = _norm(ALIASES.get(_norm(locality_part), locality_part))
        matches = list(self._by_locality.get(key) or [])
        if not matches and _norm(locality_part) in self._cities:
            city_name = self._cities[_norm(locality_part)]
            lat, lng = CITY_CENTERS[city_name]
            candidate = GeocodeCandidate(locality=city_name, city=city_name, point=GeoPoint(lat, lng), label=city_name)
            return GeocodeResult(resolved=candidate)
        if city_part:
            city_key = _norm(city_part)
            matches = [item for item in matches if _norm(item.city) == city_key]
            if not matches:
                return GeocodeResult(failed=True, reason="place not found in that city")
        if not matches:
            return GeocodeResult(failed=True, reason="place not found")
        cities = {item.city for item in matches}
        if len(cities) > 1:
            return GeocodeResult(ambiguous=matches)
        return GeocodeResult(resolved=matches[0])
