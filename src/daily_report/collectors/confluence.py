from __future__ import annotations

from datetime import date
from typing import Any

from atlassian import Confluence

from daily_report.collectors.base import ActivityItem, CollectorResult


class ConfluenceCollector:
    name = "confluence"

    def collect(self, target_date: date, config: Any) -> CollectorResult:
        try:
            client = Confluence(
                url=config.atlassian_base_url,
                username=config.atlassian_user_email,
                password=config.atlassian_api_token,
                cloud=True,
            )
            cql = (
                "type = page AND contributor = currentUser() "
                f'AND lastModified >= "{target_date.isoformat()}" '
                'ORDER BY lastModified DESC'
            )
            response = client.cql(cql, limit=50)
        except Exception as exc:  # noqa: BLE001
            return CollectorResult(items=[], errors=[f"confluence: {exc}"])

        items: list[ActivityItem] = []
        for entry in response.get("results", []):
            content = entry.get("content") or {}
            page_id = content.get("id", "?")
            title = content.get("title", "(untitled)")
            web_path = ((content.get("_links") or {}).get("webui")) or ""
            url = f"{config.atlassian_base_url.rstrip('/')}{web_path}" if web_path else None
            items.append(
                ActivityItem(
                    source="confluence",
                    title=title,
                    body=f"page id: {page_id}, lastModified: {entry.get('lastModified', '')}",
                    url=url,
                    extra={"page_id": page_id},
                )
            )
        return CollectorResult(items=items, errors=[])
