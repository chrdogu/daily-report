from __future__ import annotations

from datetime import date, datetime, timedelta
from pathlib import Path
from unittest.mock import MagicMock
from zoneinfo import ZoneInfo

import pytest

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
    cfg.atlassian_base_url = "https://co.atlassian.net"
    cfg.tz = ZoneInfo("Asia/Seoul")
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


def test_check_passes_for_zsh(  # type: ignore[no-untyped-def]
    mocker, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("SHELL", "/bin/zsh")
    monkeypatch.delenv("HISTTIMEFORMAT", raising=False)
    mocker.patch("daily_report.cli.load_config", return_value=_fake_config(tmp_path))
    assert run(argv=["--check"]) == 0


def test_check_fails_for_bash_without_histtimeformat(  # type: ignore[no-untyped-def]
    mocker, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("SHELL", "/bin/bash")
    monkeypatch.delenv("HISTTIMEFORMAT", raising=False)
    mocker.patch("daily_report.cli.load_config", return_value=_fake_config(tmp_path))

    exit_code = run(argv=["--check"])
    assert exit_code == 2
    out = capsys.readouterr().out
    assert "HISTTIMEFORMAT" in out


def test_check_passes_for_bash_with_histtimeformat(  # type: ignore[no-untyped-def]
    mocker, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("SHELL", "/bin/bash")
    monkeypatch.setenv("HISTTIMEFORMAT", "%Y-%m-%d %H:%M:%S ")
    mocker.patch("daily_report.cli.load_config", return_value=_fake_config(tmp_path))
    assert run(argv=["--check"]) == 0


def test_publish_payload_includes_meta_banner(mocker, tmp_path: Path) -> None:  # type: ignore[no-untyped-def]
    """publish로 넘어가는 markdown은 author banner가 prepend돼 있어야 한다."""
    cfg = _fake_config(tmp_path)
    mocker.patch("daily_report.cli.load_config", return_value=cfg)
    fake_collector = MagicMock()
    fake_collector.collect.return_value = CollectorResult(items=[], errors=[])
    fake_collector.name = "jira"
    mocker.patch("daily_report.cli._collectors", return_value=[fake_collector])
    mocker.patch(
        "daily_report.cli.run_ai",
        return_value=AiRunResult(ok=True, markdown="# 본문", error=None),
    )
    mocker.patch(
        "daily_report.cli.review_markdown",
        return_value=ReviewOutcome(ReviewDecision.APPROVED, "# 본문"),
    )
    publisher_mock = MagicMock()
    publisher_mock.publish.return_value = PublishResult(
        ok=True, page_id="3000", page_url="https://co/x", error=None
    )
    mocker.patch("daily_report.cli.ConfluencePublisher", return_value=publisher_mock)

    assert run(argv=[]) == 0
    md_arg = publisher_mock.publish.call_args.kwargs["markdown"]
    assert "작성자: 홍길동" in md_arg
    assert "# 본문" in md_arg
    # 같은 날(default)이므로 "보고 대상" 라벨은 없어야 한다.
    assert "보고 대상" not in md_arg


def test_publish_late_report_banner_marks_target_and_today(  # type: ignore[no-untyped-def]
    mocker, tmp_path: Path
) -> None:
    """--date로 어제 분 보고서를 만들면 banner에 보고 대상/작성일 모두 표시."""
    cfg = _fake_config(tmp_path)
    yesterday = (datetime.now(cfg.tz).date() - timedelta(days=1)).isoformat()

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
    publisher_mock.publish.return_value = PublishResult(
        ok=True, page_id="3000", page_url="https://co/x", error=None
    )
    mocker.patch("daily_report.cli.ConfluencePublisher", return_value=publisher_mock)

    assert run(argv=["--date", yesterday]) == 0
    md_arg = publisher_mock.publish.call_args.kwargs["markdown"]
    assert "보고 대상" in md_arg
    assert yesterday in md_arg
    assert "작성자: 홍길동" not in md_arg  # late-report banner는 작성/작성자가 합쳐진 형식
    assert "**작성자**: 홍길동" in md_arg


def test_late_report_prompt_carries_today_into_ai(mocker, tmp_path: Path) -> None:  # type: ignore[no-untyped-def]
    """--date YYYY-MM-DD 사용 시 build_prompt에 today가 함께 전달돼야 한다."""
    cfg = _fake_config(tmp_path)
    yesterday = (datetime.now(cfg.tz).date() - timedelta(days=1)).isoformat()

    mocker.patch("daily_report.cli.load_config", return_value=cfg)
    fake_collector = MagicMock()
    fake_collector.collect.return_value = CollectorResult(items=[], errors=[])
    fake_collector.name = "jira"
    mocker.patch("daily_report.cli._collectors", return_value=[fake_collector])
    build_prompt_spy = mocker.patch(
        "daily_report.cli.build_prompt",
        return_value="prompt",
    )
    mocker.patch(
        "daily_report.cli.run_ai",
        return_value=AiRunResult(ok=True, markdown="# r", error=None),
    )
    mocker.patch(
        "daily_report.cli.review_markdown",
        return_value=ReviewOutcome(ReviewDecision.APPROVED, "# r"),
    )
    publisher_mock = MagicMock()
    publisher_mock.publish.return_value = PublishResult(
        ok=True, page_id="x", page_url="u", error=None
    )
    mocker.patch("daily_report.cli.ConfluencePublisher", return_value=publisher_mock)

    run(argv=["--date", yesterday])

    call_kwargs = build_prompt_spy.call_args.kwargs
    assert call_kwargs["target_date"] == date.fromisoformat(yesterday)
    assert call_kwargs["today"] == datetime.now(cfg.tz).date()
