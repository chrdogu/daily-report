from __future__ import annotations

from datetime import date
from typing import Any

from atlassian import Jira

from daily_report.collectors.base import ActivityItem, CollectorResult


class JiraCollector:
    name = "jira"

    def collect(self, target_date: date, config: Any) -> CollectorResult:
        try:
            client = Jira(
                url=config.atlassian_base_url,
                username=config.atlassian_user_email,
                password=config.atlassian_api_token,
                cloud=True,
            )
            jql = self._build_jql(config)
            response = client.jql(jql, fields="summary,status,updated", limit=50)
        except Exception as exc:  # noqa: BLE001
            return CollectorResult(items=[], errors=[f"jira: {exc}"])

        items: list[ActivityItem] = []
        issues = (response or {}).get("issues") or []
        for issue in issues:
            key = issue.get("key", "?")
            fields = issue.get("fields") or {}
            summary = fields.get("summary", "")
            status = (fields.get("status") or {}).get("name", "")
            items.append(
                ActivityItem(
                    source="jira",
                    title=f"{key}: {summary}",
                    body=f"status: {status}",
                    url=f"{config.atlassian_base_url}/browse/{key}",
                    extra={"status": status, "updated": fields.get("updated")},
                )
            )
        return CollectorResult(items=items, errors=[])

    @staticmethod
    def _build_jql(config: Any) -> str:
        clauses = ["assignee = currentUser()", "updated >= -1d"]
        if config.jira_project_keys:
            clauses.append("project in (" + ", ".join(config.jira_project_keys) + ")")
        return " AND ".join(clauses) + " ORDER BY updated DESC"
