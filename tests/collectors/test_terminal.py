from __future__ import annotations

import json
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace
from zoneinfo import ZoneInfo

from daily_report.collectors.terminal import (
    TerminalCollector,
    _hash_command,
    parse_bash_history,
    parse_fish_history,
    parse_zsh_history,
)


def _config_with_tz(tz: str = "Asia/Seoul") -> SimpleNamespace:
    return SimpleNamespace(tz=ZoneInfo(tz))


def test_parse_zsh_extended_history(fixtures_dir: Path) -> None:
    raw = (fixtures_dir / "zsh_history.txt").read_text(encoding="utf-8")
    entries = parse_zsh_history(raw)
    assert len(entries) == 4
    assert entries[0].command == "ls -la"
    assert entries[0].timestamp == datetime.fromtimestamp(1761825600, tz=UTC)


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


def test_first_run_limits_to_recent_n(tmp_path: Path) -> None:
    """state file 없으면 최근 N개만 포함한다 (bash history는 timestamp 없어 모두 today)."""
    history = tmp_path / ".bash_history"
    history.write_text("\n".join(f"echo {i}" for i in range(200)) + "\n", encoding="utf-8")

    collector = TerminalCollector(
        history_path=history,
        shell="bash",
        state_path=tmp_path / "state.json",
        first_run_limit=50,
    )
    result = collector.collect(target_date=date.today(), config=None)

    assert result.errors == []
    assert len(result.items) == 1
    body = result.items[0].body
    assert body.count("\n") == 49  # 50 lines = 49 newlines
    assert "echo 199" in body  # latest
    assert "echo 150" in body  # boundary
    assert "echo 149" not in body  # cut off
    assert "echo 0" not in body


def test_first_run_creates_state_file(tmp_path: Path) -> None:
    history = tmp_path / ".bash_history"
    history.write_text("\n".join(f"cmd-{i}" for i in range(10)) + "\n", encoding="utf-8")
    state_path = tmp_path / "state.json"

    collector = TerminalCollector(
        history_path=history,
        shell="bash",
        state_path=state_path,
        first_run_limit=100,
    )
    collector.collect(target_date=date.today(), config=None)

    assert state_path.exists()
    state = json.loads(state_path.read_text(encoding="utf-8"))
    assert state["entry_count"] == 10
    assert state["last_entry_hash"] == _hash_command("cmd-9")


def test_subsequent_run_returns_only_new_entries(tmp_path: Path) -> None:
    """기존 state가 있고 history에 새 명령이 추가되면 새 명령만 포함."""
    history = tmp_path / ".bash_history"
    state_path = tmp_path / "state.json"

    history.write_text("\n".join(f"old-{i}" for i in range(5)) + "\n", encoding="utf-8")
    collector = TerminalCollector(
        history_path=history, shell="bash", state_path=state_path, first_run_limit=100
    )
    collector.collect(target_date=date.today(), config=None)

    history.write_text(
        "\n".join(f"old-{i}" for i in range(5)) + "\nnew-1\nnew-2\nnew-3\n",
        encoding="utf-8",
    )
    result = collector.collect(target_date=date.today(), config=None)

    assert result.errors == []
    body = result.items[0].body
    assert "new-1" in body
    assert "new-2" in body
    assert "new-3" in body
    assert "old-0" not in body
    assert "old-4" not in body


def test_truncated_history_falls_back_to_recent_n(tmp_path: Path) -> None:
    """state는 entry_count=200인데 history가 잘려서 50개만 남으면 fallback."""
    history = tmp_path / ".bash_history"
    state_path = tmp_path / "state.json"
    state_path.write_text(
        json.dumps({"entry_count": 200, "last_entry_hash": _hash_command("never-appears")}),
        encoding="utf-8",
    )
    history.write_text("\n".join(f"cmd-{i}" for i in range(50)) + "\n", encoding="utf-8")

    collector = TerminalCollector(
        history_path=history, shell="bash", state_path=state_path, first_run_limit=20
    )
    result = collector.collect(target_date=date.today(), config=None)

    assert result.errors == []
    body = result.items[0].body
    assert body.count("\n") == 19  # 20 lines
    assert "cmd-49" in body
    assert "cmd-30" in body
    assert "cmd-29" not in body


def test_no_state_path_falls_back_to_legacy_behaviour(tmp_path: Path) -> None:
    """state_path 인자가 없으면 incremental 비활성 — 기존 동작(모든 entry 포함)."""
    history = tmp_path / ".bash_history"
    history.write_text("\n".join(f"cmd-{i}" for i in range(150)) + "\n", encoding="utf-8")

    collector = TerminalCollector(history_path=history, shell="bash")
    result = collector.collect(target_date=date.today(), config=None)

    assert result.errors == []
    body = result.items[0].body
    assert body.count("\n") == 149  # 150 lines, no limit applied
    assert "cmd-0" in body
    assert "cmd-149" in body


def _make_zsh_history_for(target: date, tz: ZoneInfo, commands: list[str]) -> str:
    """zsh extended history (`: <ts>:<dur>;<cmd>`) 형식으로 target일 정오 기준 생성."""
    noon = datetime(target.year, target.month, target.day, 12, 0, tzinfo=tz)
    lines: list[str] = []
    for i, cmd in enumerate(commands):
        ts = int((noon + timedelta(seconds=i)).timestamp())
        lines.append(f": {ts}:0;{cmd}")
    return "\n".join(lines) + "\n"


def test_past_date_uses_strict_timestamp_filter(tmp_path: Path) -> None:
    """target_date != today면 timestamp 있는 entry만 day-window로 필터한다 (cursor 무시)."""
    tz = ZoneInfo("Asia/Seoul")
    today_d = datetime.now(tz).date()
    past = today_d - timedelta(days=1)

    history = tmp_path / ".zsh_history"
    parts = [
        _make_zsh_history_for(past, tz, ["past-cmd-1", "past-cmd-2"]),
        _make_zsh_history_for(today_d, tz, ["today-cmd-1", "today-cmd-2"]),
    ]
    history.write_text("".join(parts), encoding="utf-8")

    collector = TerminalCollector(
        history_path=history,
        shell="zsh",
        state_path=tmp_path / "state.json",
        first_run_limit=100,
    )
    result = collector.collect(target_date=past, config=_config_with_tz())

    assert result.errors == []
    assert len(result.items) == 1
    body = result.items[0].body
    assert "past-cmd-1" in body
    assert "past-cmd-2" in body
    assert "today-cmd-1" not in body
    assert "today-cmd-2" not in body


def test_past_date_excludes_untimestamped_entries(tmp_path: Path) -> None:
    """bash without HISTTIMEFORMAT (timestamp 없음) — 과거 날짜로 collect하면 모두 제외."""
    history = tmp_path / ".bash_history"
    history.write_text("\n".join(f"cmd-{i}" for i in range(20)) + "\n", encoding="utf-8")

    tz = ZoneInfo("Asia/Seoul")
    past = datetime.now(tz).date() - timedelta(days=1)

    collector = TerminalCollector(
        history_path=history,
        shell="bash",
        state_path=tmp_path / "state.json",
        first_run_limit=100,
    )
    result = collector.collect(target_date=past, config=_config_with_tz())

    assert result.errors == []
    assert result.items == []  # 모두 timestamp 없음 → 제외


def test_past_date_does_not_update_cursor(tmp_path: Path) -> None:
    """과거 날짜로 collect할 때는 cursor state file을 건드리지 않아야 한다.

    그래야 다음 today collect에서 incremental cursor가 새 명령만 잡는다.
    """
    history = tmp_path / ".bash_history"
    history.write_text("\n".join(f"cmd-{i}" for i in range(10)) + "\n", encoding="utf-8")
    state_path = tmp_path / "state.json"

    tz = ZoneInfo("Asia/Seoul")
    past = datetime.now(tz).date() - timedelta(days=1)

    collector = TerminalCollector(
        history_path=history,
        shell="bash",
        state_path=state_path,
        first_run_limit=100,
    )
    collector.collect(target_date=past, config=_config_with_tz())

    assert not state_path.exists()  # 과거 모드에선 state 안 씀


def test_today_keeps_incremental_cursor_with_tz_config(tmp_path: Path) -> None:
    """target_date == today (config.tz 기준)이면 기존 cursor 동작 유지."""
    history = tmp_path / ".bash_history"
    history.write_text("\n".join(f"cmd-{i}" for i in range(10)) + "\n", encoding="utf-8")
    state_path = tmp_path / "state.json"

    tz = ZoneInfo("Asia/Seoul")
    today_d = datetime.now(tz).date()

    collector = TerminalCollector(
        history_path=history,
        shell="bash",
        state_path=state_path,
        first_run_limit=100,
    )
    collector.collect(target_date=today_d, config=_config_with_tz())

    assert state_path.exists()
    state = json.loads(state_path.read_text(encoding="utf-8"))
    assert state["entry_count"] == 10
