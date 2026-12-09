# -*- coding: utf-8 -*-
"""محرك التنزيل: كل اللينكات بتتفتح في نفس الوقت بـ asyncio.

الفكرة: الوقت الضايع في التنزيل مش في المعالجة، هو في الانتظار
(السيرفر بيجهّز الرد، الشبكة بتنقل البايتات). عشان كده بنستنى
كل اللينكات مع بعض بدل ما نستنى كل واحد لوحده.
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import os
import random
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, dataclass
from pathlib import Path
from urllib.parse import unquote, urlparse

import aiohttp

USER_AGENT = "asyncdl/1.0 (python course project)"
CHUNK = 64 * 1024
RETRY_STATUS = frozenset({408, 425, 429, 500, 502, 503, 504})


@dataclass
class Result:
    """نتيجة تنزيل ملف واحد."""

    url: str
    path: str | None = None
    ok: bool = False
    status: int | None = None
    size: int = 0
    seconds: float = 0.0
    error: str | None = None
    sha256: str | None = None

    def line(self) -> str:
        if not self.ok:
            return f"FAIL {self.url}  ({self.error})"
        assert self.path is not None
        return f"OK   {self.url} -> {self.path} ({self.size / 1024:.1f} KB, {self.seconds:.2f}s)"


def filename_for(url: str) -> str:
    """اسم ملف آمن من اللينك (من غير رموز تكسر المسار)."""
    name = unquote(Path(urlparse(url).path).name) or "index.html"
    safe = "".join(ch if (ch.isalnum() or ch in "._-") else "_" for ch in name)
    safe = safe.strip("._") or "index.html"
    return safe[:120]


def retry_delay(attempt: int, base: float = 1.0, cap: float = 10.0) -> float:
    """انتظار متزايد مع رعشة صغيرة، عشان ما نضربش السيرفر كله في نفس اللحظة."""
    return min(base * (2 ** attempt), cap) + random.uniform(0, 0.25)


def sha256_of(path: Path) -> str:
    """بصمة الملف. قراءة الملف من الديسك عملية blocking، فبنعملها في thread."""
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for block in iter(lambda: fh.read(CHUNK), b""):
            digest.update(block)
    return digest.hexdigest()


async def _download_one(
    session: aiohttp.ClientSession,
    url: str,
    target: Path,
    *,
    retries: int,
    force: bool,
) -> Result:
    started = time.perf_counter()
    part = target.with_suffix(target.suffix + ".part")

    if target.exists() and not force:
        # resume بسيط: الملف موجود وخلص قبل كده
        return Result(
            url=url,
            path=str(target),
            ok=True,
            size=target.stat().st_size,
            seconds=0.0,
            error=None,
        )

    last_error = "unknown error"
    for attempt in range(retries + 1):
        try:
            async with session.get(url) as resp:
                if resp.status in RETRY_STATUS and attempt < retries:
                    last_error = f"HTTP {resp.status}"
                    await asyncio.sleep(retry_delay(attempt))
                    continue
                if resp.status >= 400:
                    return Result(
                        url=url,
                        ok=False,
                        status=resp.status,
                        seconds=time.perf_counter() - started,
                        error=f"HTTP {resp.status}",
                    )
                size = 0
                with part.open("wb") as fh:
                    async for chunk in resp.content.iter_chunked(CHUNK):
                        fh.write(chunk)
                        size += len(chunk)
                os.replace(part, target)
                return Result(
                    url=url,
                    path=str(target),
                    ok=True,
                    status=resp.status,
                    size=size,
                    seconds=time.perf_counter() - started,
                )
        except (aiohttp.ClientError, asyncio.TimeoutError) as exc:
            last_error = f"{type(exc).__name__}: {exc}"
            if attempt < retries:
                await asyncio.sleep(retry_delay(attempt))
        finally:
            if part.exists() and not target.exists():
                part.unlink(missing_ok=True)
    return Result(
        url=url,
        ok=False,
        seconds=time.perf_counter() - started,
        error=last_error,
    )


def _unique_names(urls: list[str]) -> dict[str, str]:
    """اسم فريد لكل لينك، عشان ملفين بنفس الاسم ما يدوسوش على بعض."""
    used: dict[str, int] = {}
    out: dict[str, str] = {}
    for url in urls:
        name = filename_for(url)
        if name in used:
            used[name] += 1
            stem, dot, ext = name.rpartition(".")
            name = f"{stem}-{used[name]}.{ext}" if dot else f"{name}-{used[name]}"
        else:
            used[name] = 0
        out[url] = name
    return out


async def download_all(
    urls: list[str],
    outdir: Path,
    *,
    concurrency: int = 5,
    retries: int = 3,
    timeout: float = 30.0,
    force: bool = False,
    hashers: int = 4,
    on_done=None,
) -> list[Result]:
    """بينزّل كل اللينكات مع بعض، وبعدها بيحسب البصمات في threads."""
    outdir.mkdir(parents=True, exist_ok=True)
    names = _unique_names(urls)
    sem = asyncio.Semaphore(max(1, concurrency))
    connector = aiohttp.TCPConnector(limit=max(1, concurrency))
    client_timeout = aiohttp.ClientTimeout(total=timeout)
    results: list[Result] = []

    async with aiohttp.ClientSession(
        connector=connector,
        timeout=client_timeout,
        headers={"User-Agent": USER_AGENT},
    ) as session:

        async def worker(url: str) -> Result:
            async with sem:
                res = await _download_one(
                    session, url, outdir / names[url], retries=retries, force=force
                )
                if on_done is not None:
                    on_done(res)
                return res

        results = await asyncio.gather(*(worker(u) for u in urls))

    # بصمات الملفات: شغل blocking، فبنوزّعه على threads
    loop = asyncio.get_running_loop()
    with ThreadPoolExecutor(max_workers=max(1, hashers)) as pool:
        for res in results:
            if res.ok and res.path:
                res.sha256 = await loop.run_in_executor(pool, sha256_of, Path(res.path))

    manifest = outdir / "manifest.json"
    manifest.write_text(
        json.dumps([asdict(r) for r in results], ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return results


async def fetch_text(session: aiohttp.ClientSession, url: str, *, retries: int = 2) -> str:
    """بينزّل صفحة ويرجّع الـ HTML كنص."""
    last: Exception | None = None
    for attempt in range(retries + 1):
        try:
            async with session.get(url) as resp:
                resp.raise_for_status()
                return await resp.text(errors="replace")
        except (aiohttp.ClientError, asyncio.TimeoutError) as exc:
            last = exc
            if attempt < retries:
                await asyncio.sleep(retry_delay(attempt))
    raise RuntimeError(f"تعذر تحميل {url}: {last}")
