from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

import markdown as md
from atlassian import Confluence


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


class ConfluencePublisher:
    def __init__(self, *, failed_dir: Path) -> None:
        self._failed_dir = failed_dir

    def publish(
        self, *, markdown: str, target_date_iso: str, config: Any
    ) -> PublishResult:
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
        (self._failed_dir / f"{target_date_iso}.error.txt").write_text(
            error, encoding="utf-8"
        )
