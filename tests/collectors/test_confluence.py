from __future__ import annotations

from datetime import date
from unittest.mock import MagicMock

from daily_report.collectors.confluence import ConfluenceCollector


def _fake_config() -> MagicMock:
    cfg = MagicMock()
    cfg.atlassian_base_url = "https://co.atlassian.net"
    cfg.atlassian_user_email = "[email protected]"
    cfg.atlassian_api_token = "tok"
    return cfg


def test_collect_returns_pages(mocker) -> None:  # type: ignore[no-untyped-def]
    fake = MagicMock()
    fake.cql.return_value = {
        "results": [
            {
                "content": {
                    "id": "1001",
                    "title": "API auth guide",
                    "_links": {"webui": "/spaces/D/pages/1001"},
                },
                "lastModified": "2026-04-30T09:00:00.000Z",
            }
        ]
    }
    mocker.patch("daily_report.collectors.confluence.Confluence", return_value=fake)

    collector = ConfluenceCollector()
    result = collector.collect(target_date=date(2026, 4, 30), config=_fake_config())

    assert result.errors == []
    assert len(result.items) == 1
    assert result.items[0].title == "API auth guide"
    assert "/spaces/D/pages/1001" in (result.items[0].url or "")


def test_collect_handles_no_results(mocker) -> None:  # type: ignore[no-untyped-def]
    fake = MagicMock()
    fake.cql.return_value = {"results": []}
    mocker.patch("daily_report.collectors.confluence.Confluence", return_value=fake)

    result = ConfluenceCollector().collect(target_date=date(2026, 4, 30), config=_fake_config())
    assert result.items == []
    assert result.errors == []


def test_collect_uses_day_window_cql(mocker) -> None:  # type: ignore[no-untyped-def]
    """target_date 기준 [start, +1d) day-window가 CQL에 정확히 포함돼야 한다."""
    fake = MagicMock()
    fake.cql.return_value = {"results": []}
    mocker.patch("daily_report.collectors.confluence.Confluence", return_value=fake)

    ConfluenceCollector().collect(target_date=date(2026, 4, 29), config=_fake_config())

    cql_arg = fake.cql.call_args.args[0]
    assert 'lastModified >= "2026-04-29 00:00"' in cql_arg
    assert 'lastModified < "2026-04-30 00:00"' in cql_arg


def test_collect_day_window_handles_month_boundary(mocker) -> None:  # type: ignore[no-untyped-def]
    fake = MagicMock()
    fake.cql.return_value = {"results": []}
    mocker.patch("daily_report.collectors.confluence.Confluence", return_value=fake)

    ConfluenceCollector().collect(target_date=date(2026, 4, 30), config=_fake_config())

    cql_arg = fake.cql.call_args.args[0]
    assert 'lastModified >= "2026-04-30 00:00"' in cql_arg
    assert 'lastModified < "2026-05-01 00:00"' in cql_arg


def test_collect_handles_api_error(mocker) -> None:  # type: ignore[no-untyped-def]
    fake = MagicMock()
    fake.cql.side_effect = RuntimeError("403 Forbidden")
    mocker.patch("daily_report.collectors.confluence.Confluence", return_value=fake)

    result = ConfluenceCollector().collect(target_date=date(2026, 4, 30), config=_fake_config())
    assert result.items == []
    assert any("403" in e for e in result.errors)
