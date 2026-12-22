"""Thử nhiều cách xếp rập theo hàng và cột từ JSON đầu vào."""

from time import perf_counter

CLI_STARTED = perf_counter()

import argparse
import json
import math
import sys
from dataclasses import dataclass
from pathlib import Path

from validate_layout import EPSILON, read_problem, validate_layout


GAP = 1.01
EDGE = EPSILON / 2


@dataclass
class Shelf:
    y: float
    height: float
    next_x: float = 0.0


@dataclass
class PieceBox:
    piece_id: str
    quantity: int
    area: float
    radius: int
    vertices: tuple[tuple[float, float], ...]
    width: float
    height: float


def pack_shelves(length, width, ordered_pieces, target):
    shelves = []
    placements = []
    for piece in ordered_pieces:
        shelf_index = 0
        for copy_index in range(target * piece.quantity):
            while shelf_index < len(shelves):
                shelf = shelves[shelf_index]
                if piece.height <= shelf.height and shelf.next_x + piece.width <= length + EDGE:
                    break
                shelf_index += 1
            if shelf_index == len(shelves):
                y = shelves[-1].y + shelves[-1].height + GAP if shelves else 0.0
                if y + piece.height > width + EDGE:
                    return None
                shelves.append(Shelf(y, piece.height))

            shelf = shelves[shelf_index]
            placements.append((piece, copy_index // piece.quantity + 1, shelf.next_x, shelf.y))
            shelf.next_x += piece.width + GAP
    return placements


def piece_box(piece_id, piece, quarter_turn):
    if piece.radius:
        diameter = 2 * piece.radius
        return PieceBox(piece_id, piece.quantity, piece.area, piece.radius, (), diameter, diameter)

    vertices = [(-y, x) for x, y in piece.vertices] if quarter_turn else piece.vertices
    xs, ys = zip(*vertices)
    min_x, min_y = min(xs), min(ys)
    offsets = tuple((x - min_x, y - min_y) for x, y in vertices)
    return PieceBox(piece_id, piece.quantity, piece.area, 0, offsets, max(xs) - min_x, max(ys) - min_y)


def export_layout(packed, fabric_length, columns):
    def coordinates(x, y):
        if columns:
            x, y = fabric_length - y, x
        return [round(x, 9), round(y, 9)]

    placements = []
    for piece, set_id, x, y in packed:
        placement = {"set_id": set_id, "piece_id": piece.piece_id}
        if piece.radius:
            placement["center"] = coordinates(x + piece.radius, y + piece.radius)
        else:
            placement["vertices"] = [coordinates(x + vx, y + vy) for vx, vy in piece.vertices]
        placements.append(placement)
    return {"placements": placements}


def solve_with_report(problem, *, baseline=False):
    """Trả bố trí hợp lệ tốt nhất tìm được và kết quả chấm cục bộ."""
    length, width, pieces = read_problem(problem)
    options = [tuple(piece_box(piece_id, piece, turn) for turn in (False, True)) for piece_id, piece in pieces.items()]
    best = {"placements": []}
    best_report = validate_layout(problem, best)
    order_keys = [lambda piece: piece.height]
    if not baseline:
        order_keys += [lambda piece: piece.area, lambda piece: max(piece.width, piece.height)]

    # Diện tích hộp đã cộng khe không đổi khi xoay một phần tư vòng.
    padded_set_area = math.fsum(
        first.quantity * (first.width + GAP) * (first.height + GAP) for first, _ in options
    )
    padded_fabric_area = (length + GAP + EDGE) * (width + GAP + EDGE)
    upper_bound = math.floor(math.nextafter(padded_fabric_area / padded_set_area, math.inf))
    for columns in ((False,) if baseline else (False, True)):
        span, depth = (width, length) if columns else (length, width)
        available = [choices[:1] for choices in options] if baseline else options
        fitting = [
            [piece for piece in choices if piece.width <= span + EDGE and piece.height <= depth + EDGE]
            for choices in available
        ]
        if any(not choices for choices in fitting):
            continue

        orientations = [[choices[0] for choices in fitting]]
        if not baseline:
            orientations += [
                [choices[-1] for choices in fitting],
                [min(choices, key=lambda piece: piece.height) for choices in fitting],
                [min(choices, key=lambda piece: piece.width) for choices in fitting],
            ]
        tried = set()
        for oriented in orientations:
            for order_key in order_keys:
                ordered = sorted(oriented, key=order_key, reverse=True)
                signature = tuple((piece.piece_id, piece.width, piece.height) for piece in ordered)
                if signature in tried:
                    continue
                tried.add(signature)
                for target in range(upper_bound, best_report["n"], -1):
                    packed = pack_shelves(span, depth, ordered, target)
                    if packed is None:
                        continue
                    solution = export_layout(packed, length, columns)
                    report = validate_layout(problem, solution)
                    if report["valid"]:
                        best, best_report = solution, report
                        break
                if best_report["n"] == upper_bound:
                    return best, best_report
    return best, best_report


def solve_layout(problem, *, baseline=False):
    return solve_with_report(problem, baseline=baseline)[0]


def main(*, started=None):
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path, help="JSON đầu vào của đề")
    parser.add_argument("output", type=Path, help="Tệp JSON để ghi bố trí")
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--baseline", action="store_true", help="Chạy một lượt xếp theo hàng của bước 2")
    modes.add_argument("--geometry", action="store_true", help="Thử thêm bộ bằng đường biên thật ở bước 4")
    modes.add_argument("--repack", action="store_true", help="Thử xếp lại cục bộ để thêm bộ ở bước 5")
    modes.add_argument("--nfp", action="store_true", help="Thử xếp bằng No-Fit Polygon")
    modes.add_argument("--quality", action="store_true", help="Ưu tiên số bộ, chạy các lượt tìm kiếm mở rộng")
    modes.add_argument("--maxrects", action="store_true", help="Xếp bằng MaxRects")
    modes.add_argument("--bounded", action="store_true", help="Tối ưu trong giới hạn 120 giây")
    modes.add_argument("--hybrid", action="store_true", help="Kết hợp NFP, MaxRects và lấp nhiều vùng trống")
    modes.add_argument("--advanced", action="store_true", help="Tối ưu bằng quét lưới và Sparrow dưới hạn giờ")
    modes.add_argument("--timed", action="store_true", help="Tìm kiếm mở rộng với ngân sách thi")
    modes.add_argument("--ladder", action="store_true", help="Bậc thang Sparrow với ngân sách thi")
    args = parser.parse_args()

    try:
        if args.input.resolve() == args.output.resolve():
            raise ValueError("Hãy dùng hai đường dẫn khác nhau cho đầu vào và đầu ra.")
        problem = json.loads(args.input.read_text(encoding="utf-8-sig"))
        if args.ladder:
            from algorithms.ladder_layout import solve_ladder

            solution, report = solve_ladder(problem, started=started)
        elif args.timed:
            from algorithms.timed_layout import solve_timed

            solution, report = solve_timed(problem, started=started)
        elif args.advanced:
            from algorithms.advanced_layout import solve_advanced

            solution, report = solve_advanced(problem)
        elif args.quality:
            from algorithms.quality_layout import optimize_quality

            solution, report = optimize_quality(problem)
        elif args.maxrects:
            from algorithms.maxrects_layout import solve_maxrects

            solution, report = solve_maxrects(problem)
        elif args.bounded:
            from algorithms.bounded_layout import solve_bounded

            solution, report = solve_bounded(problem)
        elif args.hybrid:
            from algorithms.hybrid_layout import solve_hybrid

            solution, report = solve_hybrid(problem)
        else:
            solution, report = solve_with_report(problem, baseline=args.baseline)
        if args.geometry or args.repack:
            from algorithms.nest_geometry import improve_geometry

            solution, report = improve_geometry(problem, solution, report)
        if args.repack:
            from algorithms.repack_layout import improve_by_repacking

            solution, report = improve_by_repacking(problem, solution, report)
        if args.nfp:
            from algorithms.nfp_layout import improve_with_nfp

            solution, report = improve_with_nfp(problem, solution, report)
        # Mở ở chế độ tạo mới để giữ an toàn cho tệp mẫu và kết quả cũ.
        with args.output.open("x", encoding="utf-8") as output:
            json.dump(solution, output, ensure_ascii=False, separators=(",", ":"))
            output.write("\n")
    except (OSError, ValueError, OverflowError) as error:
        parser.exit(2, f"Lỗi: {error}\n")

    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main(started=CLI_STARTED))
