"""Unit tests for Freesound API v2 client (license filtering + shortlist download)."""

from __future__ import annotations

import json
from io import BytesIO
from pathlib import Path
from unittest.mock import patch

import pytest

from src.voice.audio_library import load_licensed_library
from src.voice.freesound import (
    FreesoundConfigError,
    download_freesound_candidate,
    is_commercial_cc_license,
    search_freesound,
)


def test_is_commercial_cc_license_filters_correctly() -> None:
    assert is_commercial_cc_license("https://creativecommons.org/publicdomain/zero/1.0/")
    assert is_commercial_cc_license("https://creativecommons.org/licenses/by/4.0/")
    assert not is_commercial_cc_license("https://creativecommons.org/licenses/by-nc/4.0/")
    assert not is_commercial_cc_license("https://creativecommons.org/licenses/by-sa/4.0/")
    assert not is_commercial_cc_license("https://creativecommons.org/licenses/by-nd/4.0/")


def test_search_freesound_requires_api_key(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("FREESOUND_API_KEY", raising=False)
    with pytest.raises(FreesoundConfigError):
        search_freesound("lofi chill")


def test_search_and_download_produces_valid_licensed_asset(tmp_path: Path) -> None:
    fake_api_resp = {
        "results": [
            {
                "id": 101,
                "name": "Calm LoFi Loop",
                "username": "beatmaker",
                "duration": 35.0,
                "license": "https://creativecommons.org/licenses/by/4.0/",
                "url": "https://freesound.org/s/101/",
                "previews": {"preview-hq-mp3": "https://cdn.freesound.org/previews/101-hq.mp3"},
            },
            {
                "id": 102,
                "name": "NonCommercial Track",
                "username": "nc_user",
                "duration": 40.0,
                "license": "https://creativecommons.org/licenses/by-nc/4.0/",
                "url": "https://freesound.org/s/102/",
                "previews": {"preview-hq-mp3": "https://cdn.freesound.org/previews/102-hq.mp3"},
            },
        ]
    }

    class _FakeResp:
        def __init__(self, data: bytes) -> None:
            self._buf = BytesIO(data)

        def read(self) -> bytes:
            return self._buf.read()

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

    with patch("src.voice.freesound.urlopen", return_value=_FakeResp(json.dumps(fake_api_resp).encode())):
        results = search_freesound("lofi", api_key="dummy_key")
    assert len(results) == 1
    assert results[0].sound_id == 101
    assert results[0].attribution_required is True

    with patch("src.voice.freesound.urlopen", return_value=_FakeResp(b"ID3fake_mp3_bytes")):
        mp3_path = download_freesound_candidate(results[0], tmp_path, api_key="dummy_key")

    valid, warnings = load_licensed_library(tmp_path)
    assert warnings == []
    assert len(valid) == 1
    assert valid[0].audio_path == mp3_path
