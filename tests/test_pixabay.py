"""Tests for human-in-the-loop Pixabay client."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.vision.pixabay import PixabayCandidate, download_pixabay_choice, search_pixabay_photos


def test_search_pixabay_uses_24h_cache(tmp_path: Path) -> None:
    sample = {
        "hits": [
            {
                "id": 101,
                "pageURL": "https://pixabay.com/photos/coins-101/",
                "previewURL": "https://cdn.pixabay.com/p101.jpg",
                "webformatURL": "https://pixabay.com/get/w101.jpg",
                "largeImageURL": "https://pixabay.com/get/l101.jpg",
                "imageWidth": 1920,
                "imageHeight": 1280,
                "tags": "coins, finance, chart",
                "user": "finauthor",
                "user_id": 42,
            }
        ]
    }
    mock_resp = MagicMock()
    mock_resp.json.return_value = sample
    mock_resp.raise_for_status.return_value = None

    with patch("src.vision.pixabay.httpx.Client") as mock_client_cls:
        mock_client = mock_client_cls.return_value.__enter__.return_value
        mock_client.get.return_value = mock_resp

        res1 = search_pixabay_photos("coins chart", cache_dir=tmp_path, api_key="test-key")
        res2 = search_pixabay_photos("coins chart", cache_dir=tmp_path, api_key="test-key")

    assert mock_client.get.call_count == 1
    assert len(res1) == 1
    assert res1 == res2
    assert res1[0].credit == "Image by finauthor on Pixabay"


def test_search_pixabay_requires_key_when_uncached(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("PIXABAY_API_KEY", raising=False)
    with pytest.raises(ValueError, match="PIXABAY_API_KEY"):
        search_pixabay_photos("uncached query", cache_dir=tmp_path)


def test_download_pixabay_choice_writes_image_and_license(tmp_path: Path) -> None:
    cand = PixabayCandidate(
        id=202,
        page_url="https://pixabay.com/photos/coins-202/",
        preview_url="https://cdn.pixabay.com/p202.jpg",
        large_image_url="https://pixabay.com/get/l202.jpg",
        width=1920,
        height=1080,
        tags="coins, growth",
        user="alice",
        user_id=7,
    )
    mock_resp = MagicMock()
    mock_resp.content = b"fake-jpeg-bytes"
    mock_resp.raise_for_status.return_value = None

    with patch("src.vision.pixabay.httpx.Client") as mock_client_cls:
        mock_client = mock_client_cls.return_value.__enter__.return_value
        mock_client.get.return_value = mock_resp
        img_path, meta_path = download_pixabay_choice(cand, tmp_path, filename="bg.jpg")

    assert img_path.read_bytes() == b"fake-jpeg-bytes"
    meta = json.loads(meta_path.read_text(encoding="utf-8"))
    assert meta["attribution"] == "Image by alice on Pixabay"
    assert meta["pixabay_id"] == 202
