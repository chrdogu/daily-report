from __future__ import annotations

from daily_report.redact import redact


def test_redacts_aws_access_key() -> None:
    text = "export AWS_ACCESS_KEY_ID=AKIAIOSFODNN7EXAMPLE"
    out = redact(text)
    assert "AKIAIOSFODNN7EXAMPLE" not in out
    assert "[REDACTED:aws_access_key]" in out


def test_redacts_atlassian_token() -> None:
    text = "ATATT3xFfGN0VfXqQa1bC2dE3fG4hH5iI6jJ7kK8lL9mM0nN"
    out = redact(text)
    assert "ATATT3xFfGN0" not in out


def test_redacts_bearer_token() -> None:
    text = "curl -H 'Authorization: Bearer abc.def.ghi'"
    out = redact(text)
    assert "abc.def.ghi" not in out
    assert "[REDACTED:bearer]" in out


def test_redacts_kv_password() -> None:
    text = "psql --password=hunter2 -h db"
    out = redact(text)
    assert "hunter2" not in out


def test_preserves_normal_text() -> None:
    text = "git commit -m 'feat: add login button'"
    assert redact(text) == text


def test_redacts_in_multiline() -> None:
    text = "first line\nAKIAIOSFODNN7EXAMPLE\nlast line"
    out = redact(text)
    assert "AKIAIOSFODNN7EXAMPLE" not in out
    assert "first line" in out
    assert "last line" in out
