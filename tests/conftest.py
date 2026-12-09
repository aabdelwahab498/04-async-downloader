# -*- coding: utf-8 -*-
"""سيرفر محلي صغير للاختبارات: من غير نت ومن غير مواقع خارجية."""

from __future__ import annotations

import threading
from collections.abc import Iterator
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

PAGES: dict[str, tuple[int, str]] = {
    "/a.txt": (200, "أهلا من الملف الأول\n"),
    "/b.txt": (200, "أهلا من الملف التاني\n"),
    "/page.html": (
        200,
        "<html><head><title>صفحة تجربة</title></head><body>"
        "<h1>عنوان</h1><h2>أول قسم</h2><h2>تاني قسم</h2>"
        '<a href="/a.txt">أ</a><a href="/b.txt">ب</a>'
        "</body></html>",
    ),
}

FAIL_ONCE = {"/flaky.txt": "مرة واحدة بس"}


class Handler(BaseHTTPRequestHandler):
    hits: dict[str, int] = {}

    def do_GET(self) -> None:  # noqa: N802 - اسمه كده في المكتبة
        path = self.path.split("?")[0]
        Handler.hits[path] = Handler.hits.get(path, 0) + 1
        if path in FAIL_ONCE and Handler.hits[path] == 1:
            self.send_response(503)
            self.end_headers()
            self.wfile.write(b"busy")
            return
        if path in FAIL_ONCE:
            body = FAIL_ONCE[path].encode()
            self.send_response(200)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        status, text = PAGES.get(path, (404, "not found"))
        body = text.encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "text/plain; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args: object) -> None:
        pass


@pytest.fixture()
def local_site() -> Iterator[str]:
    Handler.hits = {}
    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    host, port = server.server_address[:2]
    try:
        yield f"http://{host}:{port}"
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)
