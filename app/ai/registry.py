"""Registry so later AI features plug in without rewriting the platform."""
from __future__ import annotations

from typing import Dict, Iterable, Optional, Protocol


class AiUseCase(Protocol):
    name: str

    def handles_event(self, event_type: str) -> bool:
        ...


class UseCaseRegistry:
    def __init__(self) -> None:
        self._items: Dict[str, AiUseCase] = {}

    def register(self, use_case: AiUseCase) -> None:
        self._items[use_case.name] = use_case

    def get(self, name: str) -> Optional[AiUseCase]:
        return self._items.get(name)

    def all(self) -> Iterable[AiUseCase]:
        return self._items.values()

    def for_event(self, event_type: str) -> Iterable[AiUseCase]:
        return [item for item in self._items.values() if item.handles_event(event_type)]


registry = UseCaseRegistry()
