# -*- coding: utf-8 -*-
"""اختبارات المحرك: الدوال النقية + تنزيل حقيقي من سيرفر محلي."""

from __future__ import annotations

import asyncio
import json
from pathlib import Path

import pytest

from asyncdl.engine import (
    _unique_names,
    download_all,
    filename_for,
    retry_delay,
    sha256_of,
)


@pytest.mark.parametrize(
    ("url", "expected"),
    [
        ("https://example.com/", "index.html"),
        ("https://example.com/file.txt", "file.txt"),
        ("https://example.com/dir/report%202026.pdf", "report_2026.pdf"),
        ("https://example.com/a b.txt", "a_b.txt"),
        ("https://example.com/%D8%B9%D8%B1%D8%A8%D9%8A.txt", "عربي.txt"),
    ],
)
def test_filename_for(url: str, expected: str) -> None:
    assert filename_for(url) == expected


def test_unique_names_does_not_overwrite() -> None:
    names = _unique_names(["https://a.com/x.txt", "https://b.com/x.txt", "https://c.com/x.txt"])
    assert len(set(names.values())) == 3


def test_retry_delay_grows_and_is_capped() -> None:
    assert retry_delay(0) < retry_delay(1) < retry_delay(2)
    assert retry_delay(10, cap=5.0) <= 5.25


def test_sha256_of(tmp_path: Path) -> None:
    f = tmp_path / "x.txt"
    f.write_text("hello", encoding="utf-8")
    assert sha256_of(f) == "2cf24dba5fb0a30e26e83b2ac5b9e29e1b161e5c1fa7425e73043362938b9824"


def test_download_all_against_local_server(local_site: str, tmp_path: Path) -> None:
    urls = [f"{local_site}/a.txt", f"{local_site}/b.txt", f"{local_site}/page.html"]
    results = asyncio.run(download_all(urls, tmp_path / "out", concurrency=3, retries=1))

    assert [r.ok for r in results] == [True, True, True]
    assert (tmp_path / "out" / "a.txt").read_text(encoding="utf-8").startswith("أهلا")
    assert all(r.sha256 and len(r.sha256) == 64 for r in results)

    manifest = json.loads((tmp_path / "out" / "manifest.json").read_text(encoding="utf-8"))
    assert len(manifest) == 3
    assert manifest[0]["url"] == urls[0]


def test_404_is_reported_not_raised(local_site: str, tmp_path: Path) -> None:
    results = asyncio.run(download_all([f"{local_site}/missing.txt"], tmp_path / "o"))
    assert results[0].ok is False
    assert results[0].status == 404


def test_retries_a_503_then_succeeds(local_site: str, tmp_path: Path) -> None:
    results = asyncio.run(
        download_all([f"{local_site}/flaky.txt"], tmp_path / "o", retries=2)
    )
    assert results[0].ok is True
    assert (tmp_path / "o" / "flaky.txt").read_text(encoding="utf-8") == "مرة واحدة بس"


def test_second_run_skips_existing_files(local_site: str, tmp_path: Path) -> None:
    url = f"{local_site}/a.txt"
    first = asyncio.run(download_all([url], tmp_path / "o"))
    second = asyncio.run(download_all([url], tmp_path / "o"))
    assert first[0].size == second[0].size
    assert second[0].seconds == 0.0
