from __future__ import annotations

import logging
import time
from dataclasses import asdict, dataclass, field
from datetime import date
from typing import Any, Protocol


logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class ActivityItem:
    source: str
    title: str
    body: str
    url: str | None = None
    extra: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        d = asdict(self)
        if not d["extra"]:
            d.pop("extra")
        if d["url"] is None:
            d.pop("url")
        return d


@dataclass(frozen=True, slots=True)
class CollectorResult:
    items: list[ActivityItem]
    errors: list[str]
    duration_ms: int = 0

    def merge(self, other: "CollectorResult") -> "CollectorResult":
        return CollectorResult(
            items=[*self.items, *other.items],
            errors=[*self.errors, *other.errors],
            duration_ms=self.duration_ms + other.duration_ms,
        )


class Collector(Protocol):
    name: str

    def collect(self, target_date: date, config: Any) -> CollectorResult: ...


def run_collector(collector: Collector, target_date: date, config: Any) -> CollectorResult:
    """예외를 errors로 변환하고 duration을 측정."""
    start = time.monotonic()
    try:
        result = collector.collect(target_date, config)
    except Exception as exc:  # noqa: BLE001
        logger.exception("collector %s failed", collector.name)
        return CollectorResult(
            items=[],
            errors=[f"{collector.name}: {type(exc).__name__}: {exc}"],
            duration_ms=int((time.monotonic() - start) * 1000),
        )
    return CollectorResult(
        items=result.items,
        errors=result.errors,
        duration_ms=int((time.monotonic() - start) * 1000),
    )
