"""Mở trang trên máy này, không cần mạng: python serve.py [cổng]"""

import sys
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path


class Handler(SimpleHTTPRequestHandler):
    # Windows có thể khai .js là text/plain, khi đó trình duyệt không chạy module.
    extensions_map = {**SimpleHTTPRequestHandler.extensions_map, ".js": "text/javascript", ".woff2": "font/woff2", ".webp": "image/webp"}

    def end_headers(self):
        self.send_header("Cache-Control", "no-cache")
        super().end_headers()


port = int(sys.argv[1]) if len(sys.argv) > 1 else 8150
print(f"Mở http://127.0.0.1:{port}", flush=True)
ThreadingHTTPServer(("127.0.0.1", port), partial(Handler, directory=Path(__file__).resolve().parent)).serve_forever()
