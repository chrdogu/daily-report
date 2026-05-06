from __future__ import annotations

from pathlib import Path
from zoneinfo import ZoneInfo

import pytest

from daily_report.config import Config, ConfigError, load_config


def write_env(path: Path, content: str) -> Path:
    env_path = path / ".env"
    env_path.write_text(content, encoding="utf-8")
    return env_path


_BASE_ENV = """
ATLASSIAN_BASE_URL=https://co.atlassian.net
ATLASSIAN_USER_EMAIL=user@co.atlassian.net
ATLASSIAN_API_TOKEN=t
CONFLUENCE_SPACE_KEY=D
CONFLUENCE_PARENT_PAGE_ID=1
AI_CLI=claude
AI_CLI_PROMPT_FLAG=-p
USER_DISPLAY_NAME=N
""".strip()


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


def test_load_config_finds_env_in_cwd(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """env_file 인자 없이 호출하면 cwd의 .env를 자동 탐색해야 한다 (CLI 진입점)."""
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
""".strip(),
    )
    monkeypatch.chdir(tmp_path)
    config = load_config()
    assert config.atlassian_base_url == "https://co.atlassian.net"
    assert config.user_display_name == "N"


def test_load_config_no_env_file_no_env_vars_raises(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """cwd에 .env도 없고 환경 변수도 없으면 missing 에러."""
    monkeypatch.chdir(tmp_path)
    with pytest.raises(ConfigError, match="필수 환경 변수 누락"):
        load_config()


def test_default_report_tz_is_asia_seoul(tmp_path: Path) -> None:
    write_env(tmp_path, _BASE_ENV)
    config = load_config(env_file=tmp_path / ".env")
    assert config.tz == ZoneInfo("Asia/Seoul")


def test_report_tz_can_be_overridden(tmp_path: Path) -> None:
    write_env(tmp_path, _BASE_ENV + "\nREPORT_TZ=UTC\n")
    config = load_config(env_file=tmp_path / ".env")
    assert config.tz == ZoneInfo("UTC")


def test_invalid_report_tz_raises(tmp_path: Path) -> None:
    write_env(tmp_path, _BASE_ENV + "\nREPORT_TZ=Mars/Olympus\n")
    with pytest.raises(ConfigError, match="REPORT_TZ"):
        load_config(env_file=tmp_path / ".env")
