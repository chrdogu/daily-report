from __future__ import annotations

from datetime import date, timedelta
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
            jql = self._build_jql(target_date, config)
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
    def _build_jql(target_date: date, config: Any) -> str:
        # JQL의 datetime은 사용자(또는 issuer) profile timezone에서 해석된다.
        # daily-report는 PC에서 돌고 사용자 profile과 OS tz가 보통 같다고 가정한다.
        start = f"{target_date.isoformat()} 00:00"
        end = f"{(target_date + timedelta(days=1)).isoformat()} 00:00"
        clauses = [
            "assignee = currentUser()",
            f'updated >= "{start}"',
            f'updated < "{end}"',
        ]
        if config.jira_project_keys:
            clauses.append("project in (" + ", ".join(config.jira_project_keys) + ")")
        return " AND ".join(clauses) + " ORDER BY updated DESC"
