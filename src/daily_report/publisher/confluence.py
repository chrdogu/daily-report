from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any

import markdown as md
from atlassian import Confluence

_KO_WEEKDAYS = ("월", "화", "수", "목", "금", "토", "일")
_EN_WEEKDAYS = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")


@dataclass(frozen=True, slots=True)
class PublishResult:
    ok: bool
    page_id: str | None
    page_url: str | None
    error: str | None


def markdown_to_storage(markdown_text: str) -> str:
    """markdown → Confluence storage format(XHTML)."""
    return md.markdown(
        markdown_text,
        extensions=["fenced_code", "tables", "sane_lists"],
    )


def build_meta_banner(
    *,
    target_date: date,
    today: date,
    user_display_name: str,
    language: str = "ko",
) -> str:
    """Confluence 페이지 본문 맨 위에 prepend할 메타 banner.

    페이지 제목은 target_date 그대로지만, 본문에서 게시일과 보고 대상일을 명확히
    구분해 보여줘야 "월요일에 한 일을 화요일에 올렸다"가 누구한테나 분명해진다.
    """
    days = _EN_WEEKDAYS if language == "en" else _KO_WEEKDAYS
    target_label = f"{target_date.isoformat()} ({days[target_date.weekday()]})"
    today_label = f"{today.isoformat()} ({days[today.weekday()]})"

    if target_date == today:
        if language == "en":
            return f"> Authored on {today_label} by {user_display_name}\n\n"
        return f"> 작성: {today_label} · 작성자: {user_display_name}\n\n"

    if language == "en":
        return (
            f"> **Reporting day**: {target_label} · "
            f"**Authored**: {today_label} · "
            f"**Author**: {user_display_name}\n\n"
        )
    return (
        f"> **보고 대상**: {target_label} · "
        f"**작성**: {today_label} · "
        f"**작성자**: {user_display_name}\n\n"
    )


class ConfluencePublisher:
    def __init__(self, *, failed_dir: Path) -> None:
        self._failed_dir = failed_dir

    def publish(self, *, markdown: str, target_date_iso: str, config: Any) -> PublishResult:
        try:
            client = Confluence(
                url=config.atlassian_base_url,
                username=config.atlassian_user_email,
                password=config.atlassian_api_token,
                cloud=True,
            )
            user_folder_id = self._ensure_user_folder(client, config)
            page = self._upsert_daily_page(
                client, config, user_folder_id, target_date_iso, markdown
            )
        except Exception as exc:  # noqa: BLE001
            self._save_failed(markdown, target_date_iso, error=str(exc))
            return PublishResult(ok=False, page_id=None, page_url=None, error=str(exc))

        page_id = str(page.get("id", ""))
        url = (
            f"{config.atlassian_base_url.rstrip('/')}/wiki/spaces/"
            f"{config.confluence_space_key}/pages/{page_id}"
        )
        return PublishResult(ok=True, page_id=page_id, page_url=url, error=None)

    def _ensure_user_folder(self, client: Confluence, config: Any) -> str:
        existing = client.get_page_by_title(
            space=config.confluence_space_key, title=config.user_display_name
        )
        if existing and existing.get("id"):
            return str(existing["id"])
        created = client.create_page(
            space=config.confluence_space_key,
            title=config.user_display_name,
            body="<p>Daily reports</p>",
            parent_id=config.confluence_parent_page_id,
        )
        return str(created["id"])

    def _upsert_daily_page(
        self,
        client: Confluence,
        config: Any,
        parent_id: str,
        target_date_iso: str,
        markdown_text: str,
    ) -> dict[str, Any]:
        body = markdown_to_storage(markdown_text)
        existing = client.get_page_by_title(
            space=config.confluence_space_key, title=target_date_iso
        )
        if existing and existing.get("id"):
            return client.update_page(
                page_id=existing["id"],
                title=target_date_iso,
                body=body,
            )
        return client.create_page(
            space=config.confluence_space_key,
            title=target_date_iso,
            body=body,
            parent_id=parent_id,
        )

    def _save_failed(self, markdown: str, target_date_iso: str, *, error: str) -> None:
        self._failed_dir.mkdir(parents=True, exist_ok=True)
        path = self._failed_dir / f"{target_date_iso}.md"
        path.write_text(markdown, encoding="utf-8")
        (self._failed_dir / f"{target_date_iso}.error.txt").write_text(error, encoding="utf-8")
