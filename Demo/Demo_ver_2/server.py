"""Local web interface for the native Demo v2 solver."""
import argparse
import atexit
import json
import math
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import time
import webbrowser
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import urlsplit

import conv

ROOT = Path(__file__).resolve().parent
SOLVER = ROOT / ("nest.exe" if os.name == "nt" else "nest")
TRAIN = ROOT.parent / "train"
PRESETS = [f"set_{i:06d}.json" for i in (0, 55, 146, 215, 271, 298, 499, 653, 836, 999)]
job = None


def compile_solver():
    source = ROOT / "nest.cpp"
    if SOLVER.exists() and SOLVER.stat().st_mtime_ns >= source.stat().st_mtime_ns:
        return
    compiler = shutil.which("g++")
    if not compiler and os.name == "nt":
        fallback = Path("C:/msys64/ucrt64/bin/g++.exe")
        if fallback.is_file():
            compiler = str(fallback)
    if not compiler:
        raise SystemExit("Không tìm thấy g++. Cần trình biên dịch GCC để dựng nest.cpp.")
    subprocess.run([compiler, "-std=c++17", "-O3", "-static", str(source), "-o", str(SOLVER)], check=True)


def check_input(d):
    def positive(x, limit):
        return type(x) is int and 1 <= x <= limit

    if not isinstance(d, dict) or not all(positive(d.get(k), 1_000_000) for k in ("L", "W")):
        raise ValueError("L và W phải là số nguyên dương.")
    pieces = d.get("pieces")
    if not isinstance(pieces, list) or not 1 <= len(pieces) <= 30:
        raise ValueError("Cần từ 1 đến 30 loại mảnh.")
    ids = set()
    total = 0
    for p in pieces:
        if not isinstance(p, dict) or not isinstance(p.get("id"), str) or p["id"] in ids:
            raise ValueError("Mỗi loại mảnh cần một id duy nhất.")
        ids.add(p["id"])
        if not positive(p.get("quantity"), 40):
            raise ValueError("quantity phải là số nguyên dương.")
        total += p["quantity"]
        if "radius" in p:
            if not positive(p["radius"], 1_000_000) or "vertices" in p:
                raise ValueError(f"Bán kính không hợp lệ: {p['id']}.")
            continue
        v = p.get("vertices")
        if not isinstance(v, list) or not 3 <= len(v) <= 256 or not all(
            isinstance(point, list) and len(point) == 2 and all(
                type(x) in (int, float) and -1_000_000 <= x <= 1_000_000 for x in point
            ) for point in v
        ):
            raise ValueError(f"Danh sách đỉnh không hợp lệ: {p['id']}.")
        try:
            cg = conv.centroid(v)
        except ZeroDivisionError as exc:
            raise ValueError(f"Đa giác có diện tích bằng 0: {p['id']}.") from exc
        if not all(math.isfinite(x) for x in cg):
            raise ValueError("Không tính được trọng tâm.")
    if total > 40:
        raise ValueError("Mỗi bộ được có tối đa 40 mảnh.")


class Run:
    def __init__(self, data, seconds, seed):
        self.temp = tempfile.TemporaryDirectory(prefix="nest-v2-")
        folder = Path(self.temp.name)
        self.data = folder / "input.json"
        self.raw = folder / "layout.txt"
        self.converted = folder / "layout.json"
        self.log = folder / "solver.log"
        inp = folder / "input.txt"
        self.data.write_text(json.dumps(data), encoding="utf-8")
        conv.to_txt(self.data, inp)
        self.seconds = seconds
        self.started = time.monotonic()
        self.reason = None
        self.stamp = None
        self.version = 0
        self.layout = {"placements": []}
        with self.log.open("wb") as log:
            self.process = subprocess.Popen(
                [str(SOLVER), str(inp), str(self.raw), str(seconds), str(seed)],
                cwd=ROOT, stdout=subprocess.DEVNULL, stderr=log,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )

    def stop(self, reason):
        if self.process.poll() is None:
            self.process.terminate()
            self.process.wait(timeout=5)
            self.reason = reason

    def status(self, since):
        elapsed = time.monotonic()-self.started
        if elapsed >= self.seconds:
            self.stop("hết thời gian")
        try:
            stamp = self.raw.stat().st_mtime_ns
            if stamp != self.stamp:
                conv.to_json(self.data, self.raw, self.converted)
                self.layout = json.loads(self.converted.read_text(encoding="utf-8"))
                self.stamp = stamp
                self.version += 1
        except (FileNotFoundError, PermissionError):
            pass
        with self.log.open("rb") as log:
            log.seek(max(0, self.log.stat().st_size-1800))
            tail = log.read().decode("utf-8", errors="replace").splitlines()[-8:]
        code = self.process.poll()
        return dict(done=code is not None, elapsed=min(elapsed, self.seconds), version=self.version,
                    reason=self.reason or ("lỗi bộ xếp" if code else "hoàn thành"),
                    log=tail, layout=self.layout if self.version > since else None)

    def close(self):
        self.stop("đã dừng")
        self.temp.cleanup()


@atexit.register
def cleanup():
    if job:
        job.close()


class Handler(BaseHTTPRequestHandler):
    def reply(self, data, status=200, mime="application/json"):
        body = data if isinstance(data, bytes) else json.dumps(data, ensure_ascii=False).encode()
        self.send_response(status)
        self.send_header("Content-Type", mime + "; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        path = urlsplit(self.path)
        try:
            if path.path == "/":
                return self.reply((ROOT / "demo.html").read_bytes(), mime="text/html")
            if path.path in ("/engine.js", "/demo.js"):
                return self.reply((ROOT / path.path[1:]).read_bytes(), mime="text/javascript")
            if path.path == "/api/presets":
                return self.reply(PRESETS)
            if path.path == "/api/status" and job:
                return self.reply(job.status(int(path.query or "-1")))
            name = path.path.removeprefix("/tests/")
            if name in PRESETS and path.path.startswith("/tests/"):
                return self.reply((TRAIN / name).read_bytes())
            self.reply({"error": "Không tìm thấy."}, 404)
        except (OSError, ValueError) as exc:
            self.reply({"error": str(exc)}, 400)

    def do_POST(self):
        global job
        try:
            origin = self.headers.get("Origin")
            allowed = f"http://127.0.0.1:{self.server.server_port}"
            if self.headers.get_content_type() != "application/json" or origin not in (None, allowed):
                return self.reply({"error": "Hãy sử dụng giao diện demo cục bộ."}, 403)
            if self.path == "/api/stop" and job:
                job.stop("đã dừng")
                return self.reply(job.status(-1))
            if self.path != "/api/run":
                return self.reply({"error": "Không tìm thấy."}, 404)
            if job and job.process.poll() is None:
                return self.reply({"error": "Đang có lượt chạy. Hãy dừng trước."}, 409)
            size = int(self.headers.get("Content-Length", 0))
            if not 0 < size <= 1_000_000:
                raise ValueError("Dung lượng dữ liệu không hợp lệ.")
            request = json.loads(self.rfile.read(size))
            data, seconds, seed = request["data"], request["seconds"], request["seed"]
            check_input(data)
            if type(seconds) is not int or not 1 <= seconds <= 3600:
                raise ValueError("Thời gian phải từ 1 đến 3600 giây.")
            if type(seed) is not int or not 0 <= seed <= 2**31-1:
                raise ValueError("Seed phải là số nguyên từ 0 đến 2147483647.")
            if job:
                job.close()
                job = None
            job = Run(data, seconds, seed)
            self.reply({"started": True})
        except (OSError, ValueError, KeyError, TypeError) as exc:
            self.reply({"error": str(exc)}, 400)

    def log_message(self, *_):
        pass


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--no-browser", action="store_true")
    args = parser.parse_args()
    compile_solver()
    with HTTPServer(("127.0.0.1", args.port), Handler) as server:
        url = f"http://127.0.0.1:{server.server_port}/"
        print(url, flush=True)
        if not args.no_browser:
            webbrowser.open(url)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass

