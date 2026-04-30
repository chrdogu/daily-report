from __future__ import annotations

import os
import re
from dataclasses import dataclass
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any, Iterable

from daily_report.collectors.base import ActivityItem, CollectorResult
from daily_report.redact import redact


@dataclass(frozen=True, slots=True)
class ShellEntry:
    command: str
    timestamp: datetime | None


_ZSH_EXTENDED = re.compile(r"^: (\d+):(\d+);(.*)$")


def parse_zsh_history(raw: str) -> list[ShellEntry]:
    entries: list[ShellEntry] = []
    for line in raw.splitlines():
        if not line.strip():
            continue
        m = _ZSH_EXTENDED.match(line)
        if m:
            ts = datetime.fromtimestamp(int(m.group(1)), tz=timezone.utc)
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
            pending_ts = datetime.fromtimestamp(int(line[1:]), tz=timezone.utc)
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
                cur_ts = datetime.fromtimestamp(int(s.split(":", 1)[1].strip()), tz=timezone.utc)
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


class TerminalCollector:
    name = "terminal"

    def __init__(self, history_path: Path | None = None, shell: str | None = None) -> None:
        self._shell = shell or _detect_shell()
        self._path = history_path or _default_history_path(self._shell)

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
        entries = parser(raw)
        filtered = list(_filter_by_date(entries, target_date))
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


def _filter_by_date(entries: Iterable[ShellEntry], target: date) -> Iterable[ShellEntry]:
    for e in entries:
        if e.timestamp is None:
            yield e  # 타임스탬프 없으면 보수적으로 포함
            continue
        if e.timestamp.astimezone().date() == target:
            yield e
