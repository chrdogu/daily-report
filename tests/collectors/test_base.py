from __future__ import annotations

from datetime import date

from daily_report.collectors.base import (
    ActivityItem,
    Collector,
    CollectorResult,
    run_collector,
)


class _FakeOK:
    name = "fake"

    def collect(self, target_date: date, config: object) -> CollectorResult:
        return CollectorResult(
            items=[ActivityItem(source="fake", title="t", body="b")],
            errors=[],
        )


class _FakeFail:
    name = "fail"

    def collect(self, target_date: date, config: object) -> CollectorResult:
        raise RuntimeError("boom")


def test_activity_item_to_dict() -> None:
    item = ActivityItem(source="jira", title="ABC-1", body="...", url="https://x")
    d = item.to_dict()
    assert d == {"source": "jira", "title": "ABC-1", "body": "...", "url": "https://x"}


def test_collector_result_combines() -> None:
    a = CollectorResult(items=[ActivityItem("a", "t", "b")], errors=["e1"])
    b = CollectorResult(items=[ActivityItem("b", "t", "b")], errors=[])
    merged = a.merge(b)
    assert len(merged.items) == 2
    assert merged.errors == ["e1"]


def test_run_collector_catches_exception() -> None:
    res = run_collector(_FakeFail(), date(2026, 4, 30), config=None)
    assert res.items == []
    assert res.errors and "boom" in res.errors[0]


def test_run_collector_passes_through_success() -> None:
    res = run_collector(_FakeOK(), date(2026, 4, 30), config=None)
    assert len(res.items) == 1
    assert res.items[0].source == "fake"


def test_collector_protocol_is_satisfied() -> None:
    c: Collector = _FakeOK()
    assert c.name == "fake"
