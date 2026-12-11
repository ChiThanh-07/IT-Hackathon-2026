"""Local web interface supporting both Demo v3 (nest4) and Demo v2 (nest) solvers."""
import argparse
import atexit
from concurrent.futures import ThreadPoolExecutor
import json
import math
import os
import random
import re
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlsplit

import conv

_V4_DIR = str(Path(__file__).resolve().parent.parent / "Demo_ver_4")
if _V4_DIR not in sys.path:
    sys.path.append(_V4_DIR)
import verify

ROOT = Path(__file__).resolve().parent
SOLVER_V2 = ROOT / ("nest.exe" if os.name == "nt" else "nest")
SOLVER_UNIFIED = ROOT / ("nest_unified.exe" if os.name == "nt" else "nest_unified")
SOLVER_UNIFIED_SRC = (ROOT / "nest5.cpp") if (ROOT / "nest5.cpp").exists() else (ROOT.parent / "Demo_ver_4" / "nest5.cpp")
TRAIN = (ROOT.parent / "TRAIN" / "train") if (ROOT.parent / "TRAIN" / "train").is_dir() else (ROOT.parent / "train")
STRESS = (ROOT.parent / "TRAIN" / "stress_tests") if (ROOT.parent / "TRAIN" / "stress_tests").is_dir() else (ROOT.parent / "stress_tests")
TEST100 = (ROOT.parent / "TRAIN" / "Test_100") if (ROOT.parent / "TRAIN" / "Test_100").is_dir() else (ROOT.parent / "Test_100")
PRESETS = [f"set_{i:06d}.json" for i in (0, 55, 146, 215, 271, 298, 478, 479, 481, 499, 653, 836, 837, 838, 839, 999)]
MAX_WORKERS = min(16, max(1, os.cpu_count() or 4))
job = None
batch_job = None
compile_lock = threading.Lock()


def ensure_solver(binary: Path, source: Path, deps=()):
    """Use existing precompiled binary; compile only if binary is missing."""
    with compile_lock:
        if binary.exists():
            return
        compiler = shutil.which("g++")
        if not compiler and os.name == "nt":
            fallback = Path("C:/msys64/ucrt64/bin/g++.exe")
            if fallback.is_file():
                compiler = str(fallback)
        if not compiler:
            raise SystemExit(f"Không tìm thấy {binary.name} và không có g++ để biên dịch {source.name}.")
        subprocess.run([compiler, "-std=c++17", "-O3", "-march=native", str(source), "-o", str(binary)], check=True)


def compile_solvers():
    ensure_solver(SOLVER_UNIFIED, SOLVER_UNIFIED_SRC)
    if (ROOT / "nest.cpp").exists():
        ensure_solver(SOLVER_V2, ROOT / "nest.cpp", (ROOT / "occ.hpp",))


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
    def __init__(self, data, seconds, seed, mode, samples, workers):
        self.temp = tempfile.TemporaryDirectory(prefix="nest-v3-")
        folder = Path(self.temp.name)
        self.data = folder / "input.json"
        self.converted = folder / "layout.json"
        inp = folder / "input.txt"
        self.data.write_text(json.dumps(data), encoding="utf-8")
        conv.to_txt(self.data, inp)

        self.seconds = seconds
        self.mode = mode
        self.started = time.monotonic()
        self.reason = None
        self.version = 0
        self.layout = {"placements": []}
        self.best_score = (0, float("-inf"))  # (n, -length)
        self.best_worker = 0
        self.best_seed = seed

        self.workers = []
        for i in range(workers):
            w_seed = (seed + i) % (2**31)
            raw = folder / f"layout_{i}.txt"
            log_path = folder / f"solver_{i}.log"
            env = os.environ.copy()
            for key in ("OCC_K", "OCC_ONLY"):
                env.pop(key, None)

            if mode in ("unified", "auto", "v4", "v3"):
                ensure_solver(SOLVER_UNIFIED, SOLVER_UNIFIED_SRC)
                w_engine = "nest7"
                k_val = samples if samples > 0 else 100
                if os.name == "nt" and Path("C:/msys64/ucrt64/bin").is_dir():
                    env["PATH"] = f"C:\\msys64\\ucrt64\\bin;{env.get('PATH', '')}"
                cmd = [str(SOLVER_UNIFIED), str(inp), str(raw), str(seconds), str(w_seed), str(k_val)]
            else:
                w_engine = "nest"
                if samples:
                    env["OCC_K"] = str(samples)
                if mode == "occ":
                    env["OCC_ONLY"] = "1"
                cmd = [str(SOLVER_V2), str(inp), str(raw), str(seconds), str(w_seed)]

            log_file = log_path.open("wb")
            proc = subprocess.Popen(
                cmd,
                cwd=ROOT,
                env=env,
                stdout=subprocess.DEVNULL,
                stderr=log_file,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
            log_file.close()
            self.workers.append({
                "idx": i,
                "engine": w_engine,
                "seed": w_seed,
                "raw": raw,
                "log": log_path,
                "proc": proc,
                "stamp": None,
                "n": 0,
                "len": 0.0,
            })

    def stop(self, reason):
        stopped_any = False
        for w in self.workers:
            proc = w["proc"]
            if proc.poll() is None:
                proc.terminate()
                try:
                    proc.wait(timeout=3)
                except subprocess.TimeoutExpired:
                    proc.kill()
                stopped_any = True
        if stopped_any and not self.reason:
            self.reason = reason

    def is_running(self):
        return any(w["proc"].poll() is None for w in self.workers)

    def status(self, since):
        elapsed = time.monotonic() - self.started
        if elapsed >= self.seconds + 1.5 and self.is_running():
            self.stop("hết thời gian")

        for w in self.workers:
            try:
                stamp = w["raw"].stat().st_mtime_ns
                if stamp != w["stamp"]:
                    with w["raw"].open("r", encoding="utf-8") as fh:
                        header = fh.readline().split()
                    if len(header) >= 2:
                        n_val = int(header[0])
                        len_val = float(header[1])
                        w["n"] = n_val
                        w["len"] = len_val
                        w["stamp"] = stamp
                        score_key = (n_val, -len_val)
                        if n_val > 0 and score_key > self.best_score:
                            conv.to_json(self.data, w["raw"], self.converted)
                            self.layout = json.loads(self.converted.read_text(encoding="utf-8"))
                            self.best_score = score_key
                            self.best_worker = w["idx"]
                            self.best_seed = w["seed"]
                            self.version += 1
            except Exception:
                pass

        best_w = self.workers[self.best_worker]
        tail = []
        try:
            with best_w["log"].open("rb") as log:
                log.seek(max(0, best_w["log"].stat().st_size - 2200))
                tail = log.read().decode("utf-8", errors="replace").splitlines()[-10:]
        except OSError:
            pass

        alive = sum(1 for w in self.workers if w["proc"].poll() is None)
        codes = [w["proc"].poll() for w in self.workers]
        done = alive == 0
        failed = done and all(c not in (0, None) for c in codes)

        worker_summary = [
            f"W{w['idx'] + 1}[{w['engine']}](seed={w['seed']}): {w['n']} bộ" + (" [chạy]" if w["proc"].poll() is None else "")
            for w in self.workers
        ]
        return dict(
            done=done,
            elapsed=min(elapsed, self.seconds),
            version=self.version,
            reason=self.reason or ("lỗi bộ xếp" if failed else "hoàn thành"),
            log=tail,
            workers_alive=alive,
            workers_total=len(self.workers),
            best_seed=self.best_seed,
            best_engine=best_w["engine"],
            worker_summary=worker_summary,
            layout=self.layout if self.version > since else None,
        )

    def close(self):
        self.stop("đã dừng")
        self.temp.cleanup()


@atexit.register
def cleanup():
    if job:
        job.close()


class BatchJob:
    def __init__(self, count=10, seconds=105, seed=1, samples=100, source="train"):
        if source == "test100":
            all_files = sorted(TEST100.glob("test_*.json"))
            label = "Test_100"
        elif source == "stress":
            all_files = sorted(STRESS.glob("stress_*.json"))
            label = "stress_tests"
        else:
            all_files = sorted(TRAIN.glob("set_*.json"))
            label = "train"
        if not all_files:
            raise ValueError(f"Không tìm thấy tập test trong thư mục {label}.")
        chosen = all_files[:count] if source == "stress" else random.sample(all_files, min(count, len(all_files)))
        self.seconds = seconds
        self.seed = seed
        self.samples = samples
        self.cancelled = False
        self.lock = threading.Lock()
        self.procs = set()
        self.items = []
        for idx, p in enumerate(chosen):
            d = json.loads(p.read_text(encoding="utf-8"))
            a_set = 0.0
            for pc in d["pieces"]:
                if "radius" in pc:
                    area = math.pi * pc["radius"] ** 2
                else:
                    v = pc["vertices"]
                    area = abs(sum(v[i][0] * v[(i + 1) % len(v)][1] - v[(i + 1) % len(v)][0] * v[i][1] for i in range(len(v)))) / 2.0
                a_set += area * pc["quantity"]
            u_bound = int(d["L"] * d["W"] // a_set) if a_set > 0 else 0
            self.items.append({
                "idx": idx,
                "path": p,
                "name": p.name,
                "L": d["L"],
                "W": d["W"],
                "U": u_bound,
                "piece_ids": [pc["id"] for pc in d["pieces"]],
                "status": "pending",
                "n": 0,
                "util_pct": 0.0,
                "wa": 0.0,
                "min_gap": None,
                "valid": False,
                "elapsed": 0.0,
                "layout": None,
                "error": None,
            })
        self.running = True
        self.thread = threading.Thread(target=self._run_all, daemon=True)
        self.thread.start()

    def _run_one(self, item):
        if self.cancelled:
            return
        with self.lock:
            item["status"] = "running"
        p = item["path"]
        try:
            with tempfile.TemporaryDirectory(prefix="nest-batch-") as tmp:
                tmp_dir = Path(tmp)
                inp = tmp_dir / "in.txt"
                out = tmp_dir / "out.txt"
                js = tmp_dir / "out.json"
                conv.to_txt(p, inp)
                ensure_solver(SOLVER_UNIFIED, SOLVER_UNIFIED_SRC)
                t0 = time.monotonic()
                env = os.environ.copy()
                if os.name == "nt" and Path("C:/msys64/ucrt64/bin").is_dir():
                    env["PATH"] = f"C:\\msys64\\ucrt64\\bin;{env.get('PATH', '')}"
                cmd = [str(SOLVER_UNIFIED), str(inp), str(out), str(self.seconds), str(self.seed + item["idx"]), str(self.samples)]
                proc = subprocess.Popen(
                    cmd, cwd=ROOT, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                    creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                )
                with self.lock:
                    self.procs.add(proc)
                try:
                    proc.wait()
                finally:
                    with self.lock:
                        self.procs.discard(proc)
                elapsed = round(time.monotonic() - t0, 2)
                if self.cancelled:
                    with self.lock:
                        item["status"] = "stopped"
                    return
                conv.to_json(p, out, js)
                chk = verify.check(str(p), str(js))
                layout = json.loads(js.read_text(encoding="utf-8"))
                with self.lock:
                    item["status"] = "done"
                    item["n"] = chk["n"]
                    item["util_pct"] = round(chk["util"] * 100.0, 2)
                    item["wa"] = round(chk["WA"], 2)
                    item["min_gap"] = round(chk["min_gap"], 4) if chk["min_gap"] < 1e8 else None
                    item["valid"] = bool(chk["valid"])
                    item["elapsed"] = elapsed
                    item["layout"] = layout
        except Exception as exc:
            with self.lock:
                item["status"] = "error"
                item["error"] = str(exc)

    def _run_all(self):
        workers = min(5, MAX_WORKERS, max(1, len(self.items)))
        try:
            with ThreadPoolExecutor(max_workers=workers) as ex:
                list(ex.map(self._run_one, self.items))
        finally:
            with self.lock:
                self.running = False

    def get_layout(self, idx):
        with self.lock:
            if not 0 <= idx < len(self.items):
                return None
            it = self.items[idx]
            return {
                "idx": it["idx"],
                "name": it["name"],
                "L": it["L"],
                "W": it["W"],
                "piece_ids": it["piece_ids"],
                "layout": it["layout"],
            }

    def stop(self):
        with self.lock:
            self.cancelled = True
            procs = list(self.procs)
        for proc in procs:
            if proc.poll() is None:
                proc.terminate()

    def status(self):
        with self.lock:
            done_items = [it for it in self.items if it["status"] == "done"]
            completed = len(done_items)
            summary = None
            if completed > 0:
                summary = {
                    "avg_n": round(sum(it["n"] for it in done_items) / completed, 2),
                    "avg_util_pct": round(sum(it["util_pct"] for it in done_items) / completed, 2),
                    "avg_wa": round(sum(it["wa"] for it in done_items) / completed, 2),
                    "avg_elapsed": round(sum(it["elapsed"] for it in done_items) / completed, 2),
                    "valid_count": sum(1 for it in done_items if it["valid"]),
                }
            tests_out = [
                {
                    **{k: v for k, v in it.items() if k not in ("path", "layout")},
                    "has_layout": it["layout"] is not None,
                }
                for it in self.items
            ]
            return {
                "running": self.running,
                "done": not self.running,
                "total": len(self.items),
                "completed": completed,
                "tests": tests_out,
                "summary": summary,
            }


class LocalServer(ThreadingHTTPServer):
    daemon_threads = True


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
            if path.path == "/api/info":
                return self.reply({
                    "cpu_count": os.cpu_count() or 4,
                    "max_workers": MAX_WORKERS,
                    "has_unified": SOLVER_UNIFIED.exists(),
                    "has_v2": SOLVER_V2.exists(),
                })
            if path.path == "/api/benchmark":
                report = ROOT / "benchmark-results.json"
                return self.reply(report.read_bytes() if report.exists() else {"rows": []})
            if path.path == "/api/presets":
                available = [p for p in PRESETS if (TRAIN / p).is_file()]
                stress_files = sorted(f.name for f in STRESS.glob("stress_*.json")) if STRESS.is_dir() else []
                return self.reply((available or PRESETS) + stress_files)
            if path.path == "/api/status" and job:
                return self.reply(job.status(int(path.query or "-1")))
            if path.path == "/api/batch/status":
                return self.reply(batch_job.status() if batch_job else {"running": False, "done": False, "total": 0, "completed": 0, "tests": [], "summary": None})
            if path.path.startswith("/api/batch/layout/"):
                idx = int(path.path.removeprefix("/api/batch/layout/"))
                res = batch_job.get_layout(idx) if batch_job else None
                if res is None or res["layout"] is None:
                    return self.reply({"error": "Chưa có sơ đồ."}, 404)
                return self.reply(res)
            if path.path.startswith("/tests/"):
                name = path.path.removeprefix("/tests/")
                if re.fullmatch(r"set_\d{6}\.json", name) and (TRAIN / name).is_file():
                    return self.reply((TRAIN / name).read_bytes())
                if re.fullmatch(r"stress_[A-Za-z0-9_]+\.json", name) and (STRESS / name).is_file():
                    return self.reply((STRESS / name).read_bytes())
                if re.fullmatch(r"test_\d{3}\.json", name) and (TEST100 / name).is_file():
                    return self.reply((TEST100 / name).read_bytes())
            self.reply({"error": "Không tìm thấy."}, 404)
        except (OSError, ValueError) as exc:
            self.reply({"error": str(exc)}, 400)

    def do_POST(self):
        global job, batch_job
        try:
            origin = self.headers.get("Origin")
            allowed = f"http://127.0.0.1:{self.server.server_port}"
            if self.headers.get_content_type() != "application/json" or origin not in (None, allowed):
                return self.reply({"error": "Hãy sử dụng giao diện demo cục bộ."}, 403)
            if self.path == "/api/stop" and job:
                job.stop("đã dừng")
                return self.reply(job.status(-1))
            if self.path == "/api/batch/stop":
                if batch_job:
                    batch_job.stop()
                    return self.reply(batch_job.status())
                return self.reply({"running": False, "done": True, "total": 0, "completed": 0, "tests": [], "summary": None})
            if self.path == "/api/batch/start":
                if batch_job and batch_job.running:
                    return self.reply({"error": "Đang chạy lô 10 test. Hãy dừng trước."}, 409)
                size = int(self.headers.get("Content-Length", 0))
                req = json.loads(self.rfile.read(size)) if size > 0 else {}
                count = int(req.get("count", 10))
                seconds = int(req.get("seconds", 105))
                seed = int(req.get("seed", 1))
                samples = int(req.get("samples", 100))
                source = str(req.get("source", "train"))
                if source not in ("train", "test100", "stress"):
                    raise ValueError("Nguồn tập test không hợp lệ.")
                if not 1 <= count <= 50:
                    raise ValueError("Số test chạy lô phải từ 1 đến 50.")
                if not 1 <= seconds <= 300:
                    raise ValueError("Thời gian mỗi test phải từ 1 đến 300 giây.")
                batch_job = BatchJob(count=count, seconds=seconds, seed=seed, samples=samples, source=source)
                return self.reply({"started": True})
            if self.path != "/api/run":
                return self.reply({"error": "Không tìm thấy."}, 404)
            if job and job.is_running():
                return self.reply({"error": "Đang có lượt chạy. Hãy dừng trước."}, 409)
            size = int(self.headers.get("Content-Length", 0))
            if not 0 < size <= 1_000_000:
                raise ValueError("Dung lượng dữ liệu không hợp lệ.")
            request = json.loads(self.rfile.read(size))
            data, seconds, seed = request["data"], request["seconds"], request["seed"]
            mode = request.get("mode", "unified")
            samples = request.get("samples", 100)
            workers = request.get("workers", 1)
            if mode not in ("unified", "auto", "v4", "v3", "hybrid", "occ"):
                raise ValueError("Chế độ giải không hợp lệ.")
            if type(samples) is not int or not 0 <= samples <= 500:
                raise ValueError("Số mẫu (K) phải từ 0 đến 500.")
            if type(workers) is not int or not 1 <= workers <= MAX_WORKERS:
                raise ValueError(f"Số luồng song song phải từ 1 đến {MAX_WORKERS}.")
            check_input(data)
            if type(seconds) is not int or not 1 <= seconds <= 3600:
                raise ValueError("Thời gian phải từ 1 đến 3600 giây.")
            if type(seed) is not int or not 0 <= seed <= 2**31 - 1:
                raise ValueError("Seed phải là số nguyên từ 0 đến 2147483647.")
            if job:
                job.close()
                job = None
            job = Run(data, seconds, seed, mode, samples, workers)
            self.reply({"started": True})
        except (OSError, ValueError, KeyError, TypeError) as exc:
            self.reply({"error": str(exc)}, 400)

    def log_message(self, *_):
        pass


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8766)
    parser.add_argument("--no-browser", action="store_true")
    args = parser.parse_args()
    compile_solvers()
    with LocalServer(("127.0.0.1", args.port), Handler) as server:
        url = f"http://127.0.0.1:{server.server_port}/"
        print(url, flush=True)
        if not args.no_browser:
            webbrowser.open(url)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
