from __future__ import annotations

from pathlib import Path

import pytest


@pytest.fixture
def fixtures_dir() -> Path:
    return Path(__file__).parent / "fixtures"


@pytest.fixture
def tmp_data_dir(tmp_path: Path) -> Path:
    for sub in ("raw", "prompts", "drafts", "approved", "failed"):
        (tmp_path / sub).mkdir(parents=True, exist_ok=True)
    return tmp_path
