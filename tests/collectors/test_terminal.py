from __future__ import annotations

from datetime import date, datetime, timezone
from pathlib import Path

from daily_report.collectors.terminal import (
    TerminalCollector,
    parse_bash_history,
    parse_fish_history,
    parse_zsh_history,
)


def test_parse_zsh_extended_history(fixtures_dir: Path) -> None:
    raw = (fixtures_dir / "zsh_history.txt").read_text(encoding="utf-8")
    entries = parse_zsh_history(raw)
    assert len(entries) == 4
    assert entries[0].command == "ls -la"
    assert entries[0].timestamp == datetime.fromtimestamp(1761825600, tz=timezone.utc)


def test_parse_bash_history_no_timestamps(fixtures_dir: Path) -> None:
    raw = (fixtures_dir / "bash_history.txt").read_text(encoding="utf-8")
    entries = parse_bash_history(raw)
    assert [e.command for e in entries] == ["ls -la", "git status", "pytest -v"]
    assert all(e.timestamp is None for e in entries)


def test_parse_fish_yaml_history(fixtures_dir: Path) -> None:
    raw = (fixtures_dir / "fish_history.txt").read_text(encoding="utf-8")
    entries = parse_fish_history(raw)
    assert [e.command for e in entries] == ["ls -la", "git status", "pytest -v"]
    assert entries[0].timestamp is not None


def test_collector_filters_by_date_and_redacts(fixtures_dir: Path, tmp_path: Path) -> None:
    target = date(2025, 10, 30)  # 1761825600 = 2025-10-30 12:00 UTC, safe across timezones
    history = tmp_path / ".zsh_history"
    history.write_text((fixtures_dir / "zsh_history.txt").read_text(), encoding="utf-8")

    collector = TerminalCollector(history_path=history, shell="zsh")
    result = collector.collect(target_date=target, config=None)

    assert result.errors == []
    bodies = " ".join(item.body for item in result.items)
    assert "AKIAIOSFODNN7EXAMPLE" not in bodies
    assert "[REDACTED:aws_access_key]" in bodies
    assert "ls -la" in bodies


def test_collector_handles_missing_file(tmp_path: Path) -> None:
    collector = TerminalCollector(history_path=tmp_path / "nope", shell="zsh")
    result = collector.collect(target_date=date(2026, 4, 30), config=None)
    assert result.items == []
    assert any("nope" in e or "not found" in e for e in result.errors)
