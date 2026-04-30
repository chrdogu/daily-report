from __future__ import annotations

from datetime import date
from pathlib import Path

import pytest

from daily_report.collectors.ai_sessions import (
    AiSessionCollector,
    parse_session_file,
)


@pytest.mark.parametrize(
    "filename,tool",
    [
        ("claude_session.jsonl", "claude"),
        ("cursor_session.jsonl", "cursor"),
        ("codex_session.jsonl", "codex"),
    ],
)
def test_parse_session_file_returns_messages(
    fixtures_dir: Path, filename: str, tool: str
) -> None:
    msgs = parse_session_file(fixtures_dir / filename, tool=tool)
    assert len(msgs) >= 1
    assert any(m.role == "user" for m in msgs)


def test_collector_filters_by_date(fixtures_dir: Path, tmp_path: Path) -> None:
    proj = tmp_path / ".claude" / "projects" / "myproj"
    proj.mkdir(parents=True)
    (proj / "session1.jsonl").write_text(
        (fixtures_dir / "claude_session.jsonl").read_text(), encoding="utf-8"
    )
    collector = AiSessionCollector(roots={"claude": [tmp_path / ".claude" / "projects"]})
    result = collector.collect(target_date=date(2026, 4, 30), config=None)
    assert result.errors == []
    assert any(item.source == "ai_session" for item in result.items)
    assert any("Refactor JWT auth middleware" in i.body for i in result.items)


def test_collector_skips_other_dates(fixtures_dir: Path, tmp_path: Path) -> None:
    proj = tmp_path / ".cursor" / "projects" / "p"
    proj.mkdir(parents=True)
    (proj / "session.jsonl").write_text(
        (fixtures_dir / "cursor_session.jsonl").read_text(), encoding="utf-8"
    )
    collector = AiSessionCollector(roots={"cursor": [tmp_path / ".cursor" / "projects"]})
    result = collector.collect(target_date=date(2099, 1, 1), config=None)
    assert result.items == []


def test_collector_no_roots_returns_empty(tmp_path: Path) -> None:
    collector = AiSessionCollector(roots={"claude": [tmp_path / "missing"]})
    result = collector.collect(target_date=date(2026, 4, 30), config=None)
    assert result.items == []
    assert result.errors == []  # missing dir is OK
