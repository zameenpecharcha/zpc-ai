from __future__ import annotations

from dataclasses import dataclass, field
from typing import List, Optional, Protocol

from app.core.geo import GeoPoint


@dataclass
class GeocodeCandidate:
    locality: str
    city: str
    point: GeoPoint
    label: str = ""


@dataclass
class GeocodeResult:
    resolved: Optional[GeocodeCandidate] = None
    ambiguous: List[GeocodeCandidate] = field(default_factory=list)
    failed: bool = False
    reason: str = ""

    @property
    def needs_city(self) -> bool:
        return bool(self.ambiguous) and self.resolved is None and not self.failed


class Geocoder(Protocol):
    def geocode(self, place_name: str, city: Optional[str] = None) -> GeocodeResult:
        ...
