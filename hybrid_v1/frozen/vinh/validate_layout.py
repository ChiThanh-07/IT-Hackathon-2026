"""Kiểm tra ngoại tuyến một phương án xếp rập theo đề IT Hackathon 2026."""

import argparse
import json
import math
import sys
from collections import Counter, defaultdict
from dataclasses import dataclass
from pathlib import Path

from shapely import Point, Polygon, STRtree, box


EPSILON = 1e-6
MIN_GAP = 1.0 - EPSILON


@dataclass
class Piece:
    quantity: int
    area: float
    vertices: list[tuple[float, float]] | None = None
    radius: int = 0


def array_field(obj, key):
    value = obj.get(key) if isinstance(obj, dict) else None
    if not isinstance(value, list):
        raise ValueError(f"`{key}` phải là một mảng JSON.")
    return value


def point(value):
    if not isinstance(value, list) or len(value) != 2:
        raise ValueError("Tọa độ phải có dạng [x, y].")
    if any(type(coord) not in (int, float) or not math.isfinite(coord) for coord in value):
        raise ValueError("Tọa độ phải là số hữu hạn.")
    return tuple(value)


def positive_integer(value, field):
    if type(value) is not int or value < 1:
        raise ValueError(f"`{field}` phải là số nguyên dương.")
    return value


def read_problem(data):
    definitions = array_field(data, "pieces")
    length = positive_integer(data.get("L"), "L")
    width = positive_integer(data.get("W"), "W")
    if not 1 <= len(definitions) <= 30:
        raise ValueError("Mỗi bộ phải có từ 1 đến 30 loại mảnh.")

    pieces = {}
    for definition in definitions:
        if not isinstance(definition, dict):
            raise ValueError("Mỗi loại mảnh phải là một đối tượng JSON.")
        piece_id = definition.get("id")
        if not isinstance(piece_id, str) or piece_id in pieces:
            raise ValueError("`id` phải là chuỗi và duy nhất.")
        quantity = positive_integer(definition.get("quantity"), "quantity")
        if ("radius" in definition) == ("vertices" in definition):
            raise ValueError(f"{piece_id!r} phải có đúng một trường `radius` hoặc `vertices`.")
        if "radius" in definition:
            radius = positive_integer(definition["radius"], "radius")
            pieces[piece_id] = Piece(quantity, math.pi * radius**2, radius=radius)
            continue

        vertices = [point(vertex) for vertex in array_field(definition, "vertices")]
        if not 3 <= len(vertices) <= 256:
            raise ValueError(f"{piece_id!r} phải có từ 3 đến 256 đỉnh.")
        if any(a == b for a, b in zip(vertices, vertices[1:] + vertices[:1])):
            raise ValueError(f"{piece_id!r} có hai đỉnh liên tiếp trùng nhau.")
        polygon = Polygon(vertices)
        if not polygon.is_valid or not polygon.exterior.is_ccw:
            raise ValueError(f"{piece_id!r} phải là đa giác đơn ngược chiều kim đồng hồ.")
        pieces[piece_id] = Piece(quantity, polygon.area, vertices=vertices)

    if sum(piece.quantity for piece in pieces.values()) > 40:
        raise ValueError("Một bộ có tối đa 40 mảnh.")
    return length, width, pieces


def fit_polygon(source, submitted):
    if len(source) != len(submitted):
        raise ValueError("Số đỉnh khác mảnh gốc.")

    source_x, source_y = (math.fsum(axis) / len(source) for axis in zip(*source))
    target_x, target_y = (math.fsum(axis) / len(submitted) for axis in zip(*submitted))
    centered_source = [(x - source_x, y - source_y) for x, y in source]
    centered_target = [(x - target_x, y - target_y) for x, y in submitted]
    pairs = list(zip(centered_source, centered_target))
    # Phần thực và phần ảo của tổng liên hợp nguồn nhân đích xác định góc quay khớp nhất.
    dot = math.fsum(x * u + y * v for (x, y), (u, v) in pairs)
    cross = math.fsum(x * v - y * u for (x, y), (u, v) in pairs)
    angle = math.atan2(cross, dot)
    cosine, sine = math.cos(angle), math.sin(angle)
    fitted = [
        (target_x + (cosine * x - sine * y), target_y + (sine * x + cosine * y))
        for x, y in centered_source
    ]
    if any(math.dist(a, b) > EPSILON for a, b in zip(fitted, submitted)):
        raise ValueError("Các đỉnh lệch phép xoay và dời quá 0,000001 mm.")
    return Polygon(fitted)


def check_placements(length, width, pieces, solution):
    counts = defaultdict(Counter)
    geometries, radii, bounds = [], [], []
    for index, placement in enumerate(array_field(solution, "placements"), start=1):
        try:
            if not isinstance(placement, dict):
                raise ValueError("Mảnh phải là một đối tượng JSON.")
            set_id, piece_id = placement.get("set_id"), placement.get("piece_id")
            if type(set_id) is not int:
                raise ValueError("`set_id` phải là số nguyên.")
            if not isinstance(piece_id, str) or piece_id not in pieces:
                raise ValueError(f"`piece_id` không có trong đầu vào: {piece_id!r}.")
            piece = pieces[piece_id]
            if piece.radius:
                if "vertices" in placement:
                    raise ValueError("Hình tròn phải dùng `center`.")
                geometry = Point(point(placement.get("center")))
            else:
                if "center" in placement:
                    raise ValueError("Đa giác phải dùng `vertices`.")
                submitted = [point(vertex) for vertex in array_field(placement, "vertices")]
                geometry = fit_polygon(piece.vertices, submitted)

            x0, y0, x1, y1 = geometry.bounds
            radius = piece.radius
            limits = x0 - radius, y0 - radius, x1 + radius, y1 + radius
            left, bottom, right, top = limits
            if left < -EPSILON or bottom < -EPSILON or right > length + EPSILON or top > width + EPSILON:
                raise ValueError("Mảnh vượt mép vải.")
        except (ValueError, OverflowError) as error:
            raise ValueError(f"Mảnh #{index}: {error}") from error

        counts[set_id][piece_id] += 1
        geometries.append(geometry)
        radii.append(radius)
        bounds.append(limits)

    expected = Counter({piece_id: piece.quantity for piece_id, piece in pieces.items()})
    for set_id, actual in counts.items():
        if actual != expected:
            mismatches = [
                f"{piece_id} có {actual[piece_id]}/{quantity}"
                for piece_id, quantity in expected.items()
                if actual[piece_id] != quantity
            ]
            raise ValueError(f"Bộ {set_id} sai số lượng: {', '.join(mismatches)}.")

    # Cây hộp bao lọc cặp ở xa. Khoảng cách hình tròn được tính từ tâm rồi trừ bán kính.
    tree = STRtree([box(*limits) for limits in bounds])
    for i, (left, bottom, right, top) in enumerate(bounds):
        neighborhood = box(left - MIN_GAP, bottom - MIN_GAP, right + MIN_GAP, top + MIN_GAP)
        for j in tree.query(neighborhood):
            if j <= i:
                continue
            gap = geometries[i].distance(geometries[j]) - radii[i] - radii[j]
            if gap < MIN_GAP:
                raise ValueError(f"Mảnh #{i + 1} và #{j + 1} chỉ cách {max(0, gap):.12g} mm.")
    return len(counts)


def validate_layout(problem, solution):
    """Trả kết quả chấm cục bộ. Đầu vào đề sai định dạng sẽ báo ValueError."""
    length, width, pieces = read_problem(problem)
    fabric_area = length * width
    try:
        count = check_placements(length, width, pieces, solution)
    except ValueError as error:
        return {"valid": False, "n": 0, "WA": fabric_area, "utilization_pct": 0.0, "error": str(error)}

    set_area = math.fsum(piece.quantity * piece.area for piece in pieces.values())
    used_area = count * set_area
    return {
        "valid": True,
        "n": count,
        "WA": fabric_area - used_area,
        "utilization_pct": 100 * used_area / fabric_area,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path, help="JSON đầu vào của đề")
    parser.add_argument("output", type=Path, help="JSON chứa placements")
    args = parser.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")

    try:
        problem = json.loads(args.input.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError) as error:
        parser.exit(2, f"Không đọc được đầu vào {args.input}: {error}\n")

    json_error = None
    try:
        solution = json.loads(args.output.read_text(encoding="utf-8-sig"))
    except (OSError, UnicodeError) as error:
        parser.exit(2, f"Không đọc được đầu ra {args.output}: {error}\n")
    except json.JSONDecodeError as error:
        solution = None
        json_error = f"JSON đầu ra lỗi ở dòng {error.lineno}, cột {error.colno}."

    try:
        result = validate_layout(problem, solution)
    except (ValueError, OverflowError) as error:
        parser.exit(2, f"Đầu vào {args.input} sai định dạng: {error}\n")
    if json_error:
        result["error"] = json_error
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if result["valid"] else 1


if __name__ == "__main__":
    sys.exit(main())
