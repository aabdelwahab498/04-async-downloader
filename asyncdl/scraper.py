# -*- coding: utf-8 -*-
"""الكشط: بنقرا الصفحات مع بعض، وبنطلّع منها البيانات اللي محتاجينها."""

from __future__ import annotations

import asyncio
import csv
import json
from dataclasses import asdict, dataclass
from pathlib import Path

import aiohttp
from bs4 import BeautifulSoup

from .engine import USER_AGENT, fetch_text


@dataclass
class Page:
    url: str
    ok: bool
    status: int | None = None
    title: str = ""
    links: int = 0
    matches: str = ""
    error: str | None = None


def parse_page(html: str, url: str, selector: str | None = None) -> Page:
    """دالة نقية: HTML جوّاها، Page برّاها. سهلة الاختبار من غير نت."""
    soup = BeautifulSoup(html, "html.parser")
    title = soup.title.get_text(strip=True) if soup.title else ""
    links = len(soup.find_all("a", href=True))
    matches = ""
    if selector:
        found = soup.select(selector)
        texts = [el.get_text(" ", strip=True) for el in found]
        matches = " | ".join(t for t in texts if t)[:500]
    return Page(url=url, ok=True, title=title, links=links, matches=matches)


async def scrape_all(
    urls: list[str],
    *,
    selector: str | None = None,
    concurrency: int = 5,
    timeout: float = 20.0,
) -> list[Page]:
    sem = asyncio.Semaphore(max(1, concurrency))
    connector = aiohttp.TCPConnector(limit=max(1, concurrency))
    pages: list[Page] = []

    async with aiohttp.ClientSession(
        connector=connector,
        timeout=aiohttp.ClientTimeout(total=timeout),
        headers={"User-Agent": USER_AGENT},
    ) as session:

        async def worker(url: str) -> Page:
            async with sem:
                try:
                    html = await fetch_text(session, url)
                except Exception as exc:  # noqa: BLE001 - بنسجّل الخطأ في الصف نفسه
                    return Page(url=url, ok=False, error=f"{type(exc).__name__}: {exc}")
                return parse_page(html, url, selector)

        pages = await asyncio.gather(*(worker(u) for u in urls))
    return pages


def save_pages(pages: list[Page], out: Path, fmt: str = "csv") -> Path:
    out.parent.mkdir(parents=True, exist_ok=True)
    if fmt == "json":
        out.write_text(
            json.dumps([asdict(p) for p in pages], ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        return out
    with out.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=list(Page.__dataclass_fields__))
        writer.writeheader()
        for page in pages:
            writer.writerow(asdict(page))
    return out
