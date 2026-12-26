"""Rule-based reader used when no LLM key is set, and as the LLM's fallback."""
from __future__ import annotations

import re
from typing import Optional

from app.adapters.geo.gazetteer import GazetteerGeocoder
from app.domain.enums import PostCategory
from app.domain.models import PostReading, PostSnapshot
from app.usecases.post_notification.privacy import scrub_contact_details

_SELL = re.compile(
    r"\b(sell|selling|for sale|on sale|resale|bechna|bechni|bech raha|bech rahi)\b|(बेचना|बिक्री)", re.IGNORECASE
)
_RENT = re.compile(
    r"\b(rent|rental|renting|tenant|to[- ]let|lease|kiraya|kiraye)\b|(किराया|किराये|लीज)", re.IGNORECASE
)
_INVEST = re.compile(r"\b(invest|investment|investing|roi|rental yield)\b|(निवेश)", re.IGNORECASE)
_BUY = re.compile(
    r"\b(buy|buying|purchase|purchasing|kharid\w*|lena hai|leni hai|looking for|need|want|first home)\b"
    r"|(खरीद|चाहिए|लेना है)",
    re.IGNORECASE,
)
_PROPERTY = re.compile(
    r"\b(flat|flats|apartment|\d\s*bhk|bhk|villa|house|home|plot|land|property|office space|shop|commercial)\b"
    r"|(फ्लैट|मकान|प्लॉट|घर)",
    re.IGNORECASE,
)
_SKIP_TYPES = {"POLL", "CREATE_POLL", "PROPERTY_POLL", "PROPERTY_REVIEW", "LOCALITY_REVIEW", "REVIEW"}
_BHK = re.compile(r"\b(\d)\s*(?:bhk|bk|bedroom)\b", re.IGNORECASE)
_CR = re.compile(r"(\d+(?:\.\d+)?)\s*(?:cr|crore|crores|करोड़)\b", re.IGNORECASE)
_LAKH = re.compile(r"(\d+(?:\.\d+)?)\s*(?:lakh|lakhs|lac|lacs|लाख)", re.IGNORECASE)
_K = re.compile(r"(\d+(?:\.\d+)?)\s*(?:k|thousand)\b", re.IGNORECASE)
_UNDER = re.compile(r"\b(under|below|upto|up to|ke under|max|within)\b", re.IGNORECASE)
_CITY = re.compile(r"\b(hyderabad|mumbai|bengaluru|bangalore|pune|chennai|delhi|noida|gurugram)\b", re.IGNORECASE)

_PHRASE = {
    PostCategory.SELL: "Selling",
    PostCategory.BUY: "Looking to buy",
    PostCategory.RENT: "Rental",
    PostCategory.INVEST: "Looking to invest in",
}


def category_of(post: PostSnapshot) -> Optional[PostCategory]:
    if (post.post_type or "").upper() in _SKIP_TYPES:
        return None
    text = post.text
    if not _PROPERTY.search(text):
        return None
    if _SELL.search(text):
        return PostCategory.SELL
    if _RENT.search(text):
        return PostCategory.RENT
    if _INVEST.search(text):
        return PostCategory.INVEST
    if _BUY.search(text):
        return PostCategory.BUY
    return None


def budget_label(text: str) -> Optional[str]:
    prefix = "under " if _UNDER.search(text) else ""
    for pattern, unit in ((_CR, "crore"), (_LAKH, "lakh")):
        match = pattern.search(text)
        if match:
            return f"{prefix}₹{match.group(1)} {unit}"
    match = _K.search(text)
    if match and _RENT.search(text):
        return f"{prefix}₹{match.group(1)}k per month"
    return None


def summary_for(category: PostCategory, bhk: Optional[int], place: str, budget: Optional[str]) -> str:
    what = f"a {bhk} BHK" if bhk else "a property"
    where = f" in {place}" if place else ""
    line = f"{_PHRASE[category]} {what}{where}"
    if budget:
        line += f", budget {budget}"
    return scrub_contact_details(line + ".")


class HeuristicPostAnalyzer:
    def __init__(self, geocoder: Optional[GazetteerGeocoder] = None):
        self._geo = geocoder or GazetteerGeocoder()

    async def analyze(self, post: PostSnapshot) -> PostReading:
        category = category_of(post)
        if category is None:
            return PostReading(category=None)
        text = post.text
        place = self._geo.find_place_in_text(text) or self._geo.find_place_in_text(post.location_label)
        city = self._city(text, post.location_label)
        bhk_match = _BHK.search(text)
        bhk = int(bhk_match.group(1)) if bhk_match else None
        budget = budget_label(text)
        return PostReading(
            category=category,
            place_name=place,
            city=city,
            bhk=bhk,
            budget_label=budget,
            summary=summary_for(category, bhk, _join(place, city), budget),
            source="heuristic",
        )

    @staticmethod
    def _city(text: str, location_label: str) -> Optional[str]:
        match = _CITY.search(text) or _CITY.search(location_label or "")
        if not match:
            return None
        city = match.group(1).title()
        return "Bengaluru" if city == "Bangalore" else city


def _join(place: Optional[str], city: Optional[str]) -> str:
    if place and city and city.lower() not in place.lower() and place.lower() != city.lower():
        return f"{place}, {city}"
    return place or city or ""
