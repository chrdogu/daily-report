from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import urlparse
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from dotenv import load_dotenv


class ConfigError(Exception):
    """설정 로드/검증 실패."""


@dataclass(frozen=True, slots=True)
class Config:
    atlassian_base_url: str
    atlassian_user_email: str
    atlassian_api_token: str
    confluence_space_key: str
    confluence_parent_page_id: str
    ai_cli: str
    ai_cli_prompt_flag: str
    user_display_name: str
    jira_project_keys: list[str] = field(default_factory=list)
    report_language: str = "ko"
    data_dir: Path = field(default_factory=lambda: Path("./data"))
    log_level: str = "INFO"
    ai_cli_timeout_s: int = 180
    terminal_first_run_limit: int = 100
    tz: ZoneInfo = field(default_factory=lambda: ZoneInfo("Asia/Seoul"))


_REQUIRED = (
    "ATLASSIAN_BASE_URL",
    "ATLASSIAN_USER_EMAIL",
    "ATLASSIAN_API_TOKEN",
    "CONFLUENCE_SPACE_KEY",
    "CONFLUENCE_PARENT_PAGE_ID",
    "AI_CLI",
    "AI_CLI_PROMPT_FLAG",
    "USER_DISPLAY_NAME",
)


def load_config(env_file: Path | None = None) -> Config:
    if env_file is None:
        # CLI 진입점은 cwd의 .env만 본다 (부모 디렉토리로 walk-up 안 함).
        # 못 찾으면 환경 변수만 사용 (CI/배포 환경 호환).
        candidate = Path.cwd() / ".env"
        if candidate.exists():
            load_dotenv(candidate, override=True)
    else:
        if not env_file.exists():
            raise ConfigError(f".env 파일을 찾을 수 없습니다: {env_file}")
        load_dotenv(env_file, override=True)

    missing = [k for k in _REQUIRED if not os.getenv(k)]
    if missing:
        raise ConfigError(f"필수 환경 변수 누락: {', '.join(missing)}")

    base_url = os.environ["ATLASSIAN_BASE_URL"]
    parsed = urlparse(base_url)
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        raise ConfigError(f"ATLASSIAN_BASE_URL 형식 오류: {base_url}")

    raw_keys = os.getenv("JIRA_PROJECT_KEYS", "").strip()
    project_keys = [k.strip() for k in raw_keys.split(",") if k.strip()] if raw_keys else []

    tz_name = os.getenv("REPORT_TZ", "Asia/Seoul").strip() or "Asia/Seoul"
    try:
        tz = ZoneInfo(tz_name)
    except ZoneInfoNotFoundError as exc:
        raise ConfigError(f"REPORT_TZ 잘못된 timezone: {tz_name}") from exc

    return Config(
        atlassian_base_url=base_url.rstrip("/"),
        atlassian_user_email=os.environ["ATLASSIAN_USER_EMAIL"],
        atlassian_api_token=os.environ["ATLASSIAN_API_TOKEN"],
        confluence_space_key=os.environ["CONFLUENCE_SPACE_KEY"],
        confluence_parent_page_id=os.environ["CONFLUENCE_PARENT_PAGE_ID"],
        ai_cli=os.environ["AI_CLI"],
        ai_cli_prompt_flag=os.environ["AI_CLI_PROMPT_FLAG"],
        user_display_name=os.environ["USER_DISPLAY_NAME"],
        jira_project_keys=project_keys,
        report_language=os.getenv("REPORT_LANGUAGE", "ko"),
        data_dir=Path(os.getenv("DATA_DIR", "./data")),
        log_level=os.getenv("LOG_LEVEL", "INFO"),
        ai_cli_timeout_s=_int_env("AI_CLI_TIMEOUT_S", 180),
        terminal_first_run_limit=_int_env("TERMINAL_FIRST_RUN_LIMIT", 100),
        tz=tz,
    )


def _int_env(key: str, default: int) -> int:
    raw = os.getenv(key)
    if raw is None or not raw.strip():
        return default
    try:
        return int(raw.strip())
    except ValueError as exc:
        raise ConfigError(f"{key} 형식 오류 (정수 필요): {raw}") from exc
