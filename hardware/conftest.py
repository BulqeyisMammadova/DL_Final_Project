"""Keep even read-only preference lookups away from the operator's profile."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))


@pytest.fixture(autouse=True)
def isolated_settings(tmp_path, monkeypatch):
    for key in ("LOCALAPPDATA", "USERPROFILE", "HOME"):
        monkeypatch.setenv(key, str(tmp_path))
