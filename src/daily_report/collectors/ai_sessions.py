from __future__ import annotations

import json
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date, datetime, tzinfo
from pathlib import Path
from typing import Any

from daily_report.collectors.base import ActivityItem, CollectorResult
from daily_report.redact import redact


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
        if record.get("type") != "message":
            return None
        role = record.get("role")
        if role not in {"user", "assistant"}:
            return None
        return AiMessage(tool, role, str(record.get("text", "")), _parse_iso(record.get("ts")))
    return None


def parse_session_file(path: Path, tool: str) -> list[AiMessage]:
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
                for jsonl in root.rglob("*.jsonl"):
                    try:
                        messages = parse_session_file(jsonl, tool=tool)
                    except OSError as exc:
                        errors.append(f"ai_sessions: {jsonl}: {exc}")
                        continue
                    today_messages = [m for m in messages if _on_date(m.timestamp, target_date, tz)]
                    if not today_messages:
                        continue
                    items.append(_to_item(tool, jsonl, today_messages))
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
