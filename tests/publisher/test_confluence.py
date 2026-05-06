from __future__ import annotations

from datetime import date
from pathlib import Path
from unittest.mock import MagicMock

from daily_report.publisher.confluence import (
    ConfluencePublisher,
    PublishResult,
    build_meta_banner,
    markdown_to_storage,
)


def _fake_config() -> MagicMock:
    cfg = MagicMock()
    cfg.atlassian_base_url = "https://co.atlassian.net"
    cfg.atlassian_user_email = "[email protected]"
    cfg.atlassian_api_token = "tok"
    cfg.confluence_space_key = "DAILY"
    cfg.confluence_parent_page_id = "1000"
    cfg.user_display_name = "홍길동"
    return cfg


def test_markdown_to_storage_basic() -> None:
    out = markdown_to_storage("# title\n\n- a\n- b\n")
    assert "<h1>title</h1>" in out
    assert "<li>a</li>" in out


def test_publish_creates_user_folder_when_missing(mocker, tmp_path: Path) -> None:  # type: ignore[no-untyped-def]
    fake = MagicMock()
    fake.get_page_by_title.side_effect = [None, None]
    fake.create_page.side_effect = [
        {"id": "2000", "title": "홍길동"},  # user folder created
        {"id": "3000", "title": "2026-04-30"},  # daily page created
    ]
    mocker.patch("daily_report.publisher.confluence.Confluence", return_value=fake)

    pub = ConfluencePublisher(failed_dir=tmp_path / "failed")
    result = pub.publish(
        markdown="# hi",
        target_date_iso="2026-04-30",
        config=_fake_config(),
    )

    assert isinstance(result, PublishResult)
    assert result.ok is True
    assert result.page_id == "3000"
    assert fake.create_page.call_count == 2


def test_publish_updates_existing_page(mocker, tmp_path: Path) -> None:  # type: ignore[no-untyped-def]
    fake = MagicMock()
    fake.get_page_by_title.side_effect = [
        {"id": "2000", "title": "홍길동"},
        {"id": "3000", "title": "2026-04-30", "version": {"number": 1}},
    ]
    fake.update_page.return_value = {"id": "3000"}
    mocker.patch("daily_report.publisher.confluence.Confluence", return_value=fake)

    pub = ConfluencePublisher(failed_dir=tmp_path / "failed")
    result = pub.publish(markdown="# hi", target_date_iso="2026-04-30", config=_fake_config())

    assert result.ok is True
    assert fake.update_page.called
    assert not fake.create_page.called


def test_publish_writes_failed_file_on_error(mocker, tmp_path: Path) -> None:  # type: ignore[no-untyped-def]
    fake = MagicMock()
    fake.get_page_by_title.side_effect = RuntimeError("502 Bad Gateway")
    mocker.patch("daily_report.publisher.confluence.Confluence", return_value=fake)

    failed_dir = tmp_path / "failed"
    pub = ConfluencePublisher(failed_dir=failed_dir)
    result = pub.publish(markdown="# hi", target_date_iso="2026-04-30", config=_fake_config())

    assert result.ok is False
    assert "502" in (result.error or "")
    saved = list(failed_dir.glob("*.md"))
    assert saved and saved[0].read_text(encoding="utf-8") == "# hi"


def test_build_meta_banner_late_report() -> None:
    """target != today면 보고 대상 + 작성일 + 작성자가 모두 표시돼야 한다."""
    # 2026-04-29 = 수요일, 2026-04-30 = 목요일
    banner = build_meta_banner(
        target_date=date(2026, 4, 29),
        today=date(2026, 4, 30),
        user_display_name="홍길동",
        language="ko",
    )
    assert "보고 대상" in banner
    assert "2026-04-29" in banner
    assert "(수)" in banner
    assert "2026-04-30" in banner
    assert "(목)" in banner
    assert "홍길동" in banner


def test_build_meta_banner_same_day_omits_target() -> None:
    """target == today면 작성일/작성자만 표시 (보고 대상 라벨 없이)."""
    banner = build_meta_banner(
        target_date=date(2026, 4, 30),
        today=date(2026, 4, 30),
        user_display_name="홍길동",
        language="ko",
    )
    assert "보고 대상" not in banner
    assert "2026-04-30" in banner
    assert "홍길동" in banner


def test_build_meta_banner_english() -> None:
    banner = build_meta_banner(
        target_date=date(2026, 4, 29),
        today=date(2026, 4, 30),
        user_display_name="John",
        language="en",
    )
    assert "Reporting" in banner or "Report" in banner
    assert "(Wed)" in banner
    assert "(Thu)" in banner
