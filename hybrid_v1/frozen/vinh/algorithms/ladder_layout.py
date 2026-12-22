"""Bậc thang Sparrow: giữ một bố trí N bộ hợp lệ rồi dồn thời gian cho N + 1.

Mỗi tiến trình con chạy một lượt Sparrow liền mạch cho đúng N bộ trên dải rộng W và báo về
ngay khi chiều dài dải không vượt L. Tiến trình cha chấm lại bằng checker, giữ bố trí tốt nhất
rồi giao mục tiêu mới. Mục tiêu nhảy theo mật độ vừa đạt nên không phải leo từng bậc từ thấp.
"""

import math
import os
import threading
from multiprocessing import get_context
from multiprocessing.connection import wait
from time import perf_counter, sleep

from validate_layout import read_problem, validate_layout

QUARTER_TURNS = [0, 90, 180, 270]
SEPARATION = 1.02  # khe 1 mm cộng biên an toàn cho phép xấp xỉ hình tròn và làm tròn số
STRIP_MARGIN = 0.01  # mm bớt khỏi W và L để tọa độ làm tròn 9 chữ số vẫn nằm trong vải


def _fit_worker(problem, target, seed, threads, stop_at, conn):
    """Chạy Sparrow cho `target` bộ, gửi bố trí đầu tiên vừa chiều dài L rồi thoát."""
    import spyrrow
    from .sparrow_layout import _strip_instance, export_sparrow

    length, width, pieces = read_problem(problem)
    seconds = int(stop_at - perf_counter())
    if seconds < 1:
        conn.close()
        return
    feasible = (spyrrow.ReportType.ExplFeas, spyrrow.ReportType.CmprFeas, spyrrow.ReportType.Final)
    queue = spyrrow.ProgressQueue()
    outcome = {}

    def solve():
        for angles in (QUARTER_TURNS, None):  # xoay tự do chỉ khi góc vuông không xếp được
            instance = _strip_instance(pieces, target, width - STRIP_MARGIN, dict.fromkeys(pieces, angles))
            config = spyrrow.StripPackingConfig(total_computation_time=seconds, min_items_separation=SEPARATION,
                                                num_workers=threads, seed=seed, early_termination=False)
            try:
                outcome["result"] = instance.solve(config, progress=queue)
                return
            except (ValueError, RuntimeError) as error:
                outcome["error"] = str(error)

    thread = threading.Thread(target=solve, daemon=True)
    thread.start()
    try:
        while True:
            alive = thread.is_alive()
            reports = queue.drain()
            if not alive and "result" in outcome:
                reports.append((spyrrow.ReportType.Final, outcome["result"]))
            # Hàng đợi có cả bố trí còn chồng mảnh trong lúc thăm dò, chỉ lấy bố trí khả thi.
            fits = [solution for kind, solution in reports
                    if kind in feasible and solution.width <= length - STRIP_MARGIN]
            if fits:
                solution = min(fits, key=lambda s: s.width)
                layout = export_sparrow(solution.placed_items, pieces)
                if layout is not None:
                    conn.send((target, solution.width, layout))
                    break
            if not alive:
                break
            sleep(0.1)
    finally:
        conn.close()
    os._exit(0)  # dừng luồng Sparrow còn chạy mà không chờ hết ngân sách


def _log(started, text):
    if os.environ.get("LADDER_DEBUG"):
        print(f"[{perf_counter() - started:6.1f}s] {text}", file=__import__("sys").stderr, flush=True)


def solve_ladder(problem, *, seconds=106.0, processes=2, threads=2, started=None, on_improvement=None):
    from solve_layout import solve_with_report

    started = perf_counter() if started is None else started
    deadline = started + seconds
    length, width, pieces = read_problem(problem)
    set_area = math.fsum(piece.area * piece.quantity for piece in pieces.values())
    ceiling = math.floor(length * width / set_area + 1e-9)
    best = solve_with_report(problem)  # bố trí theo hàng: luôn có đáp án hợp lệ nếu Sparrow lỗi
    if best[1]["n"] >= ceiling:
        return best

    context = get_context("spawn")
    estimate = max(best[1]["n"] + 1, math.floor(0.72 * ceiling))
    running = {}  # receiver -> (process, target)
    next_seed = 1

    def choose_target():
        target = min(ceiling, max(best[1]["n"] + 1, estimate))
        busy = [t for _, t in running.values()]
        if target in busy and target - 1 > best[1]["n"]:
            target -= 1  # một tiến trình dự phòng ở bậc thấp hơn khi bậc ước lượng có thể quá xa
        return target

    def launch():
        nonlocal next_seed
        receiver, sender = context.Pipe(duplex=False)
        target = choose_target()
        process = context.Process(target=_fit_worker, daemon=True,
                                  args=(problem, target, next_seed, threads, deadline - 1, sender))
        next_seed += 1
        with sender:
            process.start()
        running[receiver] = (process, target)
        _log(started, f"start target={target} seed={next_seed - 1} best={best[1]['n']} est={estimate}")

    def stop(receiver):
        process, _ = running.pop(receiver)
        receiver.close()
        if process.is_alive():
            process.kill()
        process.join(timeout=2)

    try:
        while deadline - perf_counter() > 3:
            while len(running) < processes and deadline - perf_counter() > 3:
                launch()
            for receiver in wait(list(running), max(0, deadline - perf_counter() - 2)):
                target = running[receiver][1]
                try:
                    message = receiver.recv()
                except (EOFError, OSError):
                    message = None
                stop(receiver)
                if message is None:
                    continue
                _, used, layout = message
                _log(started, f"fit target={target} length={used:.1f}")
                report = validate_layout(problem, layout)
                if report["valid"] and report["n"] > best[1]["n"]:
                    best = (layout, report)
                    if on_improvement is not None:
                        on_improvement(best)
                estimate = max(estimate, math.floor(target * length / used))
            for receiver in [r for r, (_, t) in running.items() if t <= best[1]["n"] or t > estimate + 1]:
                stop(receiver)
            if best[1]["n"] >= ceiling:
                break
    finally:
        for receiver in list(running):
            stop(receiver)
    return best
