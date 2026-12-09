# -*- coding: utf-8 -*-
"""واجهة الأداة: ثلاثة أوامر — download و scrape و bench."""

from __future__ import annotations

import argparse
import asyncio
import sys
import time
from pathlib import Path

from .engine import download_all
from .scraper import save_pages, scrape_all


def read_urls(path: str) -> list[str]:
    """بنقرا اللينكات من ملف: سطر لكل لينك، و# = تعليق."""
    lines = Path(path).read_text(encoding="utf-8").splitlines()
    urls = [ln.strip() for ln in lines if ln.strip() and not ln.strip().startswith("#")]
    if not urls:
        raise SystemExit(f"مفيش لينكات في الملف: {path}")
    return urls


def cmd_download(args: argparse.Namespace) -> int:
    urls = read_urls(args.urls)
    total = len(urls)
    counter = {"n": 0}

    def on_done(res) -> None:
        counter["n"] += 1
        print(f"[{counter['n']}/{total}] {res.line()}", flush=True)

    started = time.perf_counter()
    results = asyncio.run(
        download_all(
            urls,
            Path(args.out),
            concurrency=args.concurrency,
            retries=args.retries,
            timeout=args.timeout,
            force=args.force,
            on_done=on_done,
        )
    )
    elapsed = time.perf_counter() - started
    ok = sum(1 for r in results if r.ok)
    total_bytes = sum(r.size for r in results)
    print(f"\nخلصنا: {ok}/{total} نجحوا، {total_bytes / 1024:.1f} KB في {elapsed:.2f} ثانية")
    print(f"الملف اللي فيه كل التفاصيل: {Path(args.out) / 'manifest.json'}")
    return 0 if ok == total else 1


def cmd_scrape(args: argparse.Namespace) -> int:
    urls = read_urls(args.urls)
    pages = asyncio.run(
        scrape_all(urls, selector=args.selector, concurrency=args.concurrency, timeout=args.timeout)
    )
    for page in pages:
        if page.ok:
            print(f"OK   {page.url}  | {page.title[:60]} | لينكات: {page.links}")
            if page.matches:
                print(f"     {args.selector}: {page.matches[:160]}")
        else:
            print(f"FAIL {page.url}  ({page.error})")
    out = save_pages(pages, Path(args.out), fmt=args.format)
    print(f"\nالنتايج اتحفظت في: {out}")
    return 0 if all(p.ok for p in pages) else 1


def cmd_bench(args: argparse.Namespace) -> int:
    urls = read_urls(args.urls)
    base = Path(args.out)

    print(f"واحد ورا التاني ({len(urls)} لينك)...")
    t0 = time.perf_counter()
    seq = asyncio.run(download_all(urls, base / "seq", concurrency=1, force=True))
    seq_time = time.perf_counter() - t0

    print(f"كله مع بعض (concurrency={args.concurrency})...")
    t0 = time.perf_counter()
    par = asyncio.run(
        download_all(urls, base / "par", concurrency=args.concurrency, force=True)
    )
    par_time = time.perf_counter() - t0

    ok_seq = sum(1 for r in seq if r.ok)
    ok_par = sum(1 for r in par if r.ok)
    print(f"\nواحد ورا التاني: {seq_time:.2f} ثانية ({ok_seq}/{len(urls)} نجح)")
    print(f"كله مع بعض:      {par_time:.2f} ثانية ({ok_par}/{len(urls)} نجح)")
    if par_time > 0:
        print(f"الفرق: أسرع {seq_time / par_time:.1f}× تقريبًا")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="asyncdl",
        description="تنزيل وكشط صفحات بـ asyncio (مشروع كورس Python من الصفر)",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    dl = sub.add_parser("download", help="نزّل كل اللينكات اللي في ملف")
    dl.add_argument("urls", help="ملف فيه لينك في كل سطر")
    dl.add_argument("-o", "--out", default="downloads", help="فولدر التنزيل")
    dl.add_argument("-c", "--concurrency", type=int, default=5, help="كام لينك مع بعض")
    dl.add_argument("--retries", type=int, default=3, help="عدد المحاولات بعد الفشل")
    dl.add_argument("--timeout", type=float, default=30.0, help="أقصى وقت للّينك بالثواني")
    dl.add_argument("--force", action="store_true", help="نزّل تاني حتى لو الملف موجود")
    dl.set_defaults(func=cmd_download)

    sc = sub.add_parser("scrape", help="اطلع بيانات من صفحات")
    sc.add_argument("urls", help="ملف فيه لينك في كل سطر")
    sc.add_argument("--selector", default=None, help="CSS selector، مثال: h2 أو .title")
    sc.add_argument("-o", "--out", default="pages.csv", help="ملف النتايج")
    sc.add_argument("--format", choices=["csv", "json"], default="csv")
    sc.add_argument("-c", "--concurrency", type=int, default=5)
    sc.add_argument("--timeout", type=float, default=20.0)
    sc.set_defaults(func=cmd_scrape)

    bn = sub.add_parser("bench", help="قارن التنزيل المتوالي بالمتزامن")
    bn.add_argument("urls", help="ملف فيه لينك في كل سطر")
    bn.add_argument("-o", "--out", default="bench")
    bn.add_argument("-c", "--concurrency", type=int, default=10)
    bn.set_defaults(func=cmd_bench)

    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    return int(args.func(args))


if __name__ == "__main__":
    sys.exit(main())
