"""Tăng số bộ bằng quét lưới và xếp dải, dưới cùng hạn giờ."""

from functools import partial
from time import perf_counter

from .bounded_layout import solve_bounded
from .hybrid_layout import solve_hybrid
from .raster_layout import improve_raster
from .sparrow_layout import improve_sparrow


def improve_advanced(problem, baseline, *, started, deadline, on_improvement=None):
    raster = improve_raster(problem, *baseline, deadline=min(started + 65, deadline), on_improvement=on_improvement)
    if raster[1]["n"] > baseline[1]["n"]:
        return raster, raster[1]["n"]
    return improve_sparrow(problem, *raster, deadline=deadline, on_improvement=on_improvement), raster[1]["n"]


def advanced_worker(problem, initial, deadline, output, *, baseline=None, started=None):
    started = perf_counter() if started is None else started
    try:
        if baseline is None:
            baseline = solve_hybrid(problem)
        if baseline[1]["n"] > initial[1]["n"]:
            output.send(baseline)
        improve_advanced(problem, baseline, started=started, deadline=deadline - 2, on_improvement=output.send)
    finally:
        output.close()


def solve_advanced(problem, *, search_seconds=110.0, baseline=None, started=None, on_improvement=None):
    started = perf_counter() if started is None else started
    remaining = search_seconds - (perf_counter() - started)
    search = partial(advanced_worker, baseline=baseline, started=started)
    return solve_bounded(problem, search_seconds=remaining, search=search, initial=baseline,
                         on_improvement=on_improvement)
