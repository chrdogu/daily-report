from __future__ import annotations

from datetime import date
from pathlib import Path
from unittest.mock import MagicMock

from daily_report.cli import build_parser, run
from daily_report.collectors.base import ActivityItem, CollectorResult
from daily_report.generator.ai_runner import AiRunResult
from daily_report.publisher.confluence import PublishResult
from daily_report.review.cli_review import ReviewDecision, ReviewOutcome


def _fake_config(tmp_path: Path) -> MagicMock:
    cfg = MagicMock()
    cfg.user_display_name = "홍길동"
    cfg.report_language = "ko"
    cfg.data_dir = tmp_path
    cfg.ai_cli = "claude"
    cfg.ai_cli_prompt_flag = "-p"
    cfg.log_level = "INFO"
    return cfg


def test_parser_default_action() -> None:
    args = build_parser().parse_args([])
    assert args.dry_run is False
    assert args.collect_only is False
    assert args.regenerate is False
    assert args.check is False


def test_parser_with_date() -> None:
    args = build_parser().parse_args(["--date", "2026-04-29"])
    assert args.date == date(2026, 4, 29)


def test_run_happy_path(mocker, tmp_path: Path) -> None:  # type: ignore[no-untyped-def]
    cfg = _fake_config(tmp_path)
    mocker.patch("daily_report.cli.load_config", return_value=cfg)
    fake_collector = MagicMock(name="c")
    fake_collector.collect.return_value = CollectorResult(
        items=[ActivityItem("jira", "X", "y")], errors=[]
    )
    fake_collector.name = "jira"
    mocker.patch("daily_report.cli._collectors", return_value=[fake_collector])
    mocker.patch(
        "daily_report.cli.run_ai",
        return_value=AiRunResult(ok=True, markdown="# 보고서", error=None),
    )
    mocker.patch(
        "daily_report.cli.review_markdown",
        return_value=ReviewOutcome(ReviewDecision.APPROVED, "# 보고서"),
    )
    publisher_mock = MagicMock()
    publisher_mock.publish.return_value = PublishResult(
        ok=True, page_id="3000", page_url="https://co/x", error=None
    )
    mocker.patch("daily_report.cli.ConfluencePublisher", return_value=publisher_mock)

    exit_code = run(argv=[])
    assert exit_code == 0
    assert publisher_mock.publish.called


def test_run_cancelled_does_not_publish(mocker, tmp_path: Path) -> None:  # type: ignore[no-untyped-def]
    cfg = _fake_config(tmp_path)
    mocker.patch("daily_report.cli.load_config", return_value=cfg)
    fake_collector = MagicMock()
    fake_collector.collect.return_value = CollectorResult(items=[], errors=[])
    fake_collector.name = "jira"
    mocker.patch("daily_report.cli._collectors", return_value=[fake_collector])
    mocker.patch(
        "daily_report.cli.run_ai",
        return_value=AiRunResult(ok=True, markdown="# r", error=None),
    )
    mocker.patch(
        "daily_report.cli.review_markdown",
        return_value=ReviewOutcome(ReviewDecision.CANCELLED, "# r"),
    )
    publisher_mock = MagicMock()
    mocker.patch("daily_report.cli.ConfluencePublisher", return_value=publisher_mock)

    exit_code = run(argv=[])
    assert exit_code == 0
    assert not publisher_mock.publish.called


def test_run_dry_run_skips_publish(mocker, tmp_path: Path) -> None:  # type: ignore[no-untyped-def]
    cfg = _fake_config(tmp_path)
    mocker.patch("daily_report.cli.load_config", return_value=cfg)
    fake_collector = MagicMock()
    fake_collector.collect.return_value = CollectorResult(items=[], errors=[])
    fake_collector.name = "jira"
    mocker.patch("daily_report.cli._collectors", return_value=[fake_collector])
    mocker.patch(
        "daily_report.cli.run_ai",
        return_value=AiRunResult(ok=True, markdown="# r", error=None),
    )
    mocker.patch(
        "daily_report.cli.review_markdown",
        return_value=ReviewOutcome(ReviewDecision.APPROVED, "# r"),
    )
    publisher_mock = MagicMock()
    mocker.patch("daily_report.cli.ConfluencePublisher", return_value=publisher_mock)

    exit_code = run(argv=["--dry-run"])
    assert exit_code == 0
    assert not publisher_mock.publish.called
