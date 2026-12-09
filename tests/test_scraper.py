# -*- coding: utf-8 -*-
"""اختبارات الكشط: التحليل من غير نت، والتشغيل على سيرفر محلي."""

from __future__ import annotations

import asyncio
import csv
import json
from pathlib import Path

from asyncdl.scraper import Page, parse_page, save_pages, scrape_all

HTML = """<html><head><title>صفحة تجربة</title></head><body>
<h2>أول قسم</h2><h2>تاني قسم</h2>
<a href="/a">أ</a><a href="/b">ب</a>
</body></html>"""


def test_parse_page_reads_title_links_and_selector() -> None:
    page = parse_page(HTML, "https://example.com/x", "h2")
    assert page.ok is True
    assert page.title == "صفحة تجربة"
    assert page.links == 2
    assert page.matches == "أول قسم | تاني قسم"


def test_parse_page_without_selector() -> None:
    page = parse_page(HTML, "https://example.com/x")
    assert page.matches == ""


def test_save_pages_csv_and_json(tmp_path: Path) -> None:
    pages = [Page(url="https://a.com", ok=True, title="أ", links=3)]
    csv_path = save_pages(pages, tmp_path / "p.csv", fmt="csv")
    rows = list(csv.DictReader(csv_path.open(encoding="utf-8")))
    assert rows[0]["url"] == "https://a.com"

    json_path = save_pages(pages, tmp_path / "p.json", fmt="json")
    assert json.loads(json_path.read_text(encoding="utf-8"))[0]["links"] == 3


def test_scrape_all_on_local_server(local_site: str) -> None:
    pages = asyncio.run(
        scrape_all([f"{local_site}/page.html", f"{local_site}/nope.html"], selector="h2")
    )
    assert pages[0].ok is True
    assert pages[0].title == "صفحة تجربة"
    assert pages[0].matches == "أول قسم | تاني قسم"
    assert pages[1].ok is False
