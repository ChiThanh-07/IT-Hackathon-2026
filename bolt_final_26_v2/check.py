"""Independent final-round validation. Geometric distances are in millimetres.

The published tolerance is 0.01 mm. For a positive-area overlap we use the
thickness of its interior (erosion by half the tolerance) as a local test.
This is a documented approximation, not the organizers' checker.
"""
from collections import Counter, defaultdict
from math import isfinite
from numbers import Integral, Real

import numpy as np
import shapely as sh

EPS = 0.01
ROUNDING = 1e-8
MODES = ('fixed', 'set', 'free')


def require(ok, message):
    if not ok:
        raise ValueError(message)


def _integer(value):
    return isinstance(value, Integral) and not isinstance(value, bool)


def _id(value):
    require(_integer(value) or (isinstance(value, str) and value.strip()), 'Invalid ID')
    return value


def _limits(mode, sets, length, layers=None):
    require(mode in MODES, 'Unknown direction mode')
    for value in (sets, layers):
        require(value is None or (_integer(value) and value > 0), 'Invalid count limit')
    require(length is None or (isinstance(length, Real) and not isinstance(length, bool)
            and isfinite(length) and length > 0), 'Invalid length limit')


def _coordinates(vertices):
    a = np.asarray(vertices)
    require(a.ndim == 2 and a.shape[1] == 2 and a.shape[0] >= 3 and
            a.dtype.kind in 'fiu' and np.isfinite(a).all(), 'Invalid coordinates')
    return a.astype(float, copy=False)


def _fits(offsets):
    # Fit one translation to all vertices. For borderline submissions a
    # centroid can fail even when a common translation exists.
    span = np.ptp(offsets, axis=0)
    if span.max() > 2 * EPS + ROUNDING:
        return False
    if span.max() <= EPS * 0.7:
        return True
    return sh.minimum_bounding_radius(sh.multipoints(offsets)) <= EPS + ROUNDING


def _no_overlap(coords):
    # Build all rings and query candidate collisions in bulk.
    idx = np.repeat(np.arange(len(coords)), [len(a) for a in coords])
    shapes = sh.polygons(sh.linearrings(np.concatenate(coords), indices=idx))
    require(sh.is_valid(shapes).all() and (sh.area(shapes) > 0).all(), 'Invalid polygon')
    i, j = sh.STRtree(shapes).query(shapes, predicate='intersects')
    mask = i < j
    if not mask.any():
        return
    i, j = i[mask], j[mask]
    overlap = sh.intersection(shapes[i], shapes[j])
    interior = sh.area(overlap) > 1e-10
    if not interior.any():
        return
    positive = overlap[interior]
    # Coincident/contained pieces must not pass even for extremely thin parts.
    contained = sh.covers(shapes[i[interior]], shapes[j[interior]]) | sh.covers(
        shapes[j[interior]], shapes[i[interior]])
    require(not contained.any() and sh.is_empty(
        sh.buffer(positive, -(EPS / 2 + ROUNDING))).all(), 'Overlapping pieces')


class MarkerChecker:
    """Cache input geometries for repeated checks of a fixed order."""

    def __init__(self, data):
        self.width = data['W']
        require(isinstance(self.width, Real) and not isinstance(self.width, bool)
                and isfinite(self.width) and self.width > 0, 'Invalid W')
        order = data['order']
        require(order and all(s in ('S','M','L','XL') and _integer(n) and n >= 0
                              for s, n in order.items()), 'Invalid order')
        self.order = {s: n for s, n in order.items() if n}
        self.sizes = tuple(self.order)
        self.expected = defaultdict(Counter)
        self.templates = {}
        self.area = Counter()
        for p in data['pieces']:
            size, pid, quantity = p['size'], _id(p['id']), p['quantity']
            key = size, pid
            require(key not in self.templates and _integer(quantity) and quantity > 0,
                    'Invalid quantity or duplicate piece')
            verts = _coordinates(p['vertices'])
            poly = sh.Polygon(verts)
            require(poly.is_valid and poly.area > 0, 'Invalid input polygon')
            self.templates[key] = verts
            self.expected[size][pid] = quantity
            self.area[size] += quantity * poly.area
        require(self.order and self.order.keys() <= self.expected.keys(), 'Missing size templates')

    def _marker(self, placements, mode, sets, length):
        sizes, directions = {}, {}
        counts = defaultdict(Counter)
        coords = []
        for p in placements:
            sid, s, pid = _id(p['set_id']), p['size'], _id(p['piece_id'])
            require(s in self.order and (s, pid) in self.templates, 'Unknown size or piece')
            require(sizes.setdefault(sid, s) == s, 'Mixed sizes in a set')
            counts[sid][pid] += 1
            a, b = self.templates[s, pid], _coordinates(p['vertices'])
            require(a.shape == b.shape, 'Wrong number of vertices')
            bits = 1 if _fits(b - a) else 0
            if mode != 'fixed' and (not bits or np.max(np.ptp(a, axis=0)) <= 2*EPS):
                if _fits(b + a):
                    bits |= 2
            require(bits, 'Invalid transformation, vertex order or rotation')
            if mode == 'set':
                directions[sid] = directions.get(sid, 3) & bits
                require(directions[sid], 'Mixed angles in one set')
            coords.append(b)
        require(coords, 'Empty marker')
        require(sets is None or len(sizes) <= sets, 'Set limit exceeded')
        for sid, s in sizes.items():
            require(counts[sid] == self.expected[s], f'Incomplete or excess pieces in set {sid}')
        merged = np.concatenate(coords)
        L = float(merged[:, 0].max())
        require(L > 0 and merged.min() >= -EPS - ROUNDING and
                merged[:, 1].max() <= self.width + EPS + ROUNDING and
                (length is None or L <= length + EPS + ROUNDING), 'Sheet or length limit exceeded')
        _no_overlap(coords)
        return L, Counter(sizes.values())

    def validate_marker(self, placements, ratio, mode, sets=None, length=None):
        """Check a single layout before optimizing layer counts. Return max x in mm."""
        _limits(mode, sets, length)
        require(len(ratio) == len(self.sizes) and all(_integer(v) and v >= 0 for v in ratio),
                'Invalid ratio')
        try:
            require(len({p.get('marker_id') for p in placements}) == 1, 'Expected one marker')
            L, frequencies = self._marker(placements, mode, sets, length)
            require(tuple(frequencies[s] for s in self.sizes) == tuple(ratio), 'Ratio mismatch')
            return L
        except (KeyError, TypeError, AttributeError, sh.errors.GEOSException) as exc:
            raise ValueError(f'Malformed marker: {exc}') from exc

    def _plan(self, solution, mode, layers, sets, length):
        _limits(mode, sets, length, layers)
        groups = defaultdict(list)
        for p in solution['placements']:
            groups[_id(p['marker_id'])].append(p)
        made, used = Counter(), Counter()
        fabric = area = 0.
        metrics = []
        for marker in solution['markers']:
            mid = _id(marker['marker_id'])
            require(mid in groups, 'Duplicate or empty marker')
            spreads = marker['spreads']
            require(isinstance(spreads, list) and spreads and all(
                _integer(n) and n > 0 and (layers is None or n <= layers) for n in spreads),
                'Invalid layer count')
            k = sum(spreads)
            L, ratio = self._marker(groups.pop(mid), mode, sets, length)
            A = sum(self.area[s] * n for s, n in ratio.items())
            for s, n in ratio.items():
                made[s] += n * k
                used[s] += L * k * self.area[s] * n / A
            area += A * k
            fabric += L * k
            metrics.append(dict(marker_id=mid, ratio=dict(ratio), layers=k, spreads=spreads,
                                length_m=L / 1000, efficiency_pct=100 * A / (L * self.width)))
        require(not groups and metrics, 'Unknown marker or empty output')
        require(made == self.order, f'Order mismatch: {dict(made)} vs {self.order}')
        require(isfinite(fabric) and fabric > 0, 'Invalid length')
        return dict(valid=True, order=dict(made), markers=metrics, marker_count=len(metrics),
                    spread_count=sum(len(m['spreads']) for m in metrics), fabric_m=fabric/1000,
                    efficiency_pct=100 * area/(fabric * self.width),
                    waste_m=max(0., fabric - area/self.width)/1000,
                    average_m=fabric/(1000*sum(made.values())),
                    per_size_m={s: used[s]/(1000*n) for s, n in made.items()})


def validate_marker(data, placements, ratio, mode, sets=None, length=None):
    return MarkerChecker(data).validate_marker(placements, ratio, mode, sets, length)


def check(data, solution, mode, layers=None, sets=None, length=None):
    """Recompute metrics from the ordered input polygons and submitted coordinates."""
    try:
        return MarkerChecker(data)._plan(solution, mode, layers, sets, length)
    except (KeyError, TypeError, AttributeError, sh.errors.GEOSException) as exc:
        raise ValueError(f'Malformed cutting plan: {exc}') from exc


if __name__ == '__main__':
    import argparse
    import json
    parser = argparse.ArgumentParser()
    parser.add_argument('input')
    parser.add_argument('output')
    parser.add_argument('--mode', choices=MODES, required=True)
    parser.add_argument('--layers', type=int)
    parser.add_argument('--sets', type=int)
    parser.add_argument('--length', type=float)
    args = vars(parser.parse_args())
    def read(key):
        with open(args.pop(key), encoding='utf-8-sig') as f:
            return json.load(f)
    print(json.dumps(check(read('input'), read('output'), **args), indent=2))
