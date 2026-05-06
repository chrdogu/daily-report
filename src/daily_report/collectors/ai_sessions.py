from __future__ import annotations

import json
import logging
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import UTC, date, datetime, tzinfo
from pathlib import Path
from typing import Any

from daily_report.collectors.base import ActivityItem, CollectorResult
from daily_report.redact import redact

logger = logging.getLogger(__name__)

_TXT_TOOLS = {"cursor"}  # plain-text transcript 포맷을 쓰는 도구
_SEARCH_EXTENSIONS = (".jsonl", ".txt")


@dataclass(frozen=True, slots=True)
class AiMessage:
    tool: str
    role: str
    text: str
    timestamp: datetime | None


def _default_roots() -> dict[str, list[Path]]:
    home = Path.home()
    return {
        "claude": [home / ".claude" / "projects"],
        "cursor": [home / ".cursor" / "projects"],
        "codex": [home / ".codex" / "sessions"],
    }


def _parse_iso(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None


def _join_codex_content(content: Any) -> str:
    """Codex의 content는 list[{type, text}] 형태. text 필드만 모아 합친다."""
    if not isinstance(content, list):
        return str(content) if content else ""
    parts: list[str] = []
    for chunk in content:
        if not isinstance(chunk, dict):
            continue
        text = chunk.get("text")
        if text:
            parts.append(str(text))
    return "\n".join(parts)


def _extract_message(record: dict[str, Any], tool: str) -> AiMessage | None:
    if tool == "claude":
        kind = record.get("type")
        if kind == "summary":
            return AiMessage(
                tool, "summary", str(record.get("summary", "")), _parse_iso(record.get("timestamp"))
            )
        if kind in {"user", "assistant"}:
            msg = record.get("message") or {}
            return AiMessage(
                tool, kind, str(msg.get("content", "")), _parse_iso(record.get("timestamp"))
            )
        return None
    if tool == "cursor":
        role = record.get("role")
        if role in {"user", "assistant"}:
            return AiMessage(
                tool, role, str(record.get("content", "")), _parse_iso(record.get("createdAt"))
            )
        return None
    if tool == "codex":
        # 신 포맷 (Codex CLI 0.40+):
        #   {type:"response_item", payload:{type:"message", role, content:[{text}]}}
        # role=developer/system은 instruction이라 제외 — user/assistant만 reportable.
        if record.get("type") == "response_item":
            payload = record.get("payload") or {}
            if not isinstance(payload, dict) or payload.get("type") != "message":
                return None
            role = payload.get("role")
            if role not in {"user", "assistant"}:
                return None
            text = _join_codex_content(payload.get("content"))
            return AiMessage(tool, role, text, _parse_iso(record.get("timestamp")))
        # 구 포맷: {type:"message", role, text, ts}
        if record.get("type") == "message":
            role = record.get("role")
            if role not in {"user", "assistant"}:
                return None
            return AiMessage(tool, role, str(record.get("text", "")), _parse_iso(record.get("ts")))
        return None
    return None


_CURSOR_ROLE_TOKENS = {"user:", "assistant:"}


def _parse_cursor_text(path: Path) -> list[AiMessage]:
    """Cursor 데스크톱이 만드는 plain-text agent transcript 파서.

    포맷 예:
        user:
        <user_query>...</user_query>

        assistant:
        ...

    메시지별 timestamp는 없으므로 timestamp=None으로 둔다.
    collect 단계에서 파일 mtime으로 일괄 부여.
    """
    text = path.read_text(encoding="utf-8", errors="replace")
    messages: list[AiMessage] = []
    cur_role: str | None = None
    cur_buf: list[str] = []
    for line in text.splitlines():
        token = line.strip()
        if token in _CURSOR_ROLE_TOKENS:
            if cur_role is not None:
                messages.append(
                    AiMessage("cursor", cur_role, "\n".join(cur_buf).strip(), None)
                )
            cur_role = token[:-1]  # 'user' / 'assistant'
            cur_buf = []
            continue
        if cur_role is None:
            # 첫 role marker 이전 본문은 메타라 무시
            continue
        cur_buf.append(line)
    if cur_role is not None:
        messages.append(AiMessage("cursor", cur_role, "\n".join(cur_buf).strip(), None))
    return messages


def parse_session_file(path: Path, tool: str) -> list[AiMessage]:
    if path.suffix == ".txt" and tool in _TXT_TOOLS:
        return _parse_cursor_text(path)
    messages: list[AiMessage] = []
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        if not line.strip():
            continue
        try:
            record = json.loads(line)
        except json.JSONDecodeError:
            continue
        if not isinstance(record, dict):
            continue
        msg = _extract_message(record, tool)
        if msg is not None:
            messages.append(msg)
    return messages


def _file_mtime(path: Path) -> datetime | None:
    try:
        return datetime.fromtimestamp(path.stat().st_mtime, tz=UTC)
    except OSError:
        return None


def _stamp_with_fallback(messages: list[AiMessage], fallback: datetime) -> list[AiMessage]:
    """timestamp 없는 메시지에 fallback ts를 부여 (cursor txt 같이 ts 없는 transcript용)."""
    return [
        m if m.timestamp is not None else AiMessage(m.tool, m.role, m.text, fallback)
        for m in messages
    ]


class AiSessionCollector:
    name = "ai_sessions"

    def __init__(self, roots: dict[str, list[Path]] | None = None) -> None:
        self._roots = roots if roots is not None else _default_roots()

    def collect(self, target_date: date, config: Any) -> CollectorResult:
        tz: tzinfo | None = getattr(config, "tz", None) if config is not None else None
        items: list[ActivityItem] = []
        errors: list[str] = []
        for tool, paths in self._roots.items():
            for root in paths:
                if not root.exists():
                    continue
                for ext in _SEARCH_EXTENSIONS:
                    for path in root.rglob(f"*{ext}"):
                        try:
                            messages = parse_session_file(path, tool=tool)
                        except OSError as exc:
                            errors.append(f"ai_sessions: {path}: {exc}")
                            continue
                        if not messages:
                            continue
                        # 메시지에 ts가 전혀 없으면 (cursor txt 등) file mtime으로 fallback
                        if all(m.timestamp is None for m in messages):
                            mtime = _file_mtime(path)
                            if mtime is None:
                                continue
                            messages = _stamp_with_fallback(messages, mtime)
                        today_messages = [
                            m for m in messages if _on_date(m.timestamp, target_date, tz)
                        ]
                        if not today_messages:
                            continue
                        items.append(_to_item(tool, path, today_messages))
        return CollectorResult(items=items, errors=errors)


def _on_date(ts: datetime | None, target: date, tz: tzinfo | None = None) -> bool:
    if ts is None:
        return False
    return ts.astimezone(tz).date() == target


def _to_item(tool: str, path: Path, messages: Iterable[AiMessage]) -> ActivityItem:
    msgs = list(messages)
    summary_msg = next((m.text for m in msgs if m.role == "summary"), "")
    user_msgs = [redact(m.text) for m in msgs if m.role == "user"]
    body_parts = []
    if summary_msg:
        body_parts.append(f"summary: {redact(summary_msg)}")
    if user_msgs:
        body_parts.append("user prompts:\n- " + "\n- ".join(user_msgs[:5]))
    return ActivityItem(
        source="ai_session",
        title=f"{tool}: {path.stem}",
        body="\n\n".join(body_parts) or "(no content)",
        extra={"tool": tool, "message_count": len(msgs), "path": str(path)},
    )
