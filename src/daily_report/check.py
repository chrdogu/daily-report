"""사용자 환경(셸 셋업 등)에 대한 사전 검증 helper.

`daily-report --check`에서 호출되며, 셋업 단계에서 발견할 수 있는
사일런트 데이터 손실을 막는다 (예: bash without HISTTIMEFORMAT).
"""

from __future__ import annotations

import os

_HISTTIMEFORMAT_HINT = (
    "bash 환경에서 HISTTIMEFORMAT이 설정되어 있지 않습니다.\n"
    "과거 날짜 보고서를 정확히 만들려면 ~/.bashrc에 다음을 추가하고 새 셸을 여세요:\n"
    '    export HISTTIMEFORMAT="%Y-%m-%d %H:%M:%S "\n'
    "(이미 누적된 history에는 timestamp가 붙지 않아 과거 보고서가 비어 보일 수 있습니다.)"
)


def verify_shell_setup() -> str | None:
    """셸 셋업이 daily-report의 day-window 정책과 호환되는지 검증.

    반환:
        문제 메시지(string) 또는 None(이상 없음).
    """
    shell = os.environ.get("SHELL", "")
    if _is_bash(shell) and not _histtimeformat_set():
        return _HISTTIMEFORMAT_HINT
    return None


def _is_bash(shell: str) -> bool:
    if not shell:
        return False
    name = shell.rsplit("/", 1)[-1]
    return name == "bash"


def _histtimeformat_set() -> bool:
    raw = os.environ.get("HISTTIMEFORMAT")
    return bool(raw and raw.strip())
