from __future__ import annotations

import pytest

from daily_report.check import verify_shell_setup


def test_bash_without_histtimeformat_returns_error(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SHELL", "/bin/bash")
    monkeypatch.delenv("HISTTIMEFORMAT", raising=False)
    err = verify_shell_setup()
    assert err is not None
    assert "HISTTIMEFORMAT" in err


def test_bash_with_histtimeformat_returns_none(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SHELL", "/bin/bash")
    monkeypatch.setenv("HISTTIMEFORMAT", "%Y-%m-%d %H:%M:%S ")
    assert verify_shell_setup() is None


def test_bash_with_blank_histtimeformat_returns_error(monkeypatch: pytest.MonkeyPatch) -> None:
    """공백만 들어있는 HISTTIMEFORMAT은 사실상 미설정과 동일."""
    monkeypatch.setenv("SHELL", "/usr/bin/bash")
    monkeypatch.setenv("HISTTIMEFORMAT", "   ")
    err = verify_shell_setup()
    assert err is not None
    assert "HISTTIMEFORMAT" in err


def test_zsh_skips_bash_check(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SHELL", "/bin/zsh")
    monkeypatch.delenv("HISTTIMEFORMAT", raising=False)
    assert verify_shell_setup() is None


def test_fish_skips_bash_check(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SHELL", "/usr/bin/fish")
    monkeypatch.delenv("HISTTIMEFORMAT", raising=False)
    assert verify_shell_setup() is None


def test_unknown_shell_skips_bash_check(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SHELL", "")
    monkeypatch.delenv("HISTTIMEFORMAT", raising=False)
    assert verify_shell_setup() is None
