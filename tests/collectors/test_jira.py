from __future__ import annotations

from datetime import date
from unittest.mock import MagicMock

from daily_report.collectors.jira import JiraCollector


def _fake_config() -> MagicMock:
    cfg = MagicMock()
    cfg.atlassian_base_url = "https://co.atlassian.net"
    cfg.atlassian_user_email = "[email protected]"
    cfg.atlassian_api_token = "tok"
    cfg.jira_project_keys = []
    return cfg


def test_collect_returns_issues(mocker) -> None:  # type: ignore[no-untyped-def]
    fake_jira = MagicMock()
    fake_jira.jql.return_value = {
        "issues": [
            {
                "key": "PROJ-1",
                "fields": {
                    "summary": "Auth refactor",
                    "status": {"name": "In Progress"},
                    "updated": "2026-04-30T10:00:00.000+0000",
                },
            }
        ]
    }
    mocker.patch("daily_report.collectors.jira.Jira", return_value=fake_jira)

    collector = JiraCollector()
    result = collector.collect(target_date=date(2026, 4, 30), config=_fake_config())

    assert result.errors == []
    assert len(result.items) == 1
    assert "PROJ-1" in result.items[0].title
    assert "Auth refactor" in result.items[0].title
    assert result.items[0].url == "https://co.atlassian.net/browse/PROJ-1"


def test_collect_with_project_filter_uses_jql(mocker) -> None:  # type: ignore[no-untyped-def]
    fake_jira = MagicMock()
    fake_jira.jql.return_value = {"issues": []}
    mocker.patch("daily_report.collectors.jira.Jira", return_value=fake_jira)

    cfg = _fake_config()
    cfg.jira_project_keys = ["PROJ", "INFRA"]
    JiraCollector().collect(target_date=date(2026, 4, 30), config=cfg)

    jql_arg = fake_jira.jql.call_args.args[0]
    assert "project in (PROJ, INFRA)" in jql_arg
    assert "assignee = currentUser()" in jql_arg


def test_collect_uses_day_window_jql(mocker) -> None:  # type: ignore[no-untyped-def]
    """target_date 기준 [start, +1d) day-window가 JQL에 정확히 포함돼야 한다."""
    fake_jira = MagicMock()
    fake_jira.jql.return_value = {"issues": []}
    mocker.patch("daily_report.collectors.jira.Jira", return_value=fake_jira)

    JiraCollector().collect(target_date=date(2026, 4, 29), config=_fake_config())

    jql_arg = fake_jira.jql.call_args.args[0]
    assert 'updated >= "2026-04-29 00:00"' in jql_arg
    assert 'updated < "2026-04-30 00:00"' in jql_arg
    assert "updated >= -1d" not in jql_arg  # 옛 절대-1d 절은 사라져야 함
    assert "ORDER BY updated DESC" in jql_arg


def test_collect_day_window_handles_month_boundary(mocker) -> None:  # type: ignore[no-untyped-def]
    """월 경계에서도 day-window가 정확히 + 1일을 계산해야 한다."""
    fake_jira = MagicMock()
    fake_jira.jql.return_value = {"issues": []}
    mocker.patch("daily_report.collectors.jira.Jira", return_value=fake_jira)

    JiraCollector().collect(target_date=date(2026, 4, 30), config=_fake_config())

    jql_arg = fake_jira.jql.call_args.args[0]
    assert 'updated >= "2026-04-30 00:00"' in jql_arg
    assert 'updated < "2026-05-01 00:00"' in jql_arg


def test_collect_handles_api_error(mocker) -> None:  # type: ignore[no-untyped-def]
    fake_jira = MagicMock()
    fake_jira.jql.side_effect = RuntimeError("401 Unauthorized")
    mocker.patch("daily_report.collectors.jira.Jira", return_value=fake_jira)

    result = JiraCollector().collect(target_date=date(2026, 4, 30), config=_fake_config())

    assert result.items == []
    assert any("401" in e for e in result.errors)
