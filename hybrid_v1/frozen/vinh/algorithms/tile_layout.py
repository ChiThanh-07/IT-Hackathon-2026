"""Xếp vài bộ thật chặt thành một ô mẫu, lặp ô theo chiều dài vải rồi lấp phần dư bằng ô nhỏ hơn.

Ô được ghép sát theo hình thật: ô sau trượt sang trái đến khi khe thật giữa hai ô còn SEAM,
và có thể xoay 180° nếu cách đó cho hai mép ăn khớp hơn.
"""

import math
import os
import sys
from threading import Lock, Thread
from time import perf_counter

import spyrrow
from shapely import Point, Polygon
from shapely.affinity import translate

from .sparrow_layout import _strip_instance, aligned_orientations, combine_tiles, export_sparrow, right_edge
from validate_layout import EPSILON, read_problem, validate_layout

SEAM = 1.02  # Khe giữa hai ô mẫu, lớn hơn 1 mm để chừa sai số làm tròn.
SEPARATION = 1.022  # Khe Sparrow giữ giữa hai mảnh và giữa mảnh với mép dải.
# Pha nén: Sparrow nén tiếp cả dải n+1 bộ, khởi đầu từ các ô đã ghép (cần spyrrow vá, scripts/patch_spyrrow.py).
SQUEEZE_SEPARATION = 1.015  # Nhỏ hơn SEAM và SEPARATION để lời giải khởi đầu chắc chắn hợp lệ với Sparrow.
HEIGHT_TRIM = 0.03  # Ô mẫu chừa lại chừng này của khổ vải, để mỗi vòng nén còn chỗ nới mép dải.
# Lời giải xuất ra rồi nhập lại bị làm tròn, khe thật hụt tới ~0,0015 mm nên Sparrow có thể coi nó là chồng mảnh.
# Mỗi vòng nén nới khe thêm 0,001 mm, bị từ chối thì nới tiếp; nới hết mức khe vẫn trên 1 mm, mảnh vẫn trong vải.
SQUEEZE_RELIEF, SQUEEZE_RELIEF_MAX = 0.001, 0.012
# Chỉ nén khi dãy ô n+1 bộ dài hơn tấm vải không quá 2%.
SQUEEZE_REACH = 1.02
SQUEEZE_ROUND = 12  # Giây mỗi vòng nén; sau mỗi vòng ghép lại các nhóm để xem đã vừa tấm vải chưa.
# So 8 kiểu nén từ cùng dãy khởi đầu trên 24 bộ train ngoài 40 bộ báo cáo (benchmark_squeeze.py, 36 giây, 1 luồng):
# xoay liên tục, thử nhanh rồi bỏ, bước lớn lên khi thành công bớt 28,5 mm; kiểu cũ (góc rời rạc) bớt 1,9 mm.
SQUEEZE_OVERRIDES = dict(cmpr_strikes=1, cmpr_iters=10, cmpr_step0=0.001, cmpr_step1=0.00003, cmpr_decay=0.8,
                         cmpr_recover=2)
# Chọn trên bộ train ngoài 40 bộ báo cáo (benchmark_tile_density.py): Sparrow kiên nhẫn hơn với một độ dài,
# lấy nhiều mẫu vị trí hơn và lấp các rãnh lõm hẹp, ô mẫu dày hơn ~0,2% mỗi thay đổi.
SPARROW_OPTIONS = dict(iter_no_imprv_limit=100, strike_limit=2, n_container_samples=80, n_focussed_samples=40,
                       narrow_concavity_cutoff=(0.01, 0.01))
ITEMS_PER_TILE = 56  # Sparrow hội tụ tốt trong vài chục giây với khoảng 40–80 mảnh.
# Hằng số bên trong Sparrow (spyrrow vá mới đặt được): ước lượng chồng lấn "cứng" hơn và bước tinh chỉnh cuối
# nhỏ hơn giúp gỡ các chỗ chạm nhau sát khe 1 mm. Hai giá trị lấy từ repo minhkoytech (WHOLE_OPTIONS, v16) và được
# kiểm lại bằng benchmark_tile_density.py trên bộ train ngoài 40 bộ báo cáo: ô dày thêm 0,41% ± 0,09%.
SPARROW_TUNING = dict(eps=0.005, snd_t0=0.005)
CAN_SQUEEZE = hasattr(spyrrow, "set_tuning")  # Chỉ bản vá mới có; bản pip bỏ qua pha nén.
if CAN_SQUEEZE:
    for _name, _value in SPARROW_TUNING.items():
        spyrrow.set_tuning(_name, _value)


class Tile:
    """Một ô `sets` bộ nằm trong [0, extent] × [0, W], kèm bản xoay 180° quanh tâm ô."""

    def __init__(self, sets, extent, layout, pieces, width, placed=()):
        self.sets, self.extent = sets, extent
        tops = [y for placement in layout["placements"] for y in _ys(placement, pieces)]
        top = max(max(tops), width - HEIGHT_TRIM)  # Lật trong [0, top]: hai bản cùng khung y để ghép và để nén.
        self.variants = [layout, _turn(layout, pieces, extent, top)]
        self.shapes = [_shapes(variant, pieces) for variant in self.variants]
        # (mã mảnh, góc, x, y) theo khung của layout, để dựng lời giải khởi đầu cho pha nén.
        self.placed = [_placed_in_layout(placed, layout, pieces)] if placed else []
        if self.placed:
            self.placed.append([(pid, angle if pieces[pid].radius else (angle + 180) % 360, extent - x, top - y)
                                for pid, angle, x, y in self.placed[0]])


def _ys(placement, pieces):
    if "center" in placement:
        radius = pieces[placement["piece_id"]].radius
        return [placement["center"][1] - radius, placement["center"][1] + radius]
    return [y for _, y in placement["vertices"]]


def _placed_in_layout(placed, layout, pieces):
    """Dời góc đặt của Sparrow về khung của layout đã xuất (export_sparrow trừ đi mép trái và mép dưới)."""
    item, first = placed[0], layout["placements"][0]
    piece = pieces[item.id]
    if piece.radius:
        reference = item.translation
        exported = first["center"]
    else:
        t = math.radians(item.rotation)
        vx, vy = piece.vertices[0]
        reference = (item.translation[0] + vx * math.cos(t) - vy * math.sin(t),
                     item.translation[1] + vx * math.sin(t) + vy * math.cos(t))
        exported = first["vertices"][0]
    dx, dy = reference[0] - exported[0], reference[1] - exported[1]
    return [(p.id, p.rotation, p.translation[0] - dx, p.translation[1] - dy) for p in placed]


def _turn(layout, pieces, extent, top):
    turned = []
    for placement in layout["placements"]:
        moved = dict(placement)
        if "center" in placement:
            x, y = placement["center"]
            moved["center"] = [round(extent - x, 9), round(top - y, 9)]
        else:
            moved["vertices"] = [[round(extent - x, 9), round(top - y, 9)] for x, y in placement["vertices"]]
        turned.append(moved)
    return {"placements": turned}


def _shapes(layout, pieces):
    """(hình, bán kính, x trái, x phải) của từng mảnh; hình tròn giữ tâm để đo khoảng cách chính xác."""
    shapes = []
    for placement in layout["placements"]:
        radius = pieces[placement["piece_id"]].radius
        geometry = Point(placement["center"]) if radius else Polygon(placement["vertices"])
        x0, _, x1, _ = geometry.bounds
        shapes.append((geometry, radius, x0 - radius, x1 + radius))
    return shapes


def _advance(left, left_variant, right, right_variant):
    """Khoảng dời nhỏ nhất của ô phải so với ô trái để khe thật giữa hai ô không dưới SEAM."""
    start = left.extent + SEAM
    window = min(left.extent, right.extent) / 2
    near_left = [s for s in left.shapes[left_variant] if s[3] >= left.extent - window]
    near_right = [s for s in right.shapes[right_variant] if s[2] <= window]

    def clear(shift):
        for a, ra, _, a1 in near_left:
            for b, rb, b0, _ in near_right:
                if b0 + shift - SEAM <= a1 and a.distance(translate(b, shift)) - ra - rb < SEAM:
                    return False
        return True

    # Trượt dần sang trái tới lần va đầu tiên rồi chia đôi trong bước cuối.
    good, step = start, 4.0
    while good - step >= start - window and clear(good - step):
        good -= step
    bad = good - step
    for _ in range(14):
        middle = (good + bad) / 2
        good, bad = (middle, bad) if clear(middle) else (good, middle)
    return good


class Chain:
    """Ghép một dãy ô, chọn bản xoay cho từng ô để dãy ngắn nhất theo cách tham lam."""

    def __init__(self):
        self.cache = {}

    def advance(self, a, va, b, vb):
        key = (id(a), va, id(b), vb)
        if key not in self.cache:
            self.cache[key] = _advance(a, va, b, vb)
        return self.cache[key]

    def build(self, tiles):
        offsets, variants = [0.0], [0]
        for previous, tile in zip(tiles, tiles[1:]):
            shift, variant = min((self.advance(previous, variants[-1], tile, v), v) for v in (0, 1))
            offsets.append(offsets[-1] + shift)
            variants.append(variant)
        return offsets[-1] + tiles[-1].extent, offsets, variants


def _solve_batch(problem, pieces, jobs, seconds, workers, deadline):
    """Chạy song song mỗi việc `(sets, seed)` bằng Sparrow trong dải cao bằng khổ vải; trả các Tile xếp được.

    Mật độ Sparrow dao động khoảng 1% giữa các lượt, nên nhiều lượt ít luồng có lợi hơn một lượt nhiều luồng.
    """
    seconds = int(min(seconds, deadline - perf_counter() - 4))
    if seconds < 1 or not jobs:
        return []
    tiles = [None] * len(jobs)
    threads = [Thread(target=_solve_one, args=(problem, pieces, sets, seconds, seed,
                                               max(1, workers // len(jobs)), tiles, slot))
               for slot, (sets, seed) in enumerate(jobs)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    return [tile for tile in tiles if tile is not None]


def _solve_one(problem, pieces, sets, seconds, seed, workers, tiles, slot):
    width = problem["W"]
    # Sparrow giữ khe min_items_separation cả với hai mép dải, nhưng mép vải không cần khe:
    # nới dải mỗi mép đúng bằng khe đó để mảnh được nằm sát mép vải (lấy lại ~2 mm bề rộng).
    instance = _strip_instance(pieces, sets, width - HEIGHT_TRIM + 2 * SEPARATION, aligned_orientations(pieces))
    config = spyrrow.StripPackingConfig(total_computation_time=seconds, min_items_separation=SEPARATION,
                                        num_workers=workers, seed=seed, early_termination=False, **SPARROW_OPTIONS)
    try:
        result = instance.solve(config)
    except (ValueError, RuntimeError):
        return
    layout = export_sparrow(result.placed_items, pieces)
    if layout is None:
        return
    extent = max(right_edge(placement, pieces) for placement in layout["placements"])
    if validate_layout({**problem, "L": math.ceil(extent)}, layout)["valid"]:
        tiles[slot] = Tile(sets, extent, layout, pieces, width, result.placed_items)


class _Group:
    """Nhóm ô liền nhau trong dãy n+1 bộ, được Sparrow nén riêng qua nhiều vòng.

    Lời giải của vòng trước làm điểm khởi đầu cho vòng sau, nên nén cộng dồn mà không phải dựng lại.
    """

    def __init__(self, problem, pieces, tiles, offsets, variants, relief=0.0):
        # Sparrow dùng đa giác 32 cạnh ngoại tiếp hình tròn, nhô ra gần 0,5% bán kính: tách các ô để khỏi chạm.
        # Hệ số 6 (2 hình tròn × 3) đủ cả khi chúng chạm chéo nhau.
        slack = 6 * max(piece.radius or 0 for piece in pieces.values()) * (1 / math.cos(math.pi / 32) - 1)
        self.placed, self.extent = [], 0.0  # Khung của nhóm: mép trái và mép dưới ở 0.
        for index, (tile, offset, variant) in enumerate(zip(tiles, offsets, variants)):
            shift = offset - offsets[0] + index * slack
            self.placed += [(pid, angle, x + shift, y) for pid, angle, x, y in tile.placed[variant]]
            self.extent = shift + tile.extent
        self.problem, self.pieces, self.tiles = problem, pieces, list(tiles)
        self.sets = sum(tile.sets for tile in tiles)
        self.tile = None
        self.relief = relief  # Khe đã nới so với SQUEEZE_SEPARATION.

    def line(self):
        return [self.tile] if self.tile else self.tiles

    def step(self, seconds, seed, workers=1):
        options = {k: v for k, v in SPARROW_OPTIONS.items() if k != "narrow_concavity_cutoff"}
        while True:
            separation = SQUEEZE_SEPARATION - self.relief
            margin = separation + SQUEEZE_RELIEF + self.relief
            state = spyrrow.StripPackingSolution(self.extent + 2 * margin + 0.01, [
                spyrrow.PlacedItem(pid, (x + margin, y + margin), angle) for pid, angle, x, y in self.placed])
            # Xoay liên tục: mảnh lách được vài phần độ.
            instance = _strip_instance(self.pieces, self.sets, self.problem["W"] - HEIGHT_TRIM + 2 * margin,
                                       {pid: None for pid in self.pieces})
            config = spyrrow.StripPackingConfig(total_computation_time=None, exploration_time=1,
                                                compression_time=max(1, seconds - 1), min_items_separation=separation,
                                                num_workers=workers, seed=seed, early_termination=False,
                                                poly_simpl_tolerance=None, **options)
            try:
                result = instance.solve(config, initial_solution=state, overrides=SQUEEZE_OVERRIDES)
                break
            except (ValueError, RuntimeError) as error:
                if self.relief + SQUEEZE_RELIEF > SQUEEZE_RELIEF_MAX:
                    _debug(f"nén {self.sets} bộ: lỗi {error}")
                    return
                self.relief += SQUEEZE_RELIEF
        self.relief = min(SQUEEZE_RELIEF_MAX, self.relief + SQUEEZE_RELIEF)
        layout = export_sparrow(result.placed_items, self.pieces)
        self.extent = max(right_edge(placement, self.pieces) for placement in layout["placements"])
        self.tile = Tile(self.sets, self.extent, layout, self.pieces, self.problem["W"], result.placed_items)
        self.placed = self.tile.placed[0]


def _split(tiles, offsets, variants, parts):
    """Chia dãy ô thành tối đa `parts` nhóm liền nhau dài gần bằng nhau."""
    used = offsets[-1] + tiles[-1].extent
    groups = [[] for _ in range(parts)]
    for tile, offset, variant in zip(tiles, offsets, variants):
        groups[min(parts - 1, int((offset + tile.extent / 2) / used * parts))].append((tile, offset, variant))
    return [tuple(zip(*group)) for group in groups if group]


def _debug(message):
    if os.environ.get("TILE_DEBUG"):
        print(message, file=sys.stderr, flush=True)


def _plans(library, main, length):
    """Các dãy ô (nhiều ô chính rồi tối đa hai ô phụ), xếp giảm dần theo số bộ."""
    kinds = sorted(library)
    pitch = {k: library[k].extent * 0.9 for k in kinds}  # cận dưới thô của bước ghép sau khi trượt
    plans = []
    for reps in range(int(length // pitch[main]) + 2):
        for extra in [()] + [(k,) for k in kinds] + [(a, b) for a in kinds for b in kinds if a <= b]:
            order = [main] * reps + list(extra)
            if order and sum(pitch[k] for k in order) <= length:
                plans.append((sum(order), order))
    plans.sort(key=lambda plan: -plan[0])
    return plans


def _layout(tiles, offsets, variants):
    return combine_tiles([(tile.sets, offset, tile.variants[variant])
                          for tile, offset, variant in zip(tiles, offsets, variants)])


def search_tiles(problem, deadline, keep, *, known_count=lambda: 0, workers=None):
    """Tìm bố trí ghép ô cho đến `deadline`; gọi `keep` với mỗi bố trí hợp lệ có thêm bộ."""
    length, width, pieces = read_problem(problem)
    if length < width:
        return  # Dải chạy theo chiều dài; vải đứng dọc để các nhánh khác xử lý.
    workers = workers or os.cpu_count() or 1
    runs = max(1, min(3, workers // 2))
    set_area = sum(piece.area * piece.quantity for piece in pieces.values())
    per_set = sum(piece.quantity for piece in pieces.values())
    ceiling = math.floor(length * width / set_area + EPSILON)
    guess = max(1, min(ceiling, round(ITEMS_PER_TILE / per_set)))
    library = {}
    chain = Chain()
    found = 0
    seeds = iter(range(501, 10**6))
    lock = Lock()
    squeezed = {}  # Số bộ đã thử nén -> độ dài dãy lúc bắt đầu.

    def accept(solution, report):
        nonlocal found
        with lock:
            if report["valid"] and report["n"] > found:
                found = report["n"]
                keep((solution, report))

    def density(sets):
        return sets * set_area / (library[sets].extent * width)

    def offer(tiles):
        nonlocal found
        with lock:
            for tile in tiles:
                if tile.sets not in library or tile.extent < library[tile.sets].extent:
                    library[tile.sets] = tile
        if not library:
            return
        main = max(library, key=density)
        _debug("ô: " + ", ".join(f"{k}b {library[k].extent:.0f}mm {density(k):.3f}" for k in sorted(library)))
        for total, order in _plans(library, main, length):
            if total <= max(found, known_count()):
                return
            tiles = [library[k] for k in order]
            used, offsets, variants = chain.build(tiles)
            if used > length - EPSILON:
                continue
            solution = _layout(tiles, offsets, variants)
            report = validate_layout(problem, solution)
            if report["valid"] and report["n"] == total:
                accept(solution, report)
                return

    def squeeze_target():
        """Dãy ô ngắn nhất chứa thêm một bộ, nếu nó dài hơn tấm vải không quá SQUEEZE_REACH."""
        main = max(library, key=density)
        target = max(found, known_count()) + 1
        best = None
        candidates = [order for total, order in _plans(library, main, length * SQUEEZE_REACH) if total == target]
        for order in candidates[:40]:
            tiles = [library[k] for k in order]
            if not all(tile.placed for tile in tiles):
                continue
            used, offsets, variants = chain.build(tiles)
            if used <= length * SQUEEZE_REACH and (best is None or used < best[0]):
                best = (used, tiles, offsets, variants)
        return best

    def run_squeeze(parts):
        groups, goal = [], 0
        while deadline - perf_counter() >= 10:
            if max(found, known_count()) + 1 != goal:
                with lock:
                    target = squeeze_target()
                if target is None:
                    return
                used, tiles, offsets, variants = target
                goal = max(found, known_count()) + 1
                parts_of_line = _split(tiles, offsets, variants, parts)
                groups = [_Group(problem, pieces, *part) for part in parts_of_line]
                _debug(f"nén {goal} bộ: dãy {used:.1f}/{length} mm, {len(groups)} vùng")
            before = used
            seconds = int(min(SQUEEZE_ROUND, deadline - perf_counter() - 5))
            threads = [Thread(target=group.step, args=(seconds, next(seeds))) for group in groups]
            for thread in threads:
                thread.start()
            for thread in threads:
                thread.join()
            line = [tile for group in groups for tile in group.line()]
            used, offsets, variants = Chain().build(line)  # Ô mới mỗi vòng: không dùng lại bộ đệm theo id.
            _debug(f"  vòng {seconds} s: dãy {used:.1f} mm")
            if used <= length - EPSILON:
                layout = _layout(line, offsets, variants)
                report = validate_layout(problem, layout)
                _debug(f"  vừa tấm vải: hợp lệ={report['valid']} n={report['n']} {report.get('error', '')}")
                accept(layout, report)
            elif used - length > (before - used) * (deadline - perf_counter()) / SQUEEZE_ROUND:
                return  # Vòng sau bớt ít hơn vòng trước, nên chắc chắn không kịp: trả luồng cho việc tìm ô.

    span = deadline - perf_counter()
    if span < 8:
        return
    # Ô chính: thử cùng lúc vài cỡ quanh mức dự đoán, giữ cỡ có mật độ cao nhất làm ô lặp.
    # Ưu tiên cỡ dự đoán, rồi lớn hơn một bộ: khi ít luồng chỉ thử được một cỡ, đừng lấy cỡ nhỏ nhất.
    sizes = list(dict.fromkeys(max(1, min(ceiling, guess + d)) for d in (0, 1, -1)))[:runs]
    # 60% thời gian: ô dày hơn có lợi hơn nén lâu hơn (benchmark_line.py, 32 bộ train: 25 < 40 < 55 < 70 giây).
    offer(_solve_batch(problem, pieces, [(sets, next(seeds)) for sets in sizes], span * 0.6, workers, deadline))
    tried = set()
    while library and deadline - perf_counter() >= 6:
        if CAN_SQUEEZE and deadline - perf_counter() >= 20:
            target = max(found, known_count()) + 1
            line = squeeze_target()
            if line is not None and line[0] < squeezed.get(target, math.inf) - 5:  # Chưa thử, hoặc đã có ô ngắn hơn.
                # Mọi luồng nén dãy n+1 bộ, mỗi luồng một vùng; xong hoặc bỏ cuộc thì quay lại tìm ô phụ.
                squeezed[target] = line[0]
                run_squeeze(workers)
                continue
        main = max(library, key=density)
        tile = library[main]
        pitch = chain.build([tile, tile])[0] - tile.extent
        q = int((length - tile.extent) // pitch) + 1
        goals = []
        # Phần dư sau q, q-1, q-2 ô chính: khoảng rộng hơn cho ô phụ lớn hơn và ít bị lượng tử hóa.
        for reps in (q, q - 1, q - 2):
            room = length - reps * pitch - SEAM if reps > 0 else length
            if reps < 0 or room <= 0:
                continue
            fit = math.floor(room * width * density(main) / set_area)
            for sets in (fit, fit + 1):
                if 0 < sets and (sets, reps) not in tried and reps * main + sets > max(found, known_count()):
                    if sets not in library or library[sets].extent > room:
                        goals.append((sets, reps))
        if not goals:
            # Không còn ô phụ hứa hẹn: xếp lại ô chính bằng seed khác để có ô ngắn hơn.
            jobs = [(main, next(seeds)) for _ in range(runs)]
            offer(_solve_batch(problem, pieces, jobs, 20, workers, deadline))
            tried.clear()
            continue
        goals = sorted(set(goals))[:runs]  # Ô nhỏ trước: rẻ và dễ thắng.
        tried.update(goals)
        seconds = max(6, 3 + 0.25 * max(sets for sets, _ in goals) * per_set)
        offer(_solve_batch(problem, pieces, [(sets, next(seeds)) for sets, _ in goals], seconds, workers, deadline))
