from __future__ import annotations

from datetime import date

from daily_report.collectors.base import ActivityItem, CollectorResult
from daily_report.generator.prompt import build_prompt


def _result(items: list[ActivityItem], errors: list[str] | None = None) -> CollectorResult:
    return CollectorResult(items=items, errors=errors or [])


def test_prompt_includes_user_and_date() -> None:
    p = build_prompt(
        user_display_name="홍길동",
        target_date=date(2026, 4, 30),
        results={"jira": _result([])},
        language="ko",
    )
    assert "홍길동" in p
    assert "2026-04-30" in p


def test_prompt_groups_items_by_source() -> None:
    p = build_prompt(
        user_display_name="N",
        target_date=date(2026, 4, 30),
        results={
            "jira": _result([ActivityItem("jira", "PROJ-1: refactor", "in progress")]),
            "terminal": _result([ActivityItem("terminal", "zsh (3)", "ls\ngit status\npytest")]),
        },
        language="ko",
    )
    assert "## jira" in p.lower() or "## Jira" in p
    assert "PROJ-1: refactor" in p
    assert "ls" in p
    assert "git status" in p


def test_prompt_includes_errors_section_when_present() -> None:
    p = build_prompt(
        user_display_name="N",
        target_date=date(2026, 4, 30),
        results={"jira": _result([], errors=["jira: 401 Unauthorized"])},
        language="ko",
    )
    assert "401 Unauthorized" in p


def test_prompt_includes_template_instructions() -> None:
    p = build_prompt(
        user_display_name="N",
        target_date=date(2026, 4, 30),
        results={"jira": _result([])},
        language="ko",
    )
    assert "한 줄 요약" in p
    assert "내일 우선순위" in p


def test_prompt_english_when_language_en() -> None:
    p = build_prompt(
        user_display_name="N",
        target_date=date(2026, 4, 30),
        results={"jira": _result([])},
        language="en",
    )
    assert "Summary" in p or "summary" in p.lower()
