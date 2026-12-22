"""Tìm bố trí dưới hạn giờ và trả bản hợp lệ gần nhất nếu worker hết giờ."""

from json import dumps
from multiprocessing import get_context
from multiprocessing.connection import wait
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter

from .maxrects_layout import solve_maxrects
from .nest_geometry import improve_geometry
from .nfp_layout import improve_with_nfp
from .quality_layout import fill_empty_strips
from .repack_layout import improve_by_repacking
from solve_layout import solve_with_report
from validate_layout import validate_layout


def search_worker(problem, initial, deadline, output):
    best = initial

    def keep(candidate):
        nonlocal best
        if candidate[1]["valid"] and candidate[1]["n"] > best[1]["n"]:
            best = candidate
            output.send(best)

    try:
        shelf = solve_with_report(problem)
        keep(shelf)
        remaining = deadline - perf_counter()
        if remaining <= 0:
            return
        rectangles = solve_maxrects(problem, seconds=min(8, remaining))
        keep(rectangles)
        for seed in (shelf, rectangles):
            if perf_counter() >= deadline:
                return
            keep(fill_empty_strips(problem, *seed))

        keep(improve_geometry(problem, *best))
        nfp_seed = max((shelf, rectangles), key=lambda result: result[1]["n"])
        short_search = improve_with_nfp(problem, *nfp_seed, deadline=min(deadline, perf_counter() + 8), on_improvement=keep)
        keep(short_search)
        if perf_counter() >= deadline:
            return
        keep(fill_empty_strips(problem, *short_search))

        # Gửi từng bố trí hợp lệ trước khi bắt đầu một lượt tìm kiếm dài hơn.
        keep(improve_by_repacking(problem, *best))
        extended = improve_with_nfp(problem, *best, thorough=True, deadline=deadline - 5, on_improvement=keep)
        keep(extended)
        if perf_counter() < deadline:
            keep(fill_empty_strips(problem, *extended))
            keep(improve_by_repacking(problem, *best))
    finally:
        output.close()


def solve_bounded(problem, *, search_seconds=110.0, search=search_worker, secondary=None,
                  initial=None, on_improvement=None):
    """Dành 10 giây ngoài ngân sách mặc định để kết thúc và xuất JSON."""
    deadline = perf_counter() + search_seconds
    empty = {"placements": []}
    best = (empty, validate_layout(problem, empty)) if initial is None else initial
    if perf_counter() >= deadline:
        return best

    context = get_context("spawn")
    scratch = TemporaryDirectory() if secondary is not None else None
    latest = Path(scratch.name) / "incumbent.json" if scratch else None
    workers = []
    receivers = []
    try:
        for target in (search,) if secondary is None else (search, secondary):
            receiver, sender = context.Pipe(duplex=False)
            receivers.append(receiver)
            args = (problem, best, deadline, sender)
            if target is secondary:
                args += (latest,)
            worker = context.Process(target=target, args=args, daemon=True)
            with sender:
                worker.start()
            workers.append(worker)
        while receivers and perf_counter() < deadline:
            for receiver in wait(receivers, max(0, deadline - perf_counter())):
                try:
                    candidate = receiver.recv()
                except (EOFError, BrokenPipeError):
                    receiver.close()
                    receivers.remove(receiver)
                    continue
                if candidate[1]["valid"] and candidate[1]["n"] > best[1]["n"]:
                    best = candidate
                    if latest is not None:
                        pending = latest.with_suffix(".tmp")
                        pending.write_text(dumps(best, separators=(",", ":")), encoding="utf-8")
                        try:
                            pending.replace(latest)
                        except PermissionError:
                            pass  # Windows may still have the previous snapshot open for reading.
                    if on_improvement is not None:
                        on_improvement(best)
    finally:
        for receiver in receivers:
            receiver.close()
        for worker in workers:
            if worker.is_alive():
                worker.terminate()
        for worker in workers:
            worker.join(timeout=1)
            if worker.is_alive():
                worker.kill()
                worker.join(timeout=1)
        if scratch is not None:
            scratch.cleanup()
    return best
