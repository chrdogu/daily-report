from __future__ import annotations

import os
from datetime import UTC, date, datetime
from pathlib import Path
from types import SimpleNamespace
from zoneinfo import ZoneInfo

import pytest

from daily_report.collectors.ai_sessions import (
    AiSessionCollector,
    _on_date,
    parse_session_file,
)


@pytest.mark.parametrize(
    "filename,tool",
    [
        ("claude_session.jsonl", "claude"),
        ("cursor_session.jsonl", "cursor"),  # 옛 jsonl 포맷 backward-compat
        ("codex_session.jsonl", "codex"),
    ],
)
def test_parse_session_file_returns_messages(fixtures_dir: Path, filename: str, tool: str) -> None:
    msgs = parse_session_file(fixtures_dir / filename, tool=tool)
    assert len(msgs) >= 1
    assert any(m.role == "user" for m in msgs)


def test_parse_codex_new_format_extracts_user_and_assistant(fixtures_dir: Path) -> None:
    """Codex CLI 0.125+ 의 response_item.payload.message 구조를 파싱."""
    msgs = parse_session_file(fixtures_dir / "codex_session.jsonl", tool="codex")
    user_msgs = [m for m in msgs if m.role == "user"]
    assistant_msgs = [m for m in msgs if m.role == "assistant"]
    assert len(user_msgs) >= 1
    assert len(assistant_msgs) >= 1
    assert "테스트 추가" in user_msgs[0].text
    assert "pytest" in assistant_msgs[0].text
    # developer/system 같은 instruction 메시지는 user/assistant로 잡지 않는다
    assert all(m.role != "developer" for m in msgs)


def test_parse_cursor_text_transcript(fixtures_dir: Path) -> None:
    """Cursor 데스크톱이 만드는 plain-text agent transcript (.txt) 파싱."""
    msgs = parse_session_file(fixtures_dir / "cursor_session.txt", tool="cursor")
    user_msgs = [m for m in msgs if m.role == "user"]
    assistant_msgs = [m for m in msgs if m.role == "assistant"]
    assert len(user_msgs) == 2
    assert len(assistant_msgs) == 2
    assert "버튼 컴포넌트" in user_msgs[0].text
    assert "Button.tsx" in assistant_msgs[0].text
    # 메시지 단위 timestamp는 없음 (모두 None) — file mtime을 collect 단계에서 사용
    assert all(m.timestamp is None for m in msgs)


def test_collector_finds_cursor_txt_in_agent_transcripts(
    fixtures_dir: Path, tmp_path: Path
) -> None:
    """Cursor agent-transcripts 디렉토리에 .txt 파일이 있어도 day-window로 잡힌다."""
    # Cursor 실제 레이아웃 모방: ~/.cursor/projects/<id>/agent-transcripts/<uuid>.txt
    proj = tmp_path / ".cursor" / "projects" / "myproj" / "agent-transcripts"
    proj.mkdir(parents=True)
    txt_path = proj / "abc-uuid.txt"
    txt_path.write_text(
        (fixtures_dir / "cursor_session.txt").read_text(), encoding="utf-8"
    )
    # 파일 mtime을 target_date(2026-04-30 KST 정오 = UTC 03:00)로 설정
    target_ts = datetime(2026, 4, 30, 12, 0, tzinfo=ZoneInfo("Asia/Seoul")).timestamp()
    os.utime(txt_path, (target_ts, target_ts))

    cfg = SimpleNamespace(tz=ZoneInfo("Asia/Seoul"))
    collector = AiSessionCollector(roots={"cursor": [tmp_path / ".cursor" / "projects"]})
    result = collector.collect(target_date=date(2026, 4, 30), config=cfg)

    assert result.errors == []
    assert any(item.source == "ai_session" for item in result.items)
    assert any("버튼 컴포넌트" in (i.body or "") for i in result.items)


def test_collector_skips_cursor_txt_outside_target_window(
    fixtures_dir: Path, tmp_path: Path
) -> None:
    """파일 mtime이 target_date와 다른 day면 cursor txt는 스킵된다."""
    proj = tmp_path / ".cursor" / "projects" / "p" / "agent-transcripts"
    proj.mkdir(parents=True)
    txt_path = proj / "abc.txt"
    txt_path.write_text(
        (fixtures_dir / "cursor_session.txt").read_text(), encoding="utf-8"
    )
    other_ts = datetime(2026, 1, 1, 12, 0, tzinfo=ZoneInfo("Asia/Seoul")).timestamp()
    os.utime(txt_path, (other_ts, other_ts))

    cfg = SimpleNamespace(tz=ZoneInfo("Asia/Seoul"))
    collector = AiSessionCollector(roots={"cursor": [tmp_path / ".cursor" / "projects"]})
    result = collector.collect(target_date=date(2026, 4, 30), config=cfg)
    assert result.items == []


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


def test_on_date_uses_provided_tz_for_boundary() -> None:
    """UTC 자정 이후라도 KST 기준으로는 전날 → tz를 명시했을 때 정확히 분기."""
    # 2026-04-29T20:00 UTC = 2026-04-30 05:00 KST → KST 기준 4/30
    ts_utc_evening = datetime(2026, 4, 29, 20, 0, tzinfo=UTC)
    seoul = ZoneInfo("Asia/Seoul")
    assert _on_date(ts_utc_evening, date(2026, 4, 30), tz=seoul) is True
    assert _on_date(ts_utc_evening, date(2026, 4, 29), tz=seoul) is False
    # UTC 기준으로는 4/29
    utc = ZoneInfo("UTC")
    assert _on_date(ts_utc_evening, date(2026, 4, 29), tz=utc) is True
    assert _on_date(ts_utc_evening, date(2026, 4, 30), tz=utc) is False


def test_collector_uses_config_tz_for_filter(fixtures_dir: Path, tmp_path: Path) -> None:
    """config.tz가 있으면 해당 timezone 기준으로 day filter 적용."""
    proj = tmp_path / ".claude" / "projects" / "myproj"
    proj.mkdir(parents=True)
    (proj / "session1.jsonl").write_text(
        (fixtures_dir / "claude_session.jsonl").read_text(), encoding="utf-8"
    )
    # fixture는 모두 2026-04-30T10:00 UTC = 4/30 19:00 KST → 양 timezone 모두 4/30
    cfg = SimpleNamespace(tz=ZoneInfo("Asia/Seoul"))
    collector = AiSessionCollector(roots={"claude": [tmp_path / ".claude" / "projects"]})
    result = collector.collect(target_date=date(2026, 4, 30), config=cfg)
    assert result.errors == []
    assert any(item.source == "ai_session" for item in result.items)
