from __future__ import annotations

import subprocess
from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class AiRunResult:
    ok: bool
    markdown: str
    error: str | None


def run_ai(*, prompt: str, cli: str, prompt_flag: str, timeout: int = 60) -> AiRunResult:
    cmd = [cli, prompt_flag, prompt]
    try:
        completed = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
        )
    except subprocess.TimeoutExpired:
        return AiRunResult(ok=False, markdown="", error=f"AI CLI timeout after {timeout}s")
    except FileNotFoundError:
        return AiRunResult(
            ok=False, markdown="", error=f"AI CLI not found: {cli} (PATH 확인 필요)"
        )
    except OSError as exc:
        return AiRunResult(ok=False, markdown="", error=f"AI CLI exec error: {exc}")

    if completed.returncode != 0:
        return AiRunResult(
            ok=False,
            markdown=completed.stdout,
            error=completed.stderr.strip() or f"exit {completed.returncode}",
        )
    return AiRunResult(ok=True, markdown=completed.stdout.strip(), error=None)


def fallback_markdown(prompt: str, error: str) -> str:
    """AI 호출 실패 시 raw prompt를 그대로 보여주는 fallback."""
    return (
        f"> [!warning] AI 보고서 생성 실패: {error}\n"
        "> 아래는 수집된 raw data를 정리한 fallback 입니다.\n\n"
        "---\n\n"
        + prompt.split("=== Raw Data ===\n", maxsplit=1)[-1]
    )
