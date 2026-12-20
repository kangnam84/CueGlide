"""Keep packaged user guides identical to their documentation sources."""
from pathlib import Path

import pytest


ROOT = Path(__file__).resolve().parents[1]


@pytest.mark.parametrize("language", ["ko", "en", "ja", "zh"])
def test_packaged_guide_matches_source(language):
    source = Path("docs/guide") / f"{language}.md"
    packaged = Path("cueglide/hud/guide") / f"{language}.md"
    for relative in (source, packaged):
        assert (ROOT / relative).is_file(), f"Missing guide: {relative.as_posix()}"
    assert (ROOT / packaged).read_bytes() == (ROOT / source).read_bytes(), (
        f"Guide byte mismatch: {packaged.as_posix()} differs from "
        f"{source.as_posix()}. Sync the packaged file from the documentation source."
    )
