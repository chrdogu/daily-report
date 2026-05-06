from __future__ import annotations

from pathlib import Path

import pytest

_ENV_KEYS_TO_CLEAR = (
    "ATLASSIAN_BASE_URL",
    "ATLASSIAN_USER_EMAIL",
    "ATLASSIAN_API_TOKEN",
    "CONFLUENCE_SPACE_KEY",
    "CONFLUENCE_PARENT_PAGE_ID",
    "AI_CLI",
    "AI_CLI_PROMPT_FLAG",
    "USER_DISPLAY_NAME",
    "JIRA_PROJECT_KEYS",
    "REPORT_LANGUAGE",
    "DATA_DIR",
    "LOG_LEVEL",
    "AI_CLI_TIMEOUT_S",
    "TERMINAL_FIRST_RUN_LIMIT",
    "REPORT_TZ",
)


@pytest.fixture(autouse=True)
def _clean_env(monkeypatch: pytest.MonkeyPatch) -> None:
    """\
    각 테스트 실행 전에 daily-report가 사용하는 환경 변수를 비운다.
    load_dotenv(override=True)는 .env에 있는 key만 덮어쓰므로,
    이전 테스트가 남긴 leftover가 다음 테스트의 missing 검증을 깨뜨릴 수 있다.
    """
    for key in _ENV_KEYS_TO_CLEAR:
        monkeypatch.delenv(key, raising=False)


@pytest.fixture
def fixtures_dir() -> Path:
    return Path(__file__).parent / "fixtures"


@pytest.fixture
def tmp_data_dir(tmp_path: Path) -> Path:
    for sub in ("raw", "prompts", "drafts", "approved", "failed"):
        (tmp_path / sub).mkdir(parents=True, exist_ok=True)
    return tmp_path
