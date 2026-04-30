from __future__ import annotations

from pathlib import Path

import pytest

from daily_report.config import Config, ConfigError, load_config


def write_env(path: Path, content: str) -> Path:
    env_path = path / ".env"
    env_path.write_text(content, encoding="utf-8")
    return env_path


def test_load_config_from_env_file(tmp_path: Path) -> None:
    write_env(
        tmp_path,
        """
ATLASSIAN_BASE_URL=https://co.atlassian.net
ATLASSIAN_USER_EMAIL=user@co.atlassian.net
ATLASSIAN_API_TOKEN=token123
CONFLUENCE_SPACE_KEY=DAILY
CONFLUENCE_PARENT_PAGE_ID=999
AI_CLI=claude
AI_CLI_PROMPT_FLAG=-p
USER_DISPLAY_NAME=홍길동
""".strip(),
    )
    config = load_config(env_file=tmp_path / ".env")
    assert isinstance(config, Config)
    assert config.atlassian_base_url == "https://co.atlassian.net"
    assert config.user_display_name == "홍길동"
    assert config.report_language == "ko"
    assert config.data_dir == Path("./data")


def test_missing_required_field_raises(tmp_path: Path) -> None:
    write_env(tmp_path, "ATLASSIAN_BASE_URL=https://co.atlassian.net")
    with pytest.raises(ConfigError) as exc_info:
        load_config(env_file=tmp_path / ".env")
    assert "ATLASSIAN_USER_EMAIL" in str(exc_info.value)


def test_invalid_url_raises(tmp_path: Path) -> None:
    write_env(
        tmp_path,
        """
ATLASSIAN_BASE_URL=not-a-url
ATLASSIAN_USER_EMAIL=user@co.atlassian.net
ATLASSIAN_API_TOKEN=t
CONFLUENCE_SPACE_KEY=D
CONFLUENCE_PARENT_PAGE_ID=1
AI_CLI=claude
AI_CLI_PROMPT_FLAG=-p
USER_DISPLAY_NAME=N
""".strip(),
    )
    with pytest.raises(ConfigError, match="ATLASSIAN_BASE_URL"):
        load_config(env_file=tmp_path / ".env")


def test_jira_project_keys_parses_csv(tmp_path: Path) -> None:
    write_env(
        tmp_path,
        """
ATLASSIAN_BASE_URL=https://co.atlassian.net
ATLASSIAN_USER_EMAIL=user@co.atlassian.net
ATLASSIAN_API_TOKEN=t
CONFLUENCE_SPACE_KEY=D
CONFLUENCE_PARENT_PAGE_ID=1
AI_CLI=claude
AI_CLI_PROMPT_FLAG=-p
USER_DISPLAY_NAME=N
JIRA_PROJECT_KEYS=PROJ,INFRA, TEAM
""".strip(),
    )
    config = load_config(env_file=tmp_path / ".env")
    assert config.jira_project_keys == ["PROJ", "INFRA", "TEAM"]
