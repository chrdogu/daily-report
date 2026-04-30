from __future__ import annotations

from pathlib import Path
from unittest.mock import MagicMock

from daily_report.review.cli_review import (
    ReviewDecision,
    ReviewOutcome,
    review_markdown,
)


def test_approve_with_y(mocker, tmp_path: Path) -> None:  # type: ignore[no-untyped-def]
    mocker.patch("daily_report.review.cli_review._render", return_value=None)
    mocker.patch("daily_report.review.cli_review._prompt_choice", return_value="y")

    outcome = review_markdown("# hi", workdir=tmp_path)
    assert outcome.decision == ReviewDecision.APPROVED
    assert outcome.markdown == "# hi"


def test_cancel_with_n(mocker, tmp_path: Path) -> None:  # type: ignore[no-untyped-def]
    mocker.patch("daily_report.review.cli_review._render", return_value=None)
    mocker.patch("daily_report.review.cli_review._prompt_choice", return_value="n")

    outcome = review_markdown("# hi", workdir=tmp_path)
    assert outcome.decision == ReviewDecision.CANCELLED


def test_edit_then_approve(mocker, tmp_path: Path) -> None:  # type: ignore[no-untyped-def]
    mocker.patch("daily_report.review.cli_review._render", return_value=None)
    mocker.patch(
        "daily_report.review.cli_review._prompt_choice",
        side_effect=["e", "y"],
    )
    edited_md = "# hi (edited)"
    mocker.patch(
        "daily_report.review.cli_review._open_editor", return_value=edited_md
    )

    outcome = review_markdown("# hi", workdir=tmp_path)
    assert outcome.decision == ReviewDecision.APPROVED
    assert outcome.markdown == edited_md


def test_regenerate_returns_regenerate(mocker, tmp_path: Path) -> None:  # type: ignore[no-untyped-def]
    mocker.patch("daily_report.review.cli_review._render", return_value=None)
    mocker.patch("daily_report.review.cli_review._prompt_choice", return_value="r")

    outcome = review_markdown("# hi", workdir=tmp_path)
    assert outcome.decision == ReviewDecision.REGENERATE


def test_outcome_dataclass() -> None:
    o = ReviewOutcome(decision=ReviewDecision.APPROVED, markdown="x")
    assert o.decision is ReviewDecision.APPROVED
