from __future__ import annotations

import subprocess
from unittest.mock import MagicMock

from daily_report.generator.ai_runner import AiRunResult, run_ai


def test_run_ai_success(mocker) -> None:  # type: ignore[no-untyped-def]
    completed = MagicMock(returncode=0, stdout="# 보고서\n내용", stderr="")
    mocker.patch("subprocess.run", return_value=completed)

    res = run_ai(prompt="hi", cli="claude", prompt_flag="-p", timeout=5)
    assert isinstance(res, AiRunResult)
    assert res.ok is True
    assert "보고서" in res.markdown
    assert res.error is None


def test_run_ai_nonzero_exit(mocker) -> None:  # type: ignore[no-untyped-def]
    completed = MagicMock(returncode=1, stdout="", stderr="auth error")
    mocker.patch("subprocess.run", return_value=completed)

    res = run_ai(prompt="hi", cli="claude", prompt_flag="-p", timeout=5)
    assert res.ok is False
    assert res.error and "auth error" in res.error


def test_run_ai_timeout(mocker) -> None:  # type: ignore[no-untyped-def]
    mocker.patch(
        "subprocess.run",
        side_effect=subprocess.TimeoutExpired(cmd="claude", timeout=1),
    )
    res = run_ai(prompt="hi", cli="claude", prompt_flag="-p", timeout=1)
    assert res.ok is False
    assert "timeout" in (res.error or "").lower()


def test_run_ai_cli_not_found(mocker) -> None:  # type: ignore[no-untyped-def]
    mocker.patch("subprocess.run", side_effect=FileNotFoundError("no claude"))
    res = run_ai(prompt="hi", cli="claude", prompt_flag="-p", timeout=5)
    assert res.ok is False
    assert "not found" in (res.error or "").lower()


def test_run_ai_passes_prompt_via_flag(mocker) -> None:  # type: ignore[no-untyped-def]
    completed = MagicMock(returncode=0, stdout="ok", stderr="")
    sp = mocker.patch("subprocess.run", return_value=completed)

    run_ai(prompt="hello", cli="claude", prompt_flag="-p", timeout=5)
    args = sp.call_args.args[0]
    assert args[0] == "claude"
    assert "-p" in args
    assert "hello" in args
