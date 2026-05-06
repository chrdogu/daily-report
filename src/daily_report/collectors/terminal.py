from __future__ import annotations

import hashlib
import json
import logging
import os
import re
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import UTC, date, datetime, tzinfo
from pathlib import Path
from typing import Any

from daily_report.collectors.base import ActivityItem, CollectorResult
from daily_report.redact import redact

logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class ShellEntry:
    command: str
    timestamp: datetime | None


@dataclass(frozen=True, slots=True)
class TerminalState:
    """이전 collect 호출 시점의 history cursor."""

    entry_count: int
    last_entry_hash: str


_ZSH_EXTENDED = re.compile(r"^: (\d+):(\d+);(.*)$")


def parse_zsh_history(raw: str) -> list[ShellEntry]:
    entries: list[ShellEntry] = []
    for line in raw.splitlines():
        if not line.strip():
            continue
        m = _ZSH_EXTENDED.match(line)
        if m:
            ts = datetime.fromtimestamp(int(m.group(1)), tz=UTC)
            entries.append(ShellEntry(command=m.group(3), timestamp=ts))
        else:
            entries.append(ShellEntry(command=line, timestamp=None))
    return entries


def parse_bash_history(raw: str) -> list[ShellEntry]:
    entries: list[ShellEntry] = []
    pending_ts: datetime | None = None
    for line in raw.splitlines():
        if not line.strip():
            continue
        if line.startswith("#") and line[1:].isdigit():
            pending_ts = datetime.fromtimestamp(int(line[1:]), tz=UTC)
            continue
        entries.append(ShellEntry(command=line, timestamp=pending_ts))
        pending_ts = None
    return entries


def parse_fish_history(raw: str) -> list[ShellEntry]:
    entries: list[ShellEntry] = []
    cur_cmd: str | None = None
    cur_ts: datetime | None = None
    for line in raw.splitlines():
        s = line.rstrip()
        if s.startswith("- cmd:"):
            if cur_cmd is not None:
                entries.append(ShellEntry(cur_cmd, cur_ts))
            cur_cmd = s[len("- cmd:") :].strip()
            cur_ts = None
        elif s.lstrip().startswith("when:"):
            try:
                cur_ts = datetime.fromtimestamp(int(s.split(":", 1)[1].strip()), tz=UTC)
            except ValueError:
                cur_ts = None
    if cur_cmd is not None:
        entries.append(ShellEntry(cur_cmd, cur_ts))
    return entries


def _default_history_path(shell: str) -> Path:
    home = Path.home()
    if shell == "zsh":
        return Path(os.environ.get("HISTFILE", home / ".zsh_history"))
    if shell == "bash":
        return Path(os.environ.get("HISTFILE", home / ".bash_history"))
    if shell == "fish":
        return home / ".local" / "share" / "fish" / "fish_history"
    raise ValueError(f"unsupported shell: {shell}")


def _detect_shell() -> str:
    sh = os.environ.get("SHELL", "")
    if "zsh" in sh:
        return "zsh"
    if "fish" in sh:
        return "fish"
    return "bash"


def _hash_command(command: str) -> str:
    """state file의 cursor 식별자."""
    return hashlib.sha256(command.encode("utf-8")).hexdigest()


def _load_state(path: Path | None) -> TerminalState | None:
    if path is None or not path.exists():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return TerminalState(
            entry_count=int(data["entry_count"]),
            last_entry_hash=str(data["last_entry_hash"]),
        )
    except (json.JSONDecodeError, KeyError, OSError, TypeError, ValueError):
        logger.warning("terminal state corrupted, treating as first run: %s", path)
        return None


def _save_state(path: Path | None, entries: list[ShellEntry]) -> None:
    if path is None or not entries:
        return
    state_data = {
        "entry_count": len(entries),
        "last_entry_hash": _hash_command(entries[-1].command),
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(state_data), encoding="utf-8")


def _select_new_entries(
    entries: list[ShellEntry],
    state: TerminalState | None,
    first_run_limit: int,
) -> list[ShellEntry]:
    """state cursor 이후 entries만 반환. cursor가 무효하면 최근 N개로 fallback."""
    if state is not None and 0 < state.entry_count <= len(entries):
        anchor = entries[state.entry_count - 1]
        if _hash_command(anchor.command) == state.last_entry_hash:
            return entries[state.entry_count :]
    return entries[-first_run_limit:]


class TerminalCollector:
    name = "terminal"

    def __init__(
        self,
        history_path: Path | None = None,
        shell: str | None = None,
        state_path: Path | None = None,
        first_run_limit: int = 100,
    ) -> None:
        self._shell = shell or _detect_shell()
        self._path = history_path or _default_history_path(self._shell)
        self._state_path = state_path
        self._first_run_limit = first_run_limit

    def collect(self, target_date: date, config: Any) -> CollectorResult:
        if not self._path.exists():
            return CollectorResult(
                items=[], errors=[f"terminal: history file not found: {self._path}"]
            )
        try:
            raw = self._path.read_text(encoding="utf-8", errors="replace")
        except OSError as exc:
            return CollectorResult(items=[], errors=[f"terminal: read failed: {exc}"])

        parser = {
            "zsh": parse_zsh_history,
            "bash": parse_bash_history,
            "fish": parse_fish_history,
        }[self._shell]
        all_entries = parser(raw)

        tz = _config_tz(config)
        today_local = _today_in(tz)
        is_past_run = target_date != today_local

        if is_past_run:
            # 과거(또는 미래) 날짜를 만들 때는 incremental cursor를 건드리지 않는다.
            # cursor를 update하면 today 호출이 새 명령을 못 잡게 되고,
            # cursor를 read해서 자르면 그 날 활동이 통째로 누락된다.
            filtered = list(_filter_strict_by_date(all_entries, target_date, tz))
        else:
            if self._state_path is not None:
                state = _load_state(self._state_path)
                new_entries = _select_new_entries(all_entries, state, self._first_run_limit)
                _save_state(self._state_path, all_entries)
            else:
                new_entries = all_entries
            filtered = list(_filter_by_date(new_entries, target_date, tz))

        body = "\n".join(redact(e.command) for e in filtered)
        if not body:
            return CollectorResult(items=[], errors=[])
        item = ActivityItem(
            source="terminal",
            title=f"{self._shell} commands ({len(filtered)})",
            body=body,
            extra={"shell": self._shell, "count": len(filtered)},
        )
        return CollectorResult(items=[item], errors=[])


def _config_tz(config: Any) -> tzinfo | None:
    """config.tz가 있으면 사용, 없으면 None (= astimezone(None) → local)."""
    if config is None:
        return None
    tz = getattr(config, "tz", None)
    if isinstance(tz, tzinfo):
        return tz
    return None


def _today_in(tz: tzinfo | None) -> date:
    return datetime.now(tz).date() if tz is not None else date.today()


def _filter_by_date(
    entries: Iterable[ShellEntry], target: date, tz: tzinfo | None
) -> Iterable[ShellEntry]:
    """today 모드 — timestamp 없는 entry는 cursor가 이미 잘라낸 것으로 간주하고 포함."""
    for e in entries:
        if e.timestamp is None:
            yield e
            continue
        if e.timestamp.astimezone(tz).date() == target:
            yield e


def _filter_strict_by_date(
    entries: Iterable[ShellEntry], target: date, tz: tzinfo | None
) -> Iterable[ShellEntry]:
    """과거 모드 — timestamp 있는 entry만 day-window 안에 있는지 확인."""
    for e in entries:
        if e.timestamp is None:
            continue
        if e.timestamp.astimezone(tz).date() == target:
            yield e
