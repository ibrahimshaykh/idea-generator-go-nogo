"""The M5 fetch seam and the ingestion_runs bookkeeping, against a local stand-in for M5."""

import json
import threading
from collections.abc import Iterator
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any

import pytest

from jobs.ingestion import fetch

SEEN: list[dict[str, Any]] = []


class M5(BaseHTTPRequestHandler):
    def do_POST(self) -> None:
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        SEEN.append(body)
        status = 403 if "blocked" in body["url"] else 200
        self.send_response(status)
        self.end_headers()
        self.wfile.write(json.dumps({"url": body["url"], "status": status, "text": '{"ok": 1}'}).encode())

    def log_message(self, *args: object) -> None:
        pass


@pytest.fixture
def m5(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    server = ThreadingHTTPServer(("127.0.0.1", 0), M5)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    monkeypatch.setenv("TOOLS_URL", f"http://127.0.0.1:{server.server_port}")
    yield
    server.shutdown()


def test_every_fetch_goes_through_m5_when_tools_url_is_set(m5: None) -> None:
    assert fetch.get_json("https://api.github.com/search", {"q": "x"}) == {"ok": 1}
    assert SEEN[-1]["url"] == "https://api.github.com/search?q=x" and SEEN[-1]["source"] == "web"  # a value M5 accepts


def test_a_refusal_by_m5_is_not_bypassed(m5: None) -> None:
    assert fetch.get_json("https://blocked.example/x") is None
