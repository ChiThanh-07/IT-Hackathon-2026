"""Bounded cavity refill: retain large hosts and repack their smaller guests.

No relaxation of geometry or quotas. Circles use exact center distances for
acceptance; their conservative polygon proxies only generate free-space seeds.
"""
import math
import random
import time
from collections import Counter

from shapely import affinity
from shapely.geometry import Point, Polygon, box
from shapely.ops import unary_union
from shapely.strtree import STRtree

GAP = 1.0002


class _Clock(Exception):
    pass


def search(data, doc, n, deadline, seed, api, log):
    start = time.perf_counter()
    rng = random.Random(seed)
    pieces = {p['id']: p for p in data['pieces']}
    L, W = float(data['L']), float(data['W'])
    sheet = box(0, 0, L, W)
    target = n + 1
    log.update(method='cavity_refill', attempts=0, inserted=0, target=target)

    def tick():
        if time.perf_counter() >= deadline - .025:
            raise _Clock()

    def geom(pl):
        p = pieces[pl['piece_id']]
        return ((Point(pl['center']), float(p['radius'])) if 'radius' in p
                else (Polygon(pl['vertices']), 0.0))

    def proxy(g, r):
        # Circumscribed circle proxy; exact radius is used by fits().
        return g.buffer(r / math.cos(math.pi / 128), quad_segs=32) if r else g

    shapes = {k: ((Point(0, 0), float(p['radius'])) if 'radius' in p
                  else (Polygon(p['vertices']), 0.0)) for k, p in pieces.items()}
    area = {k: (math.pi*r*r if r else g.area) for k, (g, r) in shapes.items()}
    if sum(area[k]*int(p['quantity']) for k, p in pieces.items()) * target > L*W:
        log['skip'] = 'area_bound'
        return None
    original = doc.get('placements', [])
    # Removing complete size classes preserves hosts and exposes their cavities.
    order = sorted(pieces, key=area.get)
    removals = [set()] + [set(order[:j]) for j in range(1, min(len(order), 4))]
    best_inserted = 0
    try:
        for removed in removals:
            tick()
            placed = [dict(p) for p in original if p['piece_id'] not in removed]
            counts = Counter(p['piece_id'] for p in placed)
            if any(counts[k] > target*int(p['quantity']) for k, p in pieces.items()):
                return None
            todo = [k for k, p in pieces.items()
                    for _ in range(target*int(p['quantity'])-counts[k])]
            todo.sort(key=lambda k: -area[k])
            log['attempts'] += 1
            objects = [geom(p) for p in placed]
            proxies = [proxy(*o) for o in objects]
            inserted = 0
            for pid in todo:
                tick()
                tree = STRtree(proxies) if proxies else None
                free = sheet.difference(unary_union([p.buffer(GAP+.00001, join_style=2)
                                                     for p in proxies]))
                tick()
                regions = list(free.geoms) if hasattr(free, 'geoms') else [free]
                regions = sorted((p for p in regions if p.area > 0), key=lambda p: p.area)
                # Include interior/cavity points, not just sheet frontier contacts.
                seeds = []
                for region in regions:
                    c = region.representative_point()
                    seeds.append((c.x, c.y))
                    c = region.centroid
                    seeds.append((c.x, c.y))
                    rings = [region.exterior] + list(region.interiors) if isinstance(region, Polygon) else []
                    for ring in rings:
                        coords = list(ring.coords)[:-1]
                        stride = max(1, len(coords)//90)
                        seeds.extend(coords[::stride])
                # Limit combinatorics while keeping deterministic cavity priorities.
                if len(seeds) > 500:
                    seeds = seeds[:180] + rng.sample(seeds[180:], 320)
                base, radius = shapes[pid]
                angles = [0., 90., 180., 270.]
                if not radius:
                    vertices = pieces[pid]['vertices']
                    for a, b in zip(vertices, vertices[1:]+vertices[:1]):
                        angle = -math.degrees(math.atan2(b[1]-a[1], b[0]-a[0])) % 360
                        if all(abs((angle-x+180)%360-180) > .01 for x in angles):
                            angles.extend([angle, (angle+180)%360])
                        if len(angles) >= 12:
                            break
                found = None
                for angle in angles[:12] if not radius else [0.]:
                    tick()
                    g = affinity.rotate(base, angle, origin=(0, 0)) if not radius else base
                    x, y, X, Y = g.bounds
                    anchors = [(x-radius, y-radius), (X+radius, y-radius),
                               (x-radius, Y+radius), (X+radius, Y+radius),
                               ((x+X)/2, (y+Y)/2)]
                    for sx, sy in seeds:
                        tick()
                        for ax, ay in anchors:
                            dx, dy = sx-ax, sy-ay
                            if x+dx-radius < -1e-9 or y+dy-radius < -1e-9 or X+dx+radius > L+1e-9 or Y+dy+radius > W+1e-9:
                                continue
                            moved = affinity.translate(g, dx, dy)
                            query = box(x+dx-radius-GAP, y+dy-radius-GAP,
                                        X+dx+radius+GAP, Y+dy+radius+GAP)
                            nearby = tree.query(query) if tree is not None else []
                            if any(moved.distance(objects[int(j)][0]) < radius+objects[int(j)][1]+GAP-1e-10 for j in nearby):
                                continue
                            found = (moved, radius)
                            break
                        if found:
                            break
                    if found:
                        break
                if not found:
                    break
                g, r = found
                record = {'piece_id': pid, 'set_id': 0}
                if r:
                    record['center'] = [g.x, g.y]
                else:
                    record['vertices'] = [list(v) for v in list(g.exterior.coords)[:-1]]
                placed.append(record)
                objects.append(found)
                proxies.append(proxy(*found))
                inserted += 1
                best_inserted = max(best_inserted, inserted)
            else:
                # Relabel all guests into exact complete kits, including duplicates.
                counts = Counter()
                for p in placed:
                    k = p['piece_id']
                    p['set_id'] = counts[k] // int(pieces[k]['quantity'])
                    counts[k] += 1
                log.update(inserted=inserted, success=True, seconds=time.perf_counter()-start)
                return {'placements': placed}
    except _Clock:
        log['timeout'] = True
    log.update(inserted=best_inserted, seconds=time.perf_counter()-start)
    return None
