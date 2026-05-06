from __future__ import annotations

import argparse
import json
import logging
import sys
from datetime import date, datetime
from pathlib import Path

from rich.console import Console

from daily_report.check import verify_shell_setup
from daily_report.collectors.ai_sessions import AiSessionCollector
from daily_report.collectors.base import Collector, CollectorResult, run_collector
from daily_report.collectors.confluence import ConfluenceCollector
from daily_report.collectors.jira import JiraCollector
from daily_report.collectors.terminal import TerminalCollector
from daily_report.config import Config, ConfigError, load_config
from daily_report.generator.ai_runner import fallback_markdown, run_ai
from daily_report.generator.prompt import build_prompt
from daily_report.publisher.confluence import (
    ConfluencePublisher,
    PublishResult,
    build_meta_banner,
)
from daily_report.review.cli_review import ReviewDecision, ReviewOutcome, review_markdown


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="daily-report", description="PM Daily Report Agent")
    p.add_argument(
        "--date",
        type=lambda s: datetime.strptime(s, "%Y-%m-%d").date(),
        default=date.today(),
        help="대상 날짜 (default: 오늘)",
    )
    p.add_argument("--dry-run", action="store_true", help="Confluence 게시는 skip")
    p.add_argument("--collect-only", action="store_true", help="raw 데이터만 모으고 종료")
    p.add_argument(
        "--regenerate",
        action="store_true",
        help="기존 draft 무시하고 재생성",
    )
    p.add_argument("--check", action="store_true", help="환경 변수 / API 접근 검증 후 종료")
    return p


def _collectors(config: Config | None = None) -> list[Collector]:
    if config is None:
        return [
            TerminalCollector(),
            AiSessionCollector(),
            JiraCollector(),
            ConfluenceCollector(),
        ]
    return [
        TerminalCollector(
            state_path=config.data_dir / "state" / "terminal.json",
            first_run_limit=config.terminal_first_run_limit,
        ),
        AiSessionCollector(),
        JiraCollector(),
        ConfluenceCollector(),
    ]


def _ensure_dirs(config: Config) -> None:
    for sub in ("raw", "prompts", "drafts", "approved", "failed", "state"):
        (config.data_dir / sub).mkdir(parents=True, exist_ok=True)


def _save_json(path: Path, data: object) -> None:
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2, default=str), encoding="utf-8")


def run(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    console = Console()
    try:
        config = load_config()
    except ConfigError as exc:
        console.print(f"[red]설정 오류:[/red] {exc}")
        return 2

    logging.basicConfig(level=getattr(logging, config.log_level.upper(), logging.INFO))
    _ensure_dirs(config)

    if args.check:
        shell_error = verify_shell_setup()
        if shell_error:
            console.print(f"[red]환경 점검 실패:[/red]\n{shell_error}")
            return 2
        console.print("[green]config OK[/green]")
        console.print(f"  base_url: {config.atlassian_base_url}")
        console.print(f"  ai_cli  : {config.ai_cli}")
        console.print(f"  tz      : {config.tz.key}")
        return 0

    target_date: date = args.date
    today: date = datetime.now(config.tz).date()
    date_iso = target_date.isoformat()

    if target_date != today:
        console.print(
            f"[bold]daily-report[/bold] {date_iso} / {config.user_display_name} "
            f"(작성일: {today.isoformat()})"
        )
    else:
        console.print(f"[bold]daily-report[/bold] {date_iso} / {config.user_display_name}")

    results: dict[str, CollectorResult] = {}
    for c in _collectors(config):
        console.print(f"  ▸ collecting {c.name}…")
        results[c.name] = run_collector(c, target_date, config)

    raw_payload = {
        "date": date_iso,
        "user": config.user_display_name,
        "results": {
            name: {
                "items": [i.to_dict() for i in r.items],
                "errors": r.errors,
                "duration_ms": r.duration_ms,
            }
            for name, r in results.items()
        },
    }
    _save_json(config.data_dir / "raw" / f"{date_iso}.json", raw_payload)

    if args.collect_only:
        console.print("[yellow]--collect-only: 종료[/yellow]")
        return 0

    prompt = build_prompt(
        user_display_name=config.user_display_name,
        target_date=target_date,
        today=today,
        results=results,
        language=config.report_language,
    )
    (config.data_dir / "prompts" / f"{date_iso}.md").write_text(prompt, encoding="utf-8")

    while True:
        ai = run_ai(
            prompt=prompt,
            cli=config.ai_cli,
            prompt_flag=config.ai_cli_prompt_flag,
            timeout=config.ai_cli_timeout_s,
        )
        markdown = ai.markdown if ai.ok else fallback_markdown(prompt, ai.error or "unknown")
        if not ai.ok:
            console.print(f"[yellow]AI 호출 실패:[/yellow] {ai.error} → fallback 사용")
        (config.data_dir / "drafts" / f"{date_iso}.md").write_text(markdown, encoding="utf-8")

        outcome: ReviewOutcome = review_markdown(markdown, workdir=config.data_dir / "drafts")
        if outcome.decision is ReviewDecision.REGENERATE:
            console.print("[cyan]재생성 중…[/cyan]")
            continue
        break

    if outcome.decision is ReviewDecision.CANCELLED:
        console.print("[yellow]취소됨. draft만 로컬에 보존.[/yellow]")
        return 0

    banner = build_meta_banner(
        target_date=target_date,
        today=today,
        user_display_name=config.user_display_name,
        language=config.report_language,
    )
    final_markdown = banner + outcome.markdown

    (config.data_dir / "approved" / f"{date_iso}.md").write_text(final_markdown, encoding="utf-8")

    if args.dry_run:
        console.print("[yellow]--dry-run: 게시 skip[/yellow]")
        return 0

    publisher = ConfluencePublisher(failed_dir=config.data_dir / "failed")
    res: PublishResult = publisher.publish(
        markdown=final_markdown, target_date_iso=date_iso, config=config
    )
    if res.ok:
        console.print(f"[green]게시 완료:[/green] {res.page_url}")
        return 0
    console.print(f"[red]게시 실패:[/red] {res.error}")
    return 1


def main() -> int:
    return run(sys.argv[1:])


if __name__ == "__main__":
    raise SystemExit(main())
