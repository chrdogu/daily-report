from __future__ import annotations

import contextlib
import os
import shutil
import subprocess
import tempfile
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path

from rich.console import Console
from rich.markdown import Markdown


class ReviewDecision(StrEnum):
    APPROVED = "approved"
    CANCELLED = "cancelled"
    REGENERATE = "regenerate"


@dataclass(frozen=True, slots=True)
class ReviewOutcome:
    decision: ReviewDecision
    markdown: str


def review_markdown(markdown: str, *, workdir: Path) -> ReviewOutcome:
    current = markdown
    while True:
        _render(current)
        choice = _prompt_choice()
        if choice == "y":
            return ReviewOutcome(ReviewDecision.APPROVED, current)
        if choice == "n":
            return ReviewOutcome(ReviewDecision.CANCELLED, current)
        if choice == "r":
            return ReviewOutcome(ReviewDecision.REGENERATE, current)
        if choice == "e":
            current = _open_editor(current, workdir=workdir)
            continue


def _render(markdown: str) -> None:
    Console().print(Markdown(markdown))


def _prompt_choice() -> str:
    while True:
        raw = input("[y] 게시  [e] 수정  [r] 재생성  [n] 취소 > ").strip().lower()
        if raw in {"y", "e", "r", "n"}:
            return raw


def _open_editor(text: str, *, workdir: Path) -> str:
    editor = os.environ.get("EDITOR") or _detect_editor()
    if not editor:
        Console().print("[yellow]EDITOR가 설정되지 않았습니다. 기존 텍스트 유지.[/yellow]")
        return text
    workdir.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(
        mode="w", suffix=".md", delete=False, dir=str(workdir), encoding="utf-8"
    ) as tmp:
        tmp.write(text)
        path = Path(tmp.name)
    try:
        subprocess.run([editor, str(path)], check=False)
        return path.read_text(encoding="utf-8")
    finally:
        with contextlib.suppress(OSError):
            path.unlink()


def _detect_editor() -> str | None:
    for candidate in ("nano", "vim", "vi", "code", "notepad"):
        if shutil.which(candidate):
            return candidate
    return None
