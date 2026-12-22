"""Tìm số bộ cao trong ngân sách thi, có lưu mốc hợp lệ sau mỗi cải thiện."""

import os
from functools import partial
from json import loads
from time import perf_counter

from .advanced_layout import improve_advanced
from .bounded_layout import solve_bounded
from .hybrid_layout import fill_box_gaps, solve_hybrid
from .quality_layout import fill_empty_strips
from .raster_layout import improve_raster
from solve_layout import solve_with_report
from .sparrow_layout import pack_sparrow_fast, repack_tail, search_strip, tile_strips
from .tile_layout import search_tiles
from validate_layout import read_problem, validate_layout

SIMPLE_SET = 8  # Số mảnh mỗi bộ; bộ train của BTC ít nhất 9 mảnh nên không bị tốn thời gian này.


def improve_timed(problem, baseline, deadline, *, on_improvement=None):
    length, width, pieces = read_problem(problem)
    ceiling = int(length * width / sum(piece.area * piece.quantity for piece in pieces.values()) + 1e-6)
    best = baseline

    def keep(candidate):
        nonlocal best
        if candidate[1]["valid"] and candidate[1]["n"] > best[1]["n"]:
            best = candidate
            if on_improvement is not None:
                on_improvement(candidate)

    keep(fill_empty_strips(problem, *best))
    raster_end = min(deadline - 8, perf_counter() + 23)
    keep(improve_raster(problem, *best, deep=True, deadline=raster_end, on_improvement=keep))
    keep(fill_box_gaps(problem, *best))

    if best[1]["n"] == baseline[1]["n"] and best[1]["n"] < ceiling and deadline - perf_counter() >= 20:
        solution = pack_sparrow_fast(problem, best[1]["n"] + 1, width, 18, 102,
                                     columns=False, rotation_step=90, compress=True, deadline=deadline)
        if solution is not None:
            keep((solution, validate_layout(problem, solution)))

    if best[1]["n"] == baseline[1]["n"] and best[1]["n"] < ceiling and deadline - perf_counter() >= 27:
        solution = pack_sparrow_fast(problem, best[1]["n"] + 1, width, 24, 102,
                                     columns=False, rotation_step=90, compress=True, wider_search=True, deadline=deadline)
        if solution is not None:
            keep((solution, validate_layout(problem, solution)))

    attempt = 0
    settings = [(False, 90), (False, 45), (True, 90), (False, None), (True, 45), (True, None)]
    while best[1]["n"] < ceiling:
        seconds = min(7 if attempt < len(settings) else 11, int(deadline - perf_counter()) - 1)
        if seconds < 2:
            break
        columns, rotation = settings[attempt % len(settings)]
        extra = 2 if attempt % 4 == 3 else 1
        target = min(ceiling, best[1]["n"] + extra)
        solution = pack_sparrow_fast(problem, target, length if columns else width, seconds, 101 + attempt,
                                     columns=columns, rotation_step=rotation, deadline=deadline)
        if solution is not None:
            checked = validate_layout(problem, solution)
            keep((solution, checked))
        attempt += 1
    return best


def timed_worker(problem, initial, deadline, output, *, baseline=None, hybrid=None, started=None):
    started = perf_counter() if started is None else started
    try:
        if baseline is None:
            if hybrid is None:
                hybrid = solve_hybrid(problem)
                output.send(hybrid)
            baseline, _ = improve_advanced(problem, hybrid, started=started,
                                           deadline=min(deadline - 4, started + 108), on_improvement=output.send)
        improve_timed(problem, baseline, deadline - 2, on_improvement=output.send)
    finally:
        output.close()


def strip_worker(problem, initial, deadline, output, latest):
    length, width, pieces = read_problem(problem)
    ceiling = int(length * width / sum(piece.area * piece.quantity for piece in pieces.values()) + 1e-6)
    best = initial

    def keep(candidate):
        nonlocal best
        if candidate[1]["n"] > best[1]["n"]:
            best = candidate
            output.send(best)

    def incumbent():
        try:
            candidate = loads(latest.read_bytes())
        except FileNotFoundError:
            return best
        return max((best, candidate), key=lambda pair: pair[1]["n"])

    with output:
        keep(solve_with_report(problem))
        if length >= width:
            if sum(piece.quantity for piece in pieces.values()) <= SIMPLE_SET:
                # Bộ rất ít mảnh thường xếp tốt nhất theo lưới đều, raster tìm ra trong vài giây còn ô mẫu bỏ lỡ.
                keep(improve_raster(problem, *best, deadline=perf_counter() + 6, on_improvement=keep))
                keep(improve_raster(problem, *best, deadline=perf_counter() + 9, on_improvement=keep, multi_order=True))
            # Ô mẫu Sparrow ghép dọc tấm vải dùng gần hết ngân sách; chừa một lõi cho tiến trình chính.
            search_tiles(problem, deadline - 2, keep, known_count=lambda: incumbent()[1]["n"],
                         workers=max(1, (os.cpu_count() or 2) - 1))
            if deadline - perf_counter() < 20:
                return
            # Ô mẫu bỏ cuộc sớm (ví dụ mảnh chỉ vừa khổ vải khi xoay đúng một góc lẻ): dùng các bước cũ.
        keep(improve_raster(problem, *best, deadline=min(deadline - 3, perf_counter() + 13), on_improvement=keep))
        keep(improve_raster(problem, *incumbent(), deadline=min(deadline - 48, perf_counter() + 39),
                            on_improvement=keep, multi_order=True))
        tile_strips(problem, incumbent()[1]["n"], min(deadline - 19, perf_counter() + 32), keep)
        repack_tail(problem, incumbent(), min(deadline - 16, perf_counter() + 20), keep)
        search_strip(problem, incumbent()[1]["n"], ceiling, deadline - 2, keep,
                     known_count=lambda: incumbent()[1]["n"])


def solve_timed(problem, *, search_seconds=114.0, baseline=None, hybrid=None, started=None,
                parallel_search=True, on_improvement=None):
    started = perf_counter() if started is None else started
    return solve_bounded(problem, initial=baseline if baseline is not None else hybrid,
                         search_seconds=search_seconds - (perf_counter() - started),
                         search=partial(timed_worker, baseline=baseline, hybrid=hybrid, started=started),
                         secondary=strip_worker if parallel_search else None,
                         on_improvement=on_improvement)
