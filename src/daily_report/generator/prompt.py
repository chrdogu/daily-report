from __future__ import annotations

from datetime import date

from daily_report.collectors.base import CollectorResult

_KO_TEMPLATE = """\
# {date} / {user}

## 한 줄 요약
오늘 한 일을 1-2문장으로 작성.

## 주요 작업
- 카테고리(Jira / 코드 / 문서 등)별로 정리.

## 사용한 AI 도구 / 학습
- 어떤 세션에서 어떤 주제를 다뤘는지.

## 블로커 / 도움 요청
- 없으면 "없음".

## 내일 우선순위 (스스로 제안)
1. ...
2. ...
3. ...
"""

_EN_TEMPLATE = """\
# {date} / {user}

## Summary
1-2 sentences.

## Highlights
- Categorized by source.

## AI Tools / Learning
- ...

## Blockers / Help Wanted
- "None" if not applicable.

## Tomorrow's Priorities
1. ...
2. ...
3. ...
"""


_KO_WEEKDAYS = ("월", "화", "수", "목", "금", "토", "일")
_EN_WEEKDAYS = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")


def _date_label(d: date, language: str) -> str:
    days = _EN_WEEKDAYS if language == "en" else _KO_WEEKDAYS
    return f"{d.isoformat()} ({days[d.weekday()]})"


def build_prompt(
    *,
    user_display_name: str,
    target_date: date,
    results: dict[str, CollectorResult],
    language: str = "ko",
    today: date | None = None,
) -> str:
    template = _EN_TEMPLATE if language == "en" else _KO_TEMPLATE
    instructions = template.format(date=target_date.isoformat(), user=user_display_name)

    sections: list[str] = []
    errors: list[str] = []
    for source, result in results.items():
        if result.items:
            section = [f"## {source}"]
            for item in result.items:
                section.append(f"- **{item.title}**")
                if item.body:
                    section.append("  " + item.body.replace("\n", "\n  "))
                if item.url:
                    section.append(f"  ({item.url})")
            sections.append("\n".join(section))
        errors.extend(result.errors)

    raw_data_block = "\n\n".join(sections) if sections else "(수집된 활동이 없습니다)"

    error_block = ""
    if errors:
        error_block = "\n\n## 수집 오류 (참고)\n" + "\n".join(f"- {e}" for e in errors)

    lang_note = (
        "한국어로 작성해주세요. 기술 용어는 영어 그대로 둬도 됩니다.\n"
        if language == "ko"
        else "Write in English.\n"
    )

    meta_block = ""
    if today is not None and today != target_date:
        if language == "en":
            meta_block = (
                "\n=== Reporting Window ===\n"
                f"Reporting day: {_date_label(target_date, language)}\n"
                f"Authored on : {_date_label(today, language)}\n"
                "All raw data below is scoped to the Reporting day. "
                "Write the report from that day's perspective, not today's.\n"
            )
        else:
            meta_block = (
                "\n=== 보고 대상 ===\n"
                f"보고 대상일: {_date_label(target_date, language)}\n"
                f"작성일    : {_date_label(today, language)}\n"
                "아래 raw data는 보고 대상일 하루 분량입니다. "
                "오늘이 아닌 보고 대상일 시점에서 보고서를 작성해주세요.\n"
            )

    return (
        "다음은 한 개발자의 하루 활동 raw data입니다. "
        "이를 바탕으로 아래 템플릿 형식의 markdown 보고서를 작성해주세요.\n"
        + lang_note
        + "사실에 없는 내용을 만들어내지 말 것. 데이터가 부족하면 그렇게 명시.\n"
        + meta_block
        + "\n=== 템플릿 ===\n"
        + instructions
        + "\n=== Raw Data ===\n"
        + raw_data_block
        + error_block
    )
