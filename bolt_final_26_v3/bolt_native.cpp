// CPU-native C++17 + OpenMP Strip-Compression & Ruin-and-Recreate LNS Engine
// Exact polygon geometry (segment-segment + point-in-polygon + affine x/y push)
// Strictly legal 0/180 deg transforms preserving exact vertex order (never reflects).

#include <algorithm>
#include <atomic>
#include <chrono>
#include <cmath>
#include <cstdint>
#include <cstring>
#include <numeric>
#include <random>
#include <vector>

#ifdef _OPENMP
#include <omp.h>
#endif

namespace {

constexpr double PAD = 0.0025;          // Strict safety clearance for all LNS placements (mm)
constexpr double PAD_SQ = PAD * PAD;
constexpr double TIGHT_MARGIN = 1e-4;   // Continuous 2D compaction clearance (mm)
constexpr double INF_D = 1e100;
constexpr int SCAN_BANDS = 128;         // Horizontal scanline sieve bands
constexpr int PIECE_BINS = 48;          // Vertical bins for conservative piece core profile

struct Edge {
    double ax, ay, bx, by;
    double minx, maxx, miny, maxy;
};

struct HEdge {
    double x0, y0, y1, slope;
    double minx, maxx;
};

struct VEdge {
    double y0, x0, x1, slope;
};

struct Span {
    double l, r;
};

struct NormPoly {
    int n = 0;
    double w = 0.0, h = 0.0, area = 0.0;
    double orig_minx = 0.0, orig_miny = 0.0;
    std::vector<double> vx, vy;   // Normalized vertices in [0, w] x [0, h], exact original order
    std::vector<Edge> edges;      // Non-degenerate edges sorted by miny
    std::vector<HEdge> hedges;    // Non-horizontal edges sorted by y0
    std::vector<VEdge> vedges;    // Non-vertical edges sorted by x0
    // Conservative inner scanline profile for fast sieve
    int nb = 0;
    double inv_dh = 0.0;
    std::vector<double> pl, pr;
};

struct PlacedPiece {
    int id = 0;
    int flip = 0;
    double x = 0.0, y = 0.0;
    double x1 = 0.0, y1 = 0.0;
    uint64_t ymask = 0;
};

struct WorkPoly {
    double* v;
    int n;
    double x0, x1, y0, y1;
};

static inline uint64_t compute_ymask(double y0, double y1, double inv_band64) {
    int b0 = static_cast<int>(std::floor((y0 - PAD) * inv_band64));
    int b1 = static_cast<int>(std::floor((y1 + PAD) * inv_band64));
    if (b0 < 0) b0 = 0;
    if (b1 > 63) b1 = 63;
    if (b0 > b1) return 0ULL;
    uint64_t hi = (b1 == 63) ? ~0ULL : ((1ULL << (b1 + 1)) - 1ULL);
    uint64_t lo = (b0 == 0) ? 0ULL : ((1ULL << b0) - 1ULL);
    return hi ^ lo;
}

static inline void poly_scanline_spans(const NormPoly& p, double y_local, double x_off,
                                       std::vector<double>& xs_buf, std::vector<Span>& out) {
    xs_buf.clear();
    for (const auto& e : p.hedges) {
        if (e.y0 > y_local) break;
        if (y_local < e.y1) {
            xs_buf.push_back(e.x0 + (y_local - e.y0) * e.slope);
        }
    }
    int m = static_cast<int>(xs_buf.size());
    if (m < 2) return;
    std::sort(xs_buf.begin(), xs_buf.end());
    for (int i = 0; i + 1 < m; i += 2) {
        double a = xs_buf[i] + x_off;
        double b = xs_buf[i + 1] + x_off;
        if (b > a + 1e-6) {
            out.push_back({a, b});
        }
    }
}

static NormPoly build_norm_poly(const double* pts, int n, int flip) {
    NormPoly np;
    np.n = n;
    np.vx.resize(n);
    np.vy.resize(n);
    double s = flip ? -1.0 : 1.0;
    double minx = INF_D, miny = INF_D, maxx = -INF_D, maxy = -INF_D;
    for (int i = 0; i < n; ++i) {
        double x = s * pts[2 * i];
        double y = s * pts[2 * i + 1];
        if (x < minx) minx = x;
        if (x > maxx) maxx = x;
        if (y < miny) miny = y;
        if (y > maxy) maxy = y;
    }
    np.orig_minx = minx;
    np.orig_miny = miny;
    np.w = maxx - minx;
    np.h = maxy - miny;

    double area2 = 0.0;
    for (int i = 0; i < n; ++i) {
        np.vx[i] = s * pts[2 * i] - minx;
        np.vy[i] = s * pts[2 * i + 1] - miny;
    }
    np.edges.reserve(n);
    np.hedges.reserve(n);
    np.vedges.reserve(n);
    for (int i = 0; i < n; ++i) {
        int j = (i + 1 == n) ? 0 : (i + 1);
        double ax = np.vx[i], ay = np.vy[i];
        double bx = np.vx[j], by = np.vy[j];
        area2 += ax * by - ay * bx;
        double dx = bx - ax, dy = by - ay;
        if (dx * dx + dy * dy <= 1e-22) continue;

        Edge e;
        e.ax = ax; e.ay = ay; e.bx = bx; e.by = by;
        e.minx = (ax < bx) ? ax : bx;
        e.maxx = (ax > bx) ? ax : bx;
        e.miny = (ay < by) ? ay : by;
        e.maxy = (ay > by) ? ay : by;
        np.edges.push_back(e);

        if (std::fabs(dy) > 1e-12) {
            HEdge h;
            if (ay < by) {
                h.x0 = ax; h.y0 = ay; h.y1 = by; h.slope = (bx - ax) / (by - ay);
            } else {
                h.x0 = bx; h.y0 = by; h.y1 = ay; h.slope = (ax - bx) / (ay - by);
            }
            h.minx = e.minx; h.maxx = e.maxx;
            np.hedges.push_back(h);
        }
        if (std::fabs(dx) > 1e-12) {
            VEdge v;
            if (ax < bx) {
                v.y0 = ay; v.x0 = ax; v.x1 = bx; v.slope = (by - ay) / (bx - ax);
            } else {
                v.y0 = by; v.x0 = bx; v.x1 = ax; v.slope = (ay - by) / (ax - bx);
            }
            np.vedges.push_back(v);
        }
    }
    np.area = 0.5 * std::fabs(area2);
    std::sort(np.edges.begin(), np.edges.end(),
              [](const Edge& a, const Edge& b) { return a.miny < b.miny; });
    std::sort(np.hedges.begin(), np.hedges.end(),
              [](const HEdge& a, const HEdge& b) { return a.y0 < b.y0; });
    std::sort(np.vedges.begin(), np.vedges.end(),
              [](const VEdge& a, const VEdge& b) { return a.x0 < b.x0; });

    int nb = std::min(PIECE_BINS, std::max(4, static_cast<int>(np.h / 4.0)));
    np.nb = nb;
    double dh = (np.h > 1e-9) ? (np.h / nb) : 0.0;
    np.inv_dh = (dh > 1e-12) ? (1.0 / dh) : 0.0;
    np.pl.assign(nb, INF_D);
    np.pr.assign(nb, -INF_D);
    if (dh > 1e-9) {
        std::vector<double> xs_buf;
        std::vector<Span> s0, s1, s2;
        const double fracs[3] = {0.05, 0.50, 0.95};
        for (int b = 0; b < nb; ++b) {
            s0.clear(); s1.clear(); s2.clear();
            poly_scanline_spans(np, (b + fracs[0]) * dh, 0.0, xs_buf, s0);
            poly_scanline_spans(np, (b + fracs[1]) * dh, 0.0, xs_buf, s1);
            poly_scanline_spans(np, (b + fracs[2]) * dh, 0.0, xs_buf, s2);
            if (s0.empty() || s1.empty() || s2.empty()) continue;
            auto widest = [](const std::vector<Span>& sv) {
                Span best = sv[0];
                for (size_t k = 1; k < sv.size(); ++k) {
                    if (sv[k].r - sv[k].l > best.r - best.l) best = sv[k];
                }
                return best;
            };
            Span a0 = widest(s0), a1 = widest(s1), a2 = widest(s2);
            double il = std::max({a0.l, a1.l, a2.l});
            double ir = std::min({a0.r, a1.r, a2.r});
            if (ir > il + 0.5) {
                np.pl[b] = il;
                np.pr[b] = ir;
            }
        }
    }
    return np;
}

// ============================================================================
// Exact Segment-Segment Distance / Intersection + Point-in-Polygon
// ============================================================================

static inline double pt_seg_dist2(double px, double py,
                                  double ax, double ay, double bx, double by) {
    double abx = bx - ax, aby = by - ay;
    double apx = px - ax, apy = py - ay;
    double len2 = abx * abx + aby * aby;
    if (len2 <= 1e-22) return apx * apx + apy * apy;
    double t = (apx * abx + apy * aby) / len2;
    if (t < 0.0) t = 0.0;
    else if (t > 1.0) t = 1.0;
    double dx = apx - t * abx;
    double dy = apy - t * aby;
    return dx * dx + dy * dy;
}

static inline bool seg_seg_intersect_or_close(
    double ax, double ay, double bx, double by,
    double cx, double cy, double dx, double dy,
    double tol_sq)
{
    double abx = bx - ax, aby = by - ay;
    double cdx = dx - cx, cdy = dy - cy;
    double o1 = abx * (cy - ay) - aby * (cx - ax);
    double o2 = abx * (dy - ay) - aby * (dx - ax);
    double o3 = cdx * (ay - cy) - cdy * (ax - cx);
    double o4 = cdx * (by - cy) - cdy * (bx - cx);
    if (((o1 > 0.0 && o2 < 0.0) || (o1 < 0.0 && o2 > 0.0)) &&
        ((o3 > 0.0 && o4 < 0.0) || (o3 < 0.0 && o4 > 0.0))) {
        return true;
    }
    if (pt_seg_dist2(ax, ay, cx, cy, dx, dy) < tol_sq) return true;
    if (pt_seg_dist2(bx, by, cx, cy, dx, dy) < tol_sq) return true;
    if (pt_seg_dist2(cx, cy, ax, ay, bx, by) < tol_sq) return true;
    if (pt_seg_dist2(dx, dy, ax, ay, bx, by) < tol_sq) return true;
    return false;
}

static inline bool point_in_norm_poly(double px, double py, const NormPoly& q) {
    if (px < 0.0 || px > q.w || py < 0.0 || py > q.h) return false;
    bool inside = false;
    for (const auto& e : q.hedges) {
        if (e.y0 > py) break;
        if (py < e.y1) {
            double x_int = e.x0 + (py - e.y0) * e.slope;
            if (x_int > px) inside = !inside;
        }
    }
    return inside;
}

static bool polys_overlap(const NormPoly& P, double px, double py,
                          const NormPoly& Q, double qx, double qy,
                          double pad, double pad_sq) {
    if (px + P.w + pad <= qx || qx + Q.w + pad <= px ||
        py + P.h + pad <= qy || qy + Q.h + pad <= py) {
        return false;
    }
    const double dx = px - qx;
    const double dy = py - qy;
    const double p_minx = dx - pad, p_maxx = dx + P.w + pad;
    const double p_miny = dy - pad, p_maxy = dy + P.h + pad;

    const auto& qe = Q.edges;
    const auto& pe = P.edges;
    const int nq = static_cast<int>(qe.size());
    const int np = static_cast<int>(pe.size());

    for (int j = 0; j < nq; ++j) {
        const Edge& eq = qe[j];
        if (eq.miny > p_maxy) break;
        if (eq.maxy < p_miny || eq.maxx < p_minx || eq.minx > p_maxx) continue;
        const double q_lo_y = eq.miny - pad - dy;
        const double q_hi_y = eq.maxy + pad - dy;
        const double q_lo_x = eq.minx - pad - dx;
        const double q_hi_x = eq.maxx + pad - dx;
        for (int i = 0; i < np; ++i) {
            const Edge& ep = pe[i];
            if (ep.miny > q_hi_y) break;
            if (ep.maxy < q_lo_y || ep.maxx < q_lo_x || ep.minx > q_hi_x) continue;
            if (seg_seg_intersect_or_close(
                    ep.ax + dx, ep.ay + dy, ep.bx + dx, ep.by + dy,
                    eq.ax, eq.ay, eq.bx, eq.by, pad_sq)) {
                return true;
            }
        }
    }

    if (dx >= 0.0 && dx + P.w <= Q.w && dy >= 0.0 && dy + P.h <= Q.h) {
        if (point_in_norm_poly(P.vx[0] + dx, P.vy[0] + dy, Q)) return true;
    }
    if (dx <= 0.0 && dx + P.w >= Q.w && dy <= 0.0 && dy + P.h >= Q.h) {
        if (point_in_norm_poly(Q.vx[0] - dx, Q.vy[0] - dy, P)) return true;
    }
    return false;
}

static inline double exact_x_push(const NormPoly& Q, double qx, double qy,
                                  const NormPoly& P, double py) {
    const double dy = py - qy;
    const double p_maxy = dy + P.h;
    double best = -INF_D;
    const auto& qh = Q.hedges;
    const auto& ph = P.hedges;
    const int nq = static_cast<int>(qh.size());
    const int np = static_cast<int>(ph.size());
    for (int i = 0; i < nq; ++i) {
        const HEdge& eq = qh[i];
        if (eq.y0 >= p_maxy) break;
        if (eq.y1 <= dy) continue;
        for (int j = 0; j < np; ++j) {
            const HEdge& ep = ph[j];
            double uy0 = ep.y0 + dy;
            if (uy0 >= eq.y1) break;
            double uy1 = ep.y1 + dy;
            if (uy1 <= eq.y0) continue;
            double lo = (eq.y0 > uy0) ? eq.y0 : uy0;
            double hi = (eq.y1 < uy1) ? eq.y1 : uy1;
            if (hi <= lo + 1e-12) continue;
            double y = (eq.slope > ep.slope) ? hi : lo;
            double d = (qx + eq.x0) - ep.x0 + eq.slope * (y - eq.y0) - ep.slope * (y - uy0);
            if (d > best) best = d;
        }
    }
    return best;
}

// ============================================================================
// Exact 6-Pass Continuous 2D Compaction
// ============================================================================

static inline double needed_x_wp(const WorkPoly& a, const WorkPoly& b) {
    double d = -INF_D;
    for (int i = 0; i < a.n; ++i) {
        const double* p = a.v + 2 * i;
        const double* q = a.v + 2 * ((i + 1 == a.n) ? 0 : (i + 1));
        if (p[1] > q[1]) std::swap(p, q);
        if (q[1] <= b.y0 || p[1] >= b.y1 || q[1] - p[1] <= 1e-12) continue;
        double slopeA = (q[0] - p[0]) / (q[1] - p[1]);
        for (int j = 0; j < b.n; ++j) {
            const double* u = b.v + 2 * j;
            const double* v = b.v + 2 * ((j + 1 == b.n) ? 0 : (j + 1));
            if (u[1] > v[1]) std::swap(u, v);
            if (v[1] - u[1] <= 1e-12) continue;
            double lo = (p[1] > u[1]) ? p[1] : u[1];
            double hi = (q[1] < v[1]) ? q[1] : v[1];
            if (hi <= lo) continue;
            double slopeB = (v[0] - u[0]) / (v[1] - u[1]);
            double y = (slopeA > slopeB) ? hi : lo;
            double val = p[0] - u[0] + slopeA * (y - p[1]) - slopeB * (y - u[1]);
            if (val > d) d = val;
        }
    }
    return d;
}

static inline double needed_y_wp(const WorkPoly& a, const WorkPoly& b) {
    double d = -INF_D;
    for (int i = 0; i < a.n; ++i) {
        const double* p = a.v + 2 * i;
        const double* q = a.v + 2 * ((i + 1 == a.n) ? 0 : (i + 1));
        if (p[0] > q[0]) std::swap(p, q);
        if (q[0] <= b.x0 || p[0] >= b.x1 || q[0] - p[0] <= 1e-12) continue;
        double slopeA = (q[1] - p[1]) / (q[0] - p[0]);
        for (int j = 0; j < b.n; ++j) {
            const double* u = b.v + 2 * j;
            const double* v = b.v + 2 * ((j + 1 == b.n) ? 0 : (j + 1));
            if (u[0] > v[0]) std::swap(u, v);
            if (v[0] - u[0] <= 1e-12) continue;
            double lo = (p[0] > u[0]) ? p[0] : u[0];
            double hi = (q[0] < v[0]) ? q[0] : v[0];
            if (hi <= lo) continue;
            double slopeB = (v[1] - u[1]) / (v[0] - u[0]);
            double x = (slopeA > slopeB) ? hi : lo;
            double val = p[1] - u[1] + slopeA * (x - p[0]) - slopeB * (x - u[0]);
            if (val > d) d = val;
        }
    }
    return d;
}

static inline double needed_x_np(const NormPoly& a, double ax, double ay,
                                 const NormPoly& b, double bx, double by) {
    const double dy = by - ay;
    const double b_maxy = dy + b.h;
    double d = -INF_D;
    const auto& ah = a.hedges;
    const auto& bh = b.hedges;
    const int na = static_cast<int>(ah.size());
    const int nb = static_cast<int>(bh.size());
    for (int i = 0; i < na; ++i) {
        const HEdge& ea = ah[i];
        if (ea.y0 >= b_maxy) break;
        if (ea.y1 <= dy) continue;
        for (int j = 0; j < nb; ++j) {
            const HEdge& eb = bh[j];
            double uy0 = eb.y0 + dy;
            if (uy0 >= ea.y1) break;
            double uy1 = eb.y1 + dy;
            if (uy1 <= ea.y0) continue;
            double lo = (ea.y0 > uy0) ? ea.y0 : uy0;
            double hi = (ea.y1 < uy1) ? ea.y1 : uy1;
            if (hi <= lo) continue;
            double y = (ea.slope > eb.slope) ? hi : lo;
            double val = (ax + ea.x0) - (bx + eb.x0)
                         + ea.slope * (y - ea.y0) - eb.slope * (y - uy0);
            if (val > d) d = val;
        }
    }
    return d;
}

static inline double needed_y_np(const NormPoly& a, double ax, double ay,
                                 const NormPoly& b, double bx, double by) {
    const double dx = bx - ax;
    const double b_maxx = dx + b.w;
    double d = -INF_D;
    const auto& av = a.vedges;
    const auto& bv = b.vedges;
    const int na = static_cast<int>(av.size());
    const int nb = static_cast<int>(bv.size());
    for (int i = 0; i < na; ++i) {
        const VEdge& ea = av[i];
        if (ea.x0 >= b_maxx) break;
        if (ea.x1 <= dx) continue;
        for (int j = 0; j < nb; ++j) {
            const VEdge& eb = bv[j];
            double ux0 = eb.x0 + dx;
            if (ux0 >= ea.x1) break;
            double ux1 = eb.x1 + dx;
            if (ux1 <= ea.x0) continue;
            double lo = (ea.x0 > ux0) ? ea.x0 : ux0;
            double hi = (ea.x1 < ux1) ? ea.x1 : ux1;
            if (hi <= lo) continue;
            double x = (ea.slope > eb.slope) ? hi : lo;
            double val = (ay + ea.y0) - (by + eb.y0)
                         + ea.slope * (x - ea.x0) - eb.slope * (x - ux0);
            if (val > d) d = val;
        }
    }
    return d;
}

static void compact_2d_poses(const std::vector<NormPoly>& polys, double W,
                             std::vector<PlacedPiece>& pieces,
                             std::vector<int>& order,
                             double inv_band64,
                             bool fast_mode = false,
                             bool up_first = false,
                             double margin = TIGHT_MARGIN) {
    const int n = static_cast<int>(pieces.size());
    if (n <= 0) return;
    order.resize(n);
    std::iota(order.begin(), order.end(), 0);

    auto slide_x = [&]() {
        std::stable_sort(order.begin(), order.end(),
                         [&](int i, int j) { return pieces[i].x < pieces[j].x; });
        for (int i : order) {
            auto& b = pieces[i];
            double dx = std::min(0.0, -b.x);
            if (dx >= -1e-12) continue;
            const auto& pb = polys[2 * b.id + b.flip];
            for (int j = 0; j < n; ++j) {
                if (i == j) continue;
                const auto& a = pieces[j];
                if (a.y1 <= b.y || a.y >= b.y1 || a.x1 <= b.x + dx || a.x >= b.x1) continue;
                const auto& pa = polys[2 * a.id + a.flip];
                double gap = needed_x_np(pa, a.x, a.y, pb, b.x, b.y);
                if (gap <= 1e-8) {
                    if (gap > -1e50) dx = std::max(dx, gap + margin);
                } else if (needed_x_np(pb, b.x, b.y, pa, a.x, a.y) > 1e-8) {
                    dx = 0.0;
                    break;
                }
                if (dx >= -1e-12) { dx = 0.0; break; }
            }
            dx = std::min(0.0, dx);
            if (dx < -1e-12) {
                b.x += dx;
                b.x1 += dx;
            }
        }
    };

    auto slide_y_down = [&]() {
        std::stable_sort(order.begin(), order.end(),
                         [&](int i, int j) { return pieces[i].y < pieces[j].y; });
        for (int i : order) {
            auto& b = pieces[i];
            double dy = std::min(0.0, -b.y);
            if (dy >= -1e-12) continue;
            const auto& pb = polys[2 * b.id + b.flip];
            for (int j = 0; j < n; ++j) {
                if (i == j) continue;
                const auto& a = pieces[j];
                if (a.x1 <= b.x || a.x >= b.x1 || a.y1 <= b.y + dy || a.y >= b.y1) continue;
                const auto& pa = polys[2 * a.id + a.flip];
                double gap = needed_y_np(pa, a.x, a.y, pb, b.x, b.y);
                if (gap <= 1e-8) {
                    if (gap > -1e50) dy = std::max(dy, gap + margin);
                } else if (needed_y_np(pb, b.x, b.y, pa, a.x, a.y) > 1e-8) {
                    dy = 0.0;
                    break;
                }
                if (dy >= -1e-12) { dy = 0.0; break; }
            }
            dy = std::min(0.0, std::max(dy, -b.y));
            if (dy < -1e-12) {
                b.y += dy;
                b.y1 += dy;
            }
        }
    };

    auto slide_y_up = [&]() {
        std::stable_sort(order.begin(), order.end(),
                         [&](int i, int j) { return pieces[i].y1 > pieces[j].y1; });
        for (int i : order) {
            auto& b = pieces[i];
            double dy = std::max(0.0, W - b.y1);
            if (dy <= 1e-12) continue;
            const auto& pb = polys[2 * b.id + b.flip];
            for (int j = 0; j < n; ++j) {
                if (i == j) continue;
                const auto& a = pieces[j];
                if (a.x1 <= b.x || a.x >= b.x1 || a.y >= b.y1 + dy || a.y1 <= b.y) continue;
                const auto& pa = polys[2 * a.id + a.flip];
                double gap = needed_y_np(pb, b.x, b.y, pa, a.x, a.y);
                if (gap <= 1e-8) {
                    if (gap > -1e50) dy = std::min(dy, -gap - margin);
                } else if (needed_y_np(pa, a.x, a.y, pb, b.x, b.y) > 1e-8) {
                    dy = 0.0;
                    break;
                }
                if (dy <= 1e-12) { dy = 0.0; break; }
            }
            dy = std::max(0.0, std::min(dy, W - b.y1));
            if (dy > 1e-12) {
                b.y += dy;
                b.y1 += dy;
            }
        }
    };

    if (fast_mode) {
        slide_x();
        if (up_first) { slide_y_up(); slide_x(); }
        else { slide_y_down(); slide_x(); }
    } else if (up_first) {
        slide_x();
        slide_y_up();   slide_x();
        slide_y_down(); slide_x();
        slide_y_up();   slide_x();
        slide_y_down(); slide_x();
        slide_x();
    } else {
        slide_x();
        slide_y_down(); slide_x();
        slide_y_up();   slide_x();
        slide_y_down(); slide_x();
        slide_y_up();   slide_x();
        slide_x();
    }

    double min_x = pieces[0].x;
    for (int i = 1; i < n; ++i) {
        if (pieces[i].x < min_x) min_x = pieces[i].x;
    }
    for (int i = 0; i < n; ++i) {
        pieces[i].x -= min_x;
        pieces[i].x1 -= min_x;
        pieces[i].ymask = compute_ymask(pieces[i].y, pieces[i].y1, inv_band64);
    }
}

// ============================================================================
// Fast Exact Cavity & Waste-Weighted Frontier Placer
// ============================================================================

struct ScanRowEntry {
    int k;
    double pl, pr;
};

struct CoreScene {
    double W = 0.0;
    double step_y = 0.0;
    double inv_step_y = 0.0;
    double inv_band64 = 0.0;
    double ys[SCAN_BANDS];
    double front[SCAN_BANDS];
    double front_sum[SCAN_BANDS + 1];
    std::vector<Span> rows[SCAN_BANDS];
    std::vector<PlacedPiece> obs; // Kept sorted by x
    std::vector<double> xs_buf;
    std::vector<Span> tmp_spans;
    std::vector<ScanRowEntry> p_rows;

    void init(double width) {
        W = width;
        step_y = W / SCAN_BANDS;
        inv_step_y = SCAN_BANDS / W;
        inv_band64 = 64.0 / W;
        for (int k = 0; k < SCAN_BANDS; ++k) {
            ys[k] = (k + 0.5) * step_y;
            front[k] = 0.0;
            rows[k].reserve(64);
        }
        front_sum[0] = 0.0;
        obs.reserve(256);
        xs_buf.reserve(64);
        tmp_spans.reserve(32);
        p_rows.reserve(SCAN_BANDS);
    }

    void clear() {
        obs.clear();
        for (int k = 0; k < SCAN_BANDS; ++k) {
            rows[k].clear();
            front[k] = 0.0;
        }
    }

    void update_front_sum() {
        front_sum[0] = 0.0;
        for (int k = 0; k < SCAN_BANDS; ++k) {
            front_sum[k + 1] = front_sum[k] + front[k];
        }
    }

    static inline void merge_row(std::vector<Span>& r) {
        if (r.size() <= 1) return;
        std::sort(r.begin(), r.end(), [](const Span& a, const Span& b) { return a.l < b.l; });
        size_t w = 0;
        for (size_t i = 1; i < r.size(); ++i) {
            if (r[i].l <= r[w].r + 1e-9) {
                if (r[i].r > r[w].r) r[w].r = r[i].r;
            } else {
                r[++w] = r[i];
            }
        }
        r.resize(w + 1);
    }

    void add_obstacle_raw(const NormPoly& p, const PlacedPiece& pp) {
        obs.push_back(pp);
        int k0 = static_cast<int>(std::floor(pp.y * inv_step_y));
        int k1 = static_cast<int>(std::floor(pp.y1 * inv_step_y));
        if (k0 < 0) k0 = 0;
        if (k1 >= SCAN_BANDS) k1 = SCAN_BANDS - 1;
        for (int k = k0; k <= k1; ++k) {
            double y_loc = ys[k] - pp.y;
            if (y_loc <= 1e-6 || y_loc >= p.h - 1e-6) continue;
            tmp_spans.clear();
            poly_scanline_spans(p, y_loc, pp.x, xs_buf, tmp_spans);
            for (const auto& sp : tmp_spans) {
                rows[k].push_back(sp);
                if (sp.r > front[k]) front[k] = sp.r;
            }
        }
    }

    void finalize_core() {
        std::sort(obs.begin(), obs.end(),
                  [](const PlacedPiece& a, const PlacedPiece& b) { return a.x < b.x; });
        for (int k = 0; k < SCAN_BANDS; ++k) merge_row(rows[k]);
        update_front_sum();
    }

    void insert_placed(const NormPoly& p, const PlacedPiece& pp) {
        auto it = std::lower_bound(obs.begin(), obs.end(), pp.x,
                                   [](const PlacedPiece& a, double v) { return a.x < v; });
        obs.insert(it, pp);
        int k0 = static_cast<int>(std::floor(pp.y * inv_step_y));
        int k1 = static_cast<int>(std::floor(pp.y1 * inv_step_y));
        if (k0 < 0) k0 = 0;
        if (k1 >= SCAN_BANDS) k1 = SCAN_BANDS - 1;
        for (int k = k0; k <= k1; ++k) {
            double y_loc = ys[k] - pp.y;
            if (y_loc <= 1e-6 || y_loc >= p.h - 1e-6) continue;
            tmp_spans.clear();
            poly_scanline_spans(p, y_loc, pp.x, xs_buf, tmp_spans);
            if (!tmp_spans.empty()) {
                auto& r = rows[k];
                for (const auto& sp : tmp_spans) {
                    r.push_back(sp);
                    if (sp.r > front[k]) front[k] = sp.r;
                }
                merge_row(r);
            }
        }
        update_front_sum();
    }

    void build_p_rows(const NormPoly& p, double y) {
        p_rows.clear();
        if (p.nb <= 0 || p.inv_dh <= 0.0) return;
        int s0 = static_cast<int>(y * inv_step_y);
        if (s0 < 0) s0 = 0;
        while (s0 < SCAN_BANDS && ys[s0] <= y + 1e-4) ++s0;
        double y_hi = y + p.h - 1e-4;
        for (int k = s0; k < SCAN_BANDS && ys[k] < y_hi; ++k) {
            int b = static_cast<int>((ys[k] - y) * p.inv_dh);
            if (b >= 0 && b < p.nb) {
                double a = p.pl[b], c = p.pr[b];
                if (c > a) p_rows.push_back({k, a, c});
            }
        }
        if (p_rows.size() > 1) {
            std::sort(p_rows.begin(), p_rows.end(),
                      [](const ScanRowEntry& a, const ScanRowEntry& b) {
                          return (a.pr - a.pl) > (b.pr - b.pl);
                      });
        }
    }

    inline double sieve_x(double x, double x_max) const {
        const int m = static_cast<int>(p_rows.size());
        if (m == 0) return x;
        int j = 0, ok = 0;
        while (ok < m && x <= x_max) {
            const auto& pr = p_rows[j];
            const auto& r = rows[pr.k];
            if (!r.empty()) {
                double target = x + pr.pl + 1e-3;
                int lo = 0, hi = static_cast<int>(r.size());
                while (lo < hi) {
                    int mid = (lo + hi) >> 1;
                    if (r[mid].r <= target) lo = mid + 1;
                    else hi = mid;
                }
                if (lo < static_cast<int>(r.size()) && r[lo].l < x + pr.pr - 1e-3) {
                    x = r[lo].r - pr.pl;
                    ok = 0;
                    continue;
                }
            }
            ++ok;
            if (++j == m) j = 0;
        }
        return (x <= x_max) ? x : INF_D;
    }

    double scan_x_at_y(const std::vector<NormPoly>& polys, const NormPoly& P,
                       double y, double x_start, double x_max, long long& evals) {
        if (x_start > x_max) return INF_D;
        ++evals;
        build_p_rows(P, y);
        double x = sieve_x(x_start, x_max);
        if (x > x_max) return INF_D;

        const uint64_t p_ymask = compute_ymask(y, y + P.h, inv_band64);
        const double py1_pad = y + P.h + PAD;
        const double py0_pad = y - PAD;
        const int nobs = static_cast<int>(obs.size());

        for (int iter = 0; iter < 160; ++iter) {
            const double px1_pad = x + P.w + PAD;
            const double px0_pad = x - PAD;
            double x_next = x;
            bool hit = false;

            for (int idx = 0; idx < nobs; ++idx) {
                const auto& q = obs[idx];
                if (q.x >= px1_pad) break;
                if (q.x1 <= px0_pad) continue;
                if ((q.ymask & p_ymask) == 0ULL) continue;
                if (q.y1 <= py0_pad || q.y >= py1_pad) continue;

                const auto& Q = polys[2 * q.id + q.flip];
                if (polys_overlap(P, x, y, Q, q.x, q.y, PAD, PAD_SQ)) {
                    hit = true;
                    double d = exact_x_push(Q, q.x, q.y, P, y);
                    double cand = (d + PAD > x + 1e-6) ? (d + PAD) : (x + 0.5);
                    if (cand > x_next) x_next = cand;
                }
            }
            if (!hit) return x;
            if (x_next > x_max) return INF_D;
            x = sieve_x(x_next, x_max);
            if (x > x_max) return INF_D;
        }
        return INF_D;
    }

    inline double frontier_waste(double x, double y, const NormPoly& P) const {
        int k0 = static_cast<int>(std::floor(y * inv_step_y));
        int k1 = static_cast<int>(std::ceil((y + P.h) * inv_step_y));
        if (k0 < 0) k0 = 0;
        if (k1 > SCAN_BANDS) k1 = SCAN_BANDS;
        if (k1 <= k0) return 0.0;
        int cnt = k1 - k0;
        double avg_front = (front_sum[k1] - front_sum[k0]) / cnt;
        double span = (x + P.w) - avg_front;
        double fill_w = P.area / (cnt * step_y);
        double w = span - fill_w;
        return (w > 0.0) ? w : 0.0;
    }
};

static inline void dedup_ys(std::vector<double>& vals, double y_max, double min_gap, int limit) {
    size_t w = 0;
    for (double v : vals) {
        if (v >= 0.0 && v <= y_max) vals[w++] = v;
    }
    vals.resize(w);
    std::sort(vals.begin(), vals.end());
    w = 0;
    double last = -1e9;
    for (double v : vals) {
        if (v - last >= min_gap) {
            vals[w++] = v;
            last = v;
            if (static_cast<int>(w) >= limit) break;
        }
    }
    vals.resize(w);
}

struct PoseChoice {
    bool found = false;
    double x = 0.0, y = 0.0;
    int flip = 0;
};

static PoseChoice place_leftmost(
    CoreScene& scene,
    const std::vector<NormPoly>& polys,
    int piece_id,
    int allowed_mask,
    double cur_L,
    double L_cap,
    double orig_y,
    double waste_w,   // 0.0 = pure BLF; > 0 = waste-weighted skyline packing!
    double y_w,       // -0.15..+0.15 active y-bias (bottom-up / top-down / edge-hug)
    int edge_hug,     // 1 = prefer near 0 or W
    bool thorough,
    std::vector<double>& y_cands,
    long long& evals)
{
    PoseChoice best;
    double best_score = INF_D;
    double best_x = INF_D;

    const double W = scene.W;
    const auto& obs = scene.obs;
    const bool pure_blf = (waste_w <= 1e-9 && std::fabs(y_w) <= 1e-9 && edge_hug == 0);

    for (int f = 0; f < 2; ++f) {
        if (((allowed_mask >> f) & 1) == 0) continue;
        const auto& P = polys[2 * piece_id + f];
        if (P.h > W + 1e-6 || P.w > L_cap) continue;
        const double x_max = L_cap - P.w;
        if (x_max < 0.0) continue;
        const double y_max = std::max(0.0, W - P.h - 1e-5);

        auto consider = [&](double x, double y) {
            double score;
            if (pure_blf) {
                double new_L = (x + P.w > cur_L) ? (x + P.w) : cur_L;
                score = new_L * 1e4 + x;
            } else {
                double y_term = edge_hug ? (0.04 * std::min(y, y_max - y)) : (y_w * y);
                double w_term = (waste_w > 0.0) ? (waste_w * scene.frontier_waste(x, y, P)) : 0.0;
                // Reward interior cavity fits behind cur_L
                double over_L = (x + P.w > cur_L) ? (0.35 * (x + P.w - cur_L)) : 0.0;
                score = x + 0.5 * P.w + w_term + y_term + over_L;
            }
            if (!best.found || score < best_score - 1e-9) {
                best.found = true;
                best.x = x;
                best.y = y;
                best.flip = f;
                best_score = score;
                best_x = x;
            }
        };

        const double min_y_term = edge_hug ? 0.0 : ((y_w < 0.0) ? (y_w * y_max) : 0.0);
        auto scan_limit = [&]() -> double {
            if (!best.found) return x_max;
            if (pure_blf) return std::min(x_max, best_x - 1e-4);
            // Exact admissible lower bound: score = x + 0.5*P.w + waste_w*waste + y_term + over_L
            // Since waste >= 0, over_L >= 0, y_term >= min_y_term, any x >= bound cannot beat best_score!
            double bound = best_score - 0.5 * P.w - min_y_term - 1e-4;
            return std::min(x_max, bound);
        };

        // Quick probe at original y + top/bottom walls
        double seed_ys[3] = {
            std::min(y_max, std::max(0.0, orig_y)),
            0.0,
            y_max
        };
        for (int s = 0; s < 3; ++s) {
            double lim = scan_limit();
            if (lim < 0.0) break;
            double x = scene.scan_x_at_y(polys, P, seed_ys[s], 0.0, lim, evals);
            if (x <= lim) consider(x, seed_ys[s]);
        }

        // Phase 1: Uniform grid + touching ledges of obstacles.
        // In one_way (allowed_mask == 1), only 1 angle is evaluated (2x faster), so use a
        // denser vertical grid (40 levels / 80 ledges) to find razor-thin 0-deg slots.
        y_cands.clear();
        const bool one_way_fast = (allowed_mask == 1);
        const int grid_n = (y_max > 1.0) ? (thorough ? (one_way_fast ? 40 : 28) : (one_way_fast ? 28 : 20)) : 1;
        if (grid_n == 1) {
            y_cands.push_back(0.0);
        } else {
            double inv_g = y_max / (grid_n - 1);
            for (int g = 0; g < grid_n; ++g) y_cands.push_back(g * inv_g);
        }
        const double x_ledge_min = 0.45 * cur_L;
        for (const auto& q : obs) {
            if (q.x1 >= x_ledge_min) {
                y_cands.push_back(q.y1 + PAD);
                y_cands.push_back(q.y - P.h - PAD);
                if (thorough) {
                    y_cands.push_back(q.y);
                    y_cands.push_back(q.y1 - P.h);
                }
            }
        }
        dedup_ys(y_cands, y_max, std::max(1.0, W / (one_way_fast ? 360.0 : 280.0)),
                 thorough ? (one_way_fast ? 80 : 56) : (one_way_fast ? 48 : 36));
        if (y_max > 0.0 && (y_cands.empty() || y_max - y_cands.back() > 1e-5)) {
            y_cands.push_back(y_max);
        }

        for (double y : y_cands) {
            double lim = scan_limit();
            if (lim < 0.0) break;
            double x = scene.scan_x_at_y(polys, P, y, 0.0, lim, evals);
            if (x <= lim) consider(x, y);
        }

        // Phase 2: Interior cavity-ledge probe sorted left-to-right (when small/medium piece)
        if (thorough && P.h <= 0.72 * W && (!best.found || best_x > 0.12 * cur_L)) {
            for (const auto& q : obs) {
                double cur_lim = std::min(x_max, best_x - 1e-4);
                double x_lo = std::max(0.0, q.x - P.w);
                if (x_lo > cur_lim) break;
                double x_hi = std::min(cur_lim, q.x1 + 20.0);
                if (x_lo > x_hi) continue;
                double ledges[2] = {q.y1 + PAD, q.y - P.h - PAD};
                for (int li = 0; li < 2; ++li) {
                    double yt = ledges[li];
                    if (yt >= 0.0 && yt <= y_max) {
                        double x = scene.scan_x_at_y(polys, P, yt, x_lo, x_hi, evals);
                        if (x <= x_hi) {
                            consider(x, yt);
                            x_hi = std::min(x_hi, best_x - 1e-4);
                            if (x_lo > x_hi) break;
                        }
                    }
                }
            }
        }

        // Phase 3: Local y micro-refinement (±2, ±6, ±14 mm)
        if (best.found && best.flip == f && y_max > 1.0 &&
            (thorough || best_x + P.w > cur_L - 120.0)) {
            double anchor_y = best.y;
            double x_lo = std::max(0.0, best_x - std::max(P.w, 200.0));
            const double deltas[8] = {-14.0, -6.0, -2.0, -0.5, 0.5, 2.0, 6.0, 14.0};
            bool refined = false;
            for (double dy : deltas) {
                double lim = scan_limit();
                if (x_lo > lim) break;
                double yt = std::min(y_max, std::max(0.0, anchor_y + dy));
                double x = scene.scan_x_at_y(polys, P, yt, x_lo, lim, evals);
                if (x <= lim) {
                    consider(x, yt);
                    refined = true;
                }
            }
            if (refined) {
                anchor_y = best.y;
                x_lo = std::max(0.0, best_x - std::max(P.w, 100.0));
                const double fine[4] = {-3.0, -1.0, 1.0, 3.0};
                for (double dy : fine) {
                    double lim = scan_limit();
                    if (x_lo > lim) break;
                    double yt = std::min(y_max, std::max(0.0, anchor_y + dy));
                    double x = scene.scan_x_at_y(polys, P, yt, x_lo, lim, evals);
                    if (x <= lim) consider(x, yt);
                }
            }
        }
    }
    return best;
}

static inline double compute_length(const std::vector<PlacedPiece>& pieces) {
    double L = 0.0;
    for (const auto& p : pieces) {
        if (p.x1 > L) L = p.x1;
    }
    return L;
}

static inline bool seg_seg_proper_cross(
    double ax, double ay, double bx, double by,
    double cx, double cy, double dx, double dy)
{
    double abx = bx - ax, aby = by - ay;
    double cdx = dx - cx, cdy = dy - cy;
    double o1 = abx * (cy - ay) - aby * (cx - ax);
    double o2 = abx * (dy - ay) - aby * (dx - ax);
    double o3 = cdx * (ay - cy) - cdy * (ax - cx);
    double o4 = cdx * (by - cy) - cdy * (bx - cx);
    const double eps = 1e-6;
    return ((o1 > eps && o2 < -eps) || (o1 < -eps && o2 > eps)) &&
           ((o3 > eps && o4 < -eps) || (o3 < -eps && o4 > eps));
}

static bool polys_strict_overlap(const NormPoly& P, double px, double py,
                                 const NormPoly& Q, double qx, double qy) {
    if (px + P.w <= qx + 1e-4 || qx + Q.w <= px + 1e-4 ||
        py + P.h <= qy + 1e-4 || qy + Q.h <= py + 1e-4) {
        return false;
    }
    const double dx = px - qx;
    const double dy = py - qy;
    const auto& qe = Q.edges;
    const auto& pe = P.edges;
    const int nq = static_cast<int>(qe.size());
    const int np = static_cast<int>(pe.size());
    for (int j = 0; j < nq; ++j) {
        const Edge& eq = qe[j];
        if (eq.miny > dy + P.h) break;
        if (eq.maxy < dy || eq.maxx < dx || eq.minx > dx + P.w) continue;
        for (int i = 0; i < np; ++i) {
            const Edge& ep = pe[i];
            if (ep.miny + dy > eq.maxy) break;
            if (ep.maxy + dy < eq.miny || ep.maxx + dx < eq.minx || ep.minx + dx > eq.maxx) continue;
            if (seg_seg_proper_cross(ep.ax + dx, ep.ay + dy, ep.bx + dx, ep.by + dy,
                                     eq.ax, eq.ay, eq.bx, eq.by)) {
                return true;
            }
        }
    }
    if (dx > 1e-4 && dx + P.w < Q.w - 1e-4 && dy > 1e-4 && dy + P.h < Q.h - 1e-4) {
        if (point_in_norm_poly(P.vx[0] + dx, P.vy[0] + dy, Q)) return true;
    }
    if (dx < -1e-4 && dx + P.w > Q.w + 1e-4 && dy < -1e-4 && dy + P.h > Q.h + 1e-4) {
        if (point_in_norm_poly(Q.vx[0] - dx, Q.vy[0] - dy, P)) return true;
    }
    return false;
}

static bool verify_layout_basic(const std::vector<NormPoly>& polys,
                                const std::vector<PlacedPiece>& pieces,
                                const int* set_ids, int mode, double W, int num_sets) {
    const int n = static_cast<int>(pieces.size());
    std::vector<int> set_dir(num_sets, -1);
    for (int i = 0; i < n; ++i) {
        const auto& p = pieces[i];
        if (p.flip != 0 && p.flip != 1) return false;
        if (mode == 0 && p.flip != 0) return false;
        if (mode == 1) {
            int sid = set_ids[p.id];
            if (set_dir[sid] == -1) set_dir[sid] = p.flip;
            else if (set_dir[sid] != p.flip) return false;
        }
        if (p.x < -1e-4 || p.y < -1e-4 || p.y1 > W + 1e-4) return false;
    }
    for (int i = 0; i < n; ++i) {
        const auto& a = pieces[i];
        const auto& pa = polys[2 * a.id + a.flip];
        for (int j = i + 1; j < n; ++j) {
            const auto& b = pieces[j];
            if (a.x1 <= b.x + 1e-4 || b.x1 <= a.x + 1e-4 ||
                a.y1 <= b.y + 1e-4 || b.y1 <= a.y + 1e-4) continue;
            if ((a.ymask & b.ymask) == 0ULL) continue;
            const auto& pb = polys[2 * b.id + b.flip];
            if (polys_strict_overlap(pa, a.x, a.y, pb, b.x, b.y)) {
                return false;
            }
        }
    }
    return true;
}

} // namespace

// ============================================================================
// Exported C ABI
// ============================================================================

extern "C" void tighten_2d_native(int n, double W, const int* nv, const double* xy,
                                  double* out_dx, double* out_dy) {
    if (n <= 0 || !nv || !xy || !out_dx || !out_dy) return;
    int total = 0;
    for (int i = 0; i < n; ++i) total += nv[i];
    std::vector<double> buf(xy, xy + 2 * total);
    std::vector<WorkPoly> p;
    p.reserve(n);
    double* cur = buf.data();
    for (int i = 0; i < n; ++i) {
        WorkPoly b{cur, nv[i], cur[0], cur[0], cur[1], cur[1]};
        for (int j = 1; j < b.n; ++j) {
            double x = cur[2 * j], y = cur[2 * j + 1];
            if (x < b.x0) b.x0 = x;
            if (x > b.x1) b.x1 = x;
            if (y < b.y0) b.y0 = y;
            if (y > b.y1) b.y1 = y;
        }
        p.push_back(b);
        cur += 2 * nv[i];
        out_dx[i] = 0.0;
        out_dy[i] = 0.0;
    }

    std::vector<int> order(n);
    std::iota(order.begin(), order.end(), 0);

    auto shift_x = [&](int i, double dx) {
        auto& b = p[i];
        for (int k = 0; k < b.n; ++k) b.v[2 * k] += dx;
        b.x0 += dx; b.x1 += dx; out_dx[i] += dx;
    };
    auto shift_y = [&](int i, double dy) {
        auto& b = p[i];
        for (int k = 0; k < b.n; ++k) b.v[2 * k + 1] += dy;
        b.y0 += dy; b.y1 += dy; out_dy[i] += dy;
    };

    auto slide_x = [&]() {
        std::stable_sort(order.begin(), order.end(),
                         [&](int i, int j) { return p[i].x0 < p[j].x0; });
        for (int i : order) {
            auto& b = p[i];
            double dx = std::min(0.0, -b.x0);
            if (dx >= -1e-12) continue;
            for (int j = 0; j < n; ++j) {
                if (i == j) continue;
                const auto& a = p[j];
                if (a.y1 <= b.y0 || a.y0 >= b.y1 || a.x1 <= b.x0 + dx || a.x0 >= b.x1) continue;
                double gap = needed_x_wp(a, b);
                if (gap <= 1e-8) {
                    if (gap > -1e50) dx = std::max(dx, gap + TIGHT_MARGIN);
                } else if (needed_x_wp(b, a) > 1e-8) {
                    dx = 0.0;
                    break;
                }
                if (dx >= -1e-12) { dx = 0.0; break; }
            }
            dx = std::min(0.0, dx);
            if (dx < -1e-12) shift_x(i, dx);
        }
    };

    auto slide_y_down = [&]() {
        std::stable_sort(order.begin(), order.end(),
                         [&](int i, int j) { return p[i].y0 < p[j].y0; });
        for (int i : order) {
            auto& b = p[i];
            double dy = std::min(0.0, -b.y0);
            if (dy >= -1e-12) continue;
            for (int j = 0; j < n; ++j) {
                if (i == j) continue;
                const auto& a = p[j];
                if (a.x1 <= b.x0 || a.x0 >= b.x1 || a.y1 <= b.y0 + dy || a.y0 >= b.y1) continue;
                double gap = needed_y_wp(a, b);
                if (gap <= 1e-8) {
                    if (gap > -1e50) dy = std::max(dy, gap + TIGHT_MARGIN);
                } else if (needed_y_wp(b, a) > 1e-8) {
                    dy = 0.0;
                    break;
                }
                if (dy >= -1e-12) { dy = 0.0; break; }
            }
            dy = std::min(0.0, std::max(dy, -b.y0));
            if (dy < -1e-12) shift_y(i, dy);
        }
    };

    auto slide_y_up = [&]() {
        std::stable_sort(order.begin(), order.end(),
                         [&](int i, int j) { return p[i].y1 > p[j].y1; });
        for (int i : order) {
            auto& b = p[i];
            double dy = std::max(0.0, W - b.y1);
            if (dy <= 1e-12) continue;
            for (int j = 0; j < n; ++j) {
                if (i == j) continue;
                const auto& a = p[j];
                if (a.x1 <= b.x0 || a.x0 >= b.x1 || a.y0 >= b.y1 + dy || a.y1 <= b.y0) continue;
                double gap = needed_y_wp(b, a);
                if (gap <= 1e-8) {
                    if (gap > -1e50) dy = std::min(dy, -gap - TIGHT_MARGIN);
                } else if (needed_y_wp(a, b) > 1e-8) {
                    dy = 0.0;
                    break;
                }
                if (dy <= 1e-12) { dy = 0.0; break; }
            }
            dy = std::max(0.0, std::min(dy, W - b.y1));
            if (dy > 1e-12) shift_y(i, dy);
        }
    };

    // 6-pass continuous alternating 2D compaction: -x, -y/-x, +y/-x, -y/-x, +y/-x, -x
    slide_x();
    slide_y_down(); slide_x();
    slide_y_up();   slide_x();
    slide_y_down(); slide_x();
    slide_y_up();   slide_x();
    slide_x();

    double min_x = p[0].x0;
    for (int i = 1; i < n; ++i) {
        if (p[i].x0 < min_x) min_x = p[i].x0;
    }
    if (min_x != 0.0) {
        for (int i = 0; i < n; ++i) out_dx[i] -= min_x;
    }
}

extern "C" int native_lns_compress(
    int n, double W, int mode, int budget_ms, int seed, int num_threads,
    const int* nv, const double* xy, const int* set_ids,
    double* out_xy, int* out_flipped, long long* out_evals)
{
    if (out_evals) *out_evals = 0;
    if (n <= 0 || W <= 0.0 || !nv || !xy || !set_ids || !out_xy || !out_flipped) return -1;

    int total_v = 0;
    for (int i = 0; i < n; ++i) total_v += nv[i];
    std::memcpy(out_xy, xy, sizeof(double) * 2 * total_v);
    std::memset(out_flipped, 0, sizeof(int) * n);
    if (n < 2 || budget_ms <= 0) return 0;

    const auto t_start = std::chrono::steady_clock::now();
    const auto t_deadline = t_start + std::chrono::milliseconds(budget_ms);

    // Remap set_ids to contiguous 0..num_sets-1
    std::vector<int> uniq_sets(set_ids, set_ids + n);
    std::sort(uniq_sets.begin(), uniq_sets.end());
    uniq_sets.erase(std::unique(uniq_sets.begin(), uniq_sets.end()), uniq_sets.end());
    const int num_sets = static_cast<int>(uniq_sets.size());
    std::vector<int> norm_sid(n);
    std::vector<std::vector<int>> set_members(num_sets);
    for (int i = 0; i < n; ++i) {
        int s = static_cast<int>(
            std::lower_bound(uniq_sets.begin(), uniq_sets.end(), set_ids[i]) - uniq_sets.begin());
        norm_sid[i] = s;
        set_members[s].push_back(i);
    }

    // Precompute normalized polygons for both 0 deg (2*i) and 180 deg (2*i+1)
    std::vector<NormPoly> polys;
    polys.reserve(2 * n);
    std::vector<PlacedPiece> init_pieces(n);
    const double inv_band64 = 64.0 / W;
    const double* ptr = xy;
    double orig_min_x = INF_D;
    for (int i = 0; i < n; ++i) {
        NormPoly p0 = build_norm_poly(ptr, nv[i], 0);
        NormPoly p1 = build_norm_poly(ptr, nv[i], 1);
        if (p0.orig_minx < orig_min_x) orig_min_x = p0.orig_minx;
        init_pieces[i].id = i;
        init_pieces[i].flip = 0;
        init_pieces[i].x = p0.orig_minx;
        init_pieces[i].y = p0.orig_miny;
        init_pieces[i].x1 = p0.orig_minx + p0.w;
        init_pieces[i].y1 = p0.orig_miny + p0.h;
        init_pieces[i].ymask = compute_ymask(init_pieces[i].y, init_pieces[i].y1, inv_band64);
        polys.push_back(std::move(p0));
        polys.push_back(std::move(p1));
        ptr += 2 * nv[i];
    }

    const double input_L = compute_length(init_pieces);
    if (orig_min_x > 1e-6) {
        for (auto& pp : init_pieces) {
            pp.x -= orig_min_x;
            pp.x1 -= orig_min_x;
        }
    }

    std::vector<PlacedPiece> global_best = init_pieces;
    double global_best_L = compute_length(global_best);
    std::atomic<int> global_version{0};

    // Pass 0: Try both down-first and up-first 6-pass continuous 2D compaction on input
    for (int uf = 0; uf < 2; ++uf) {
        std::vector<PlacedPiece> comp = init_pieces;
        std::vector<int> ord;
        compact_2d_poses(polys, W, comp, ord, inv_band64, false, uf == 1, TIGHT_MARGIN);
        double comp_L = compute_length(comp);
        if (comp_L < global_best_L - 0.01 &&
            verify_layout_basic(polys, comp, norm_sid.data(), mode, W, num_sets)) {
            global_best = std::move(comp);
            global_best_L = comp_L;
            global_version.fetch_add(1, std::memory_order_relaxed);
        }
    }

    int nthreads = std::max(1, num_threads);
#ifdef _OPENMP
    int max_t = omp_get_max_threads();
    if (nthreads > max_t) nthreads = max_t;
#else
    nthreads = 1;
#endif

    long long total_evals = 0;

    #pragma omp parallel num_threads(nthreads) reduction(+:total_evals)
    {
        int tid = 0;
#ifdef _OPENMP
        tid = omp_get_thread_num();
#endif
        std::mt19937_64 rng(static_cast<uint64_t>(seed) * 6364136223846793005ULL +
                            static_cast<uint64_t>(tid + 1) * 1442695040888963407ULL);
        auto rand01 = [&]() -> double {
            return static_cast<double>(rng() >> 11) * (1.0 / 9007199254740992.0);
        };

        CoreScene scene;
        scene.init(W);
        std::vector<PlacedPiece> cur = global_best;
        double cur_best_L = global_best_L;
        int my_version = global_version.load(std::memory_order_relaxed);
        std::vector<int> cur_set_flip(num_sets, 0);
        auto sync_set_flips = [&]() {
            std::fill(cur_set_flip.begin(), cur_set_flip.end(), 0);
            for (const auto& pp : cur) cur_set_flip[norm_sid[pp.id]] = pp.flip;
        };
        sync_set_flips();

        std::vector<uint8_t> is_ripped(n, 0);
        std::vector<int> ripped;
        ripped.reserve(n);
        std::vector<int> right_order(n);
        std::vector<int> comp_ord(n);
        std::vector<double> keys(n);
        std::vector<double> y_cands;
        y_cands.reserve(256);
        std::vector<PlacedPiece> cand(n);
        std::vector<PlacedPiece> core_vec;
        core_vec.reserve(n);
        std::vector<int> core_map(n);
        std::vector<int> target_set_flip(num_sets, 0);

        long long local_evals = 0;
        int stale_iters = 0;
        int iter = 0;

        const int k_small[6] = {1, 2, 3, 5, 8, 12};

        while (true) {
            if ((iter & 3) == 0 && std::chrono::steady_clock::now() >= t_deadline) {
                break;
            }
            ++iter;

            // Cooperative best sharing across threads
            int gv = global_version.load(std::memory_order_relaxed);
            if (gv != my_version && (stale_iters >= 16 || (iter & 15) == 0)) {
                #pragma omp critical(bolt_global_best)
                {
                    if (global_best_L < cur_best_L - 1e-6) {
                        cur = global_best;
                        cur_best_L = global_best_L;
                        sync_set_flips();
                        stale_iters = 0;
                    }
                    my_version = global_version.load(std::memory_order_relaxed);
                }
            }

            std::iota(right_order.begin(), right_order.end(), 0);
            std::sort(right_order.begin(), right_order.end(),
                      [&](int a, int b) { return cur[a].x1 > cur[b].x1; });

            const double base_L = cur_best_L;
            std::fill(is_ripped.begin(), is_ripped.end(), 0);
            ripped.clear();
            target_set_flip = cur_set_flip;

            // Diversified portfolio of neighborhood moves across threads!
            // 0: Large Suffix-Block Rip (15%..55% of strip) with waste-weighted frontier repack
            // 1: Vertical-Slice Collapse (rip middle slice + compact core to close gap + repack)
            // 2: Prefix-to-Tail Relocation (rip left end + shift/compact core + repack)
            // 3: Progressive Tail-Rip (k=1..12) + blocking neighbors/fillers
            // 4: Tail-Swap Rip (rightmost + interior swap partner + neighbors)
            // 5: 180° Flip-in-Place (free) OR 1-2 Whole-Set Flip & Repack (set)
            // 6: Horizontal-Lane (Corridor) Rip along frontier piece's y-band!
            int rmove = static_cast<int>(rng() % 100);
            int move_type = 0;
            if (tid % 4 == 0) {
                // Thread 0: Fast pure-BLF micro-polisher (small tail-rip + flip-in-place + tail-swap)
                if (rmove < 42) move_type = 3;
                else if (rmove < 68) move_type = 5;
                else if (rmove < 86) move_type = 4;
                else move_type = 6;
            } else if (tid % 4 == 1) {
                // Thread 1: Large suffix repack + slice collapse + prefix relocation
                if (rmove < 36) move_type = 0;
                else if (rmove < 64) move_type = 1;
                else if (rmove < 84) move_type = 2;
                else move_type = 6;
            } else if (tid % 4 == 2) {
                // Thread 2: Horizontal-lane corridor rip + whole-set/flip + suffix repack
                if (rmove < 30) move_type = 6;
                else if (rmove < 58) move_type = 0;
                else if (rmove < 82) move_type = 5;
                else move_type = 4;
            } else {
                // Thread 3: Deep suffix (up to 65%) + slice collapse + prefix + lane
                if (rmove < 42) move_type = 0;
                else if (rmove < 64) move_type = 1;
                else if (rmove < 82) move_type = 2;
                else move_type = 6;
            }
            if (move_type == 5 && mode == 0) move_type = 3;

            bool collapse_core = false;
            bool force_priority_first = false;
            int priority_piece = -1;
            bool do_flip_in_place = false;

            if (move_type == 0) {
                // Large Suffix-Block Rip: rip everything with x1 >= cut_x (15%..55% of strip)
                double cut_frac = 0.42 + 0.46 * rand01(); // cut_x in [0.42*L, 0.88*L]
                if (tid % 4 == 3 && (rng() % 3 == 0)) cut_frac = 0.25 + 0.35 * rand01();
                double cut_x = cut_frac * base_L;
                int max_k = std::min(n - 1, std::max(14, (n * 65) / 100));
                for (int t = 0; t < n && static_cast<int>(ripped.size()) < max_k; ++t) {
                    int idx = right_order[t];
                    if (cur[idx].x1 >= cut_x || static_cast<int>(ripped.size()) < 4) {
                        is_ripped[idx] = 1;
                        ripped.push_back(idx);
                    }
                }
            } else if (move_type == 1) {
                // Vertical-Slice Collapse: rip [x_lo, x_hi] + tail, collapse core with 2D compact!
                collapse_core = true;
                double f_lo = 0.15 + 0.55 * rand01();
                double slice_w = base_L * (0.12 + 0.18 * rand01());
                double x_lo = f_lo * base_L;
                double x_hi = x_lo + slice_w;
                int max_k = std::min(n - 2, std::max(10, (n * 45) / 100));
                // Include 1..4 rightmost tail pieces too
                int tail_k = 1 + static_cast<int>(rng() % 4);
                for (int t = 0; t < tail_k && t < n - 2; ++t) {
                    int idx = right_order[t];
                    is_ripped[idx] = 1;
                    ripped.push_back(idx);
                }
                for (int i = 0; i < n && static_cast<int>(ripped.size()) < max_k; ++i) {
                    if (is_ripped[i]) continue;
                    double cx = 0.5 * (cur[i].x + cur[i].x1);
                    if (cx >= x_lo && cx <= x_hi) {
                        is_ripped[i] = 1;
                        ripped.push_back(i);
                    }
                }
            } else if (move_type == 2) {
                // Prefix-to-Tail Relocation: rip left end [0, cut_left], shift+compact core left!
                collapse_core = true;
                double cut_left = base_L * (0.14 + 0.22 * rand01());
                int max_k = std::min(n - 2, std::max(8, (n * 40) / 100));
                // Sort left-to-right by x
                std::vector<int> left_order(n);
                std::iota(left_order.begin(), left_order.end(), 0);
                std::sort(left_order.begin(), left_order.end(),
                          [&](int a, int b) { return cur[a].x < cur[b].x; });
                for (int t = 0; t < n && static_cast<int>(ripped.size()) < max_k; ++t) {
                    int idx = left_order[t];
                    if (cur[idx].x <= cut_left || static_cast<int>(ripped.size()) < 4) {
                        is_ripped[idx] = 1;
                        ripped.push_back(idx);
                    }
                }
            } else if (move_type == 3) {
                // Progressive Tail-Rip (k in {1,2,3,5,8,12}) + 1..3 blocking neighbors / fillers
                int k_tail = std::min(n - 1, k_small[rng() % 6]);
                for (int t = 0; t < k_tail; ++t) {
                    int idx = right_order[t];
                    is_ripped[idx] = 1;
                    ripped.push_back(idx);
                }
                int n_extra = static_cast<int>(rng() % 4);
                if (n_extra > 0 && static_cast<int>(ripped.size()) < n - 1) {
                    const auto& front_p = cur[right_order[0]];
                    std::vector<int> pool;
                    pool.reserve(n);
                    for (int i = 0; i < n; ++i) {
                        if (is_ripped[i]) continue;
                        const auto& pp = cur[i];
                        bool blocking = (pp.x1 >= front_p.x - 180.0 &&
                                         !(pp.y1 <= front_p.y || pp.y >= front_p.y1));
                        bool mid_filler = (pp.x >= 0.40 * base_L);
                        if (blocking || mid_filler) pool.push_back(i);
                    }
                    std::shuffle(pool.begin(), pool.end(), rng);
                    for (int i = 0; i < n_extra && i < static_cast<int>(pool.size()); ++i) {
                        is_ripped[pool[i]] = 1;
                        ripped.push_back(pool[i]);
                    }
                }
            } else if (move_type == 4) {
                // Tail-Swap Rip: rightmost piece r + interior partner q + nearby pieces
                int r_idx = right_order[rng() % std::min(3, n)];
                is_ripped[r_idx] = 1;
                ripped.push_back(r_idx);
                priority_piece = r_idx;
                force_priority_first = true;

                std::vector<int> partners;
                partners.reserve(n);
                const auto& pr = cur[r_idx];
                double r_area = polys[2 * pr.id].area;
                for (int i = 0; i < n; ++i) {
                    if (is_ripped[i]) continue;
                    const auto& pq = cur[i];
                    if (pq.x1 < 0.20 * base_L) continue;
                    double q_area = polys[2 * pq.id].area;
                    bool y_ov = !(pq.y1 <= pr.y || pq.y >= pr.y1);
                    if ((q_area >= 0.45 * r_area && q_area <= 2.2 * r_area) ||
                        (y_ov && pq.x1 >= pr.x - 250.0)) {
                        partners.push_back(i);
                    }
                }
                if (!partners.empty()) {
                    int q_idx = partners[rng() % partners.size()];
                    is_ripped[q_idx] = 1;
                    ripped.push_back(q_idx);
                    const auto& pq = cur[q_idx];
                    int want_nb = 2 + static_cast<int>(rng() % 5);
                    for (int tries = 0; tries < 32 && want_nb > 0; ++tries) {
                        int j = static_cast<int>(rng() % n);
                        if (is_ripped[j]) continue;
                        const auto& pj = cur[j];
                        bool near_q = (pj.x < pq.x1 + 160.0 && pj.x1 > pq.x - 160.0 &&
                                       pj.y < pq.y1 + 160.0 && pj.y1 > pq.y - 160.0);
                        if (near_q || pj.x1 >= 0.80 * base_L) {
                            is_ripped[j] = 1;
                            ripped.push_back(j);
                            --want_nb;
                        }
                    }
                }
            } else if (move_type == 6) {
                // Horizontal-Lane (Corridor) Rip: pick a frontier piece, rip pieces in its y-corridor!
                int anchor = right_order[rng() % std::min(4, n)];
                const auto& pa = cur[anchor];
                double band_pad = W * (0.08 + 0.16 * rand01());
                double y_lo = std::max(0.0, pa.y - band_pad);
                double y_hi = std::min(W, pa.y1 + band_pad);
                double x_start = base_L * (0.10 + 0.45 * rand01());
                int max_k = std::min(n - 2, std::max(10, (n * 45) / 100));
                collapse_core = ((rng() & 1ULL) == 0ULL);

                is_ripped[anchor] = 1;
                ripped.push_back(anchor);
                // Also include top 1..2 rightmost pieces
                for (int t = 0; t < std::min(3, n) && static_cast<int>(ripped.size()) < max_k; ++t) {
                    int idx = right_order[t];
                    if (!is_ripped[idx]) {
                        is_ripped[idx] = 1;
                        ripped.push_back(idx);
                    }
                }
                for (int t = 0; t < n && static_cast<int>(ripped.size()) < max_k; ++t) {
                    int idx = right_order[t];
                    if (is_ripped[idx]) continue;
                    const auto& pp = cur[idx];
                    double cy = 0.5 * (pp.y + pp.y1);
                    if (pp.x1 >= x_start && cy >= y_lo && cy <= y_hi) {
                        is_ripped[idx] = 1;
                        ripped.push_back(idx);
                    }
                }
            } else {
                // Move 5: Flip-in-Place (free) OR 1..2 Whole-Set Flip & Collapse (set)
                if (mode == 2) {
                    do_flip_in_place = true;
                    int cnt = 1 + static_cast<int>(rng() % 4);
                    int pool = std::min(n, std::max(5, n / 4));
                    if ((rng() & 1ULL) == 0ULL) {
                        is_ripped[right_order[0]] = 1;
                        ripped.push_back(right_order[0]);
                    }
                    while (static_cast<int>(ripped.size()) < cnt) {
                        int idx = right_order[rng() % pool];
                        if (!is_ripped[idx]) {
                            is_ripped[idx] = 1;
                            ripped.push_back(idx);
                        }
                    }
                } else if (mode == 1) {
                    // Whole-Set Flip (1 or 2 sets) + optional core collapse!
                    collapse_core = ((rng() & 1ULL) == 0ULL);
                    int n_flip_sets = (num_sets >= 3 && (rng() % 3 == 0)) ? 2 : 1;
                    int cand_pool = std::min(n, std::max(6, n / 3));
                    for (int fs = 0; fs < n_flip_sets; ++fs) {
                        int pick_idx = right_order[rng() % cand_pool];
                        int sid = norm_sid[cur[pick_idx].id];
                        target_set_flip[sid] = 1 - cur_set_flip[sid];
                        for (int idx : set_members[sid]) {
                            if (!is_ripped[idx]) {
                                is_ripped[idx] = 1;
                                ripped.push_back(idx);
                            }
                        }
                    }
                    // Also rip rightmost tail pieces to repack seamlessly with flipped set
                    int extra = 2 + static_cast<int>(rng() % 6);
                    for (int t = 0; t < n && extra > 0; ++t) {
                        int idx = right_order[t];
                        if (!is_ripped[idx]) {
                            is_ripped[idx] = 1;
                            ripped.push_back(idx);
                            --extra;
                        }
                    }
                    if (static_cast<int>(ripped.size()) >= n) collapse_core = false;
                }
            }

            if (ripped.empty()) continue;

            // Build Core (optionally collapsing the remaining core via fast 2D compaction!)
            cand = cur;
            scene.clear();
            double core_L = 0.0;

            if (collapse_core && static_cast<int>(ripped.size()) < n - 1) {
                core_vec.clear();
                int cm = 0;
                for (int i = 0; i < n; ++i) {
                    if (!is_ripped[i]) {
                        core_vec.push_back(cur[i]);
                        core_map[cm++] = i;
                    }
                }
                compact_2d_poses(polys, W, core_vec, comp_ord, inv_band64,
                                 true, (rng() & 1ULL) != 0ULL, TIGHT_MARGIN);
                for (int k = 0; k < cm; ++k) {
                    int orig_i = core_map[k];
                    cand[orig_i] = core_vec[k];
                    const auto& pp = core_vec[k];
                    scene.add_obstacle_raw(polys[2 * pp.id + pp.flip], pp);
                    if (pp.x1 > core_L) core_L = pp.x1;
                }
            } else {
                for (int i = 0; i < n; ++i) {
                    if (is_ripped[i]) continue;
                    const auto& pp = cur[i];
                    scene.add_obstacle_raw(polys[2 * pp.id + pp.flip], pp);
                    if (pp.x1 > core_L) core_L = pp.x1;
                }
            }
            scene.finalize_core();

            // Diversified re-insertion order: noisy-area, noisy-height, noisy-width, area, random
            int ord_mode = static_cast<int>(rng() % 6);
            double noise = (ord_mode <= 2) ? (0.15 + 0.55 * rand01()) : 0.0;
            for (int idx : ripped) {
                const auto& P = polys[2 * cur[idx].id];
                double base_k;
                if (ord_mode == 0 || ord_mode == 3) base_k = P.area;
                else if (ord_mode == 1) base_k = P.h * P.h;
                else if (ord_mode == 2) base_k = P.w * P.h;
                else if (ord_mode == 4) base_k = P.w;
                else base_k = rand01();
                if (noise > 0.0) base_k *= (1.0 + (rand01() - 0.5) * noise);
                keys[idx] = base_k;
            }
            std::sort(ripped.begin(), ripped.end(),
                      [&](int a, int b) { return keys[a] > keys[b]; });
            if (force_priority_first && priority_piece >= 0) {
                auto it = std::find(ripped.begin(), ripped.end(), priority_piece);
                if (it != ripped.end() && it != ripped.begin()) {
                    std::swap(*ripped.begin(), *it);
                }
            }

            // Pick scoring style for this trial:
            // Thread 0 uses fast pure BLF (with occasional edge-hug) for high-speed micro-polish;
            // Explorer threads mix BLF + Waste-Weighted Frontier + active Y-bias!
            double waste_w = 0.0;
            double y_w = 0.0;
            int edge_hug = 0;
            bool large_rip = (ripped.size() >= 10);
            if (tid % 4 != 0) {
                if (large_rip && (rng() % 5 != 0)) {
                    waste_w = 0.25 + 1.85 * rand01();
                } else if ((rng() % 3) == 0) {
                    waste_w = 0.15 + 0.85 * rand01();
                }
                int yb_mode = static_cast<int>(rng() % 4);
                if (yb_mode == 1) y_w = 0.04 + 0.10 * rand01();
                else if (yb_mode == 2) y_w = -(0.04 + 0.10 * rand01());
                else if (yb_mode == 3) edge_hug = 1;
            } else {
                // Thread 0: pure BLF 75% of the time (ultra-fast exact pruning!)
                if ((rng() & 3ULL) == 0ULL) edge_hug = 1;
            }

            const bool thorough = (ripped.size() <= 14) || ((iter & 3) == 0);
            const double slack = large_rip ? 45.0 : 22.0;
            const double L_cap = base_L + slack;

            double cand_L = core_L;
            bool ok = true;

            for (size_t ri = 0; ri < ripped.size(); ++ri) {
                if ((ri & 7) == 0 && std::chrono::steady_clock::now() >= t_deadline) {
                    ok = false;
                    break;
                }
                int idx = ripped[ri];
                int pid = cur[idx].id;
                int allowed_mask = 1;
                if (mode == 0) {
                    allowed_mask = 1;
                } else if (mode == 1) {
                    allowed_mask = (1 << target_set_flip[norm_sid[pid]]);
                } else {
                    if (do_flip_in_place && ri == 0) {
                        allowed_mask = (1 << (1 - cur[idx].flip));
                    } else {
                        allowed_mask = 3;
                    }
                }

                PoseChoice pc = place_leftmost(
                    scene, polys, pid, allowed_mask, cand_L, L_cap,
                    cur[idx].y, waste_w, y_w, edge_hug, thorough, y_cands, local_evals);
                if (!pc.found) {
                    ok = false;
                    break;
                }
                const auto& P = polys[2 * pid + pc.flip];
                PlacedPiece pp;
                pp.id = pid;
                pp.flip = pc.flip;
                pp.x = pc.x;
                pp.y = pc.y;
                pp.x1 = pc.x + P.w;
                pp.y1 = pc.y + P.h;
                pp.ymask = compute_ymask(pp.y, pp.y1, inv_band64);
                cand[idx] = pp;
                if (pp.x1 > cand_L) cand_L = pp.x1;
                if (cand_L > L_cap) {
                    ok = false;
                    break;
                }
                scene.insert_placed(P, pp);
            }

            if (!ok) {
                ++stale_iters;
                continue;
            }

            // Always run continuous 2D compaction on any gain or near-miss!
            double final_L = cand_L;
            if (cand_L < base_L + slack) {
                std::vector<PlacedPiece> compacted = cand;
                compact_2d_poses(polys, W, compacted, comp_ord, inv_band64,
                                 false, (rng() & 1ULL) != 0ULL, TIGHT_MARGIN);
                double comp_L = compute_length(compacted);
                if (comp_L < final_L) {
                    cand = std::move(compacted);
                    final_L = comp_L;
                }
            }

            if (final_L < cur_best_L - 0.05) {
                if (verify_layout_basic(polys, cand, norm_sid.data(), mode, W, num_sets)) {
                    cur = cand;
                    cur_best_L = final_L;
                    sync_set_flips();
                    stale_iters = 0;

                    if (final_L < global_best_L - 0.05) {
                        #pragma omp critical(bolt_global_best)
                        {
                            if (final_L < global_best_L - 0.05) {
                                global_best = cur;
                                global_best_L = final_L;
                                global_version.fetch_add(1, std::memory_order_relaxed);
                            }
                        }
                    }
                } else {
                    ++stale_iters;
                }
            } else if (tid > 0 && stale_iters >= 40 && final_L < global_best_L + 20.0 &&
                       (rng() % 4 == 0)) {
                if (verify_layout_basic(polys, cand, norm_sid.data(), mode, W, num_sets)) {
                    cur = cand;
                    cur_best_L = final_L;
                    sync_set_flips();
                    stale_iters = 10;
                } else {
                    ++stale_iters;
                }
            } else {
                ++stale_iters;
                if (tid > 0 && stale_iters >= 120) {
                    #pragma omp critical(bolt_global_best)
                    {
                        cur = global_best;
                        cur_best_L = global_best_L;
                        sync_set_flips();
                        my_version = global_version.load(std::memory_order_relaxed);
                    }
                    stale_iters = 0;
                }
            }
        }

        total_evals += local_evals;
    }

    if (out_evals) *out_evals = total_evals;

    if (global_best_L < input_L - 1e-4) {
        double min_x = global_best[0].x;
        for (int i = 1; i < n; ++i) {
            if (global_best[i].x < min_x) min_x = global_best[i].x;
        }
        double* dst = out_xy;
        for (int i = 0; i < n; ++i) {
            const auto& pp = global_best[i];
            const auto& P = polys[2 * pp.id + pp.flip];
            const double tx = pp.x - min_x;
            const double ty = pp.y;
            out_flipped[i] = pp.flip;
            for (int k = 0; k < P.n; ++k) {
                dst[2 * k] = P.vx[k] + tx;
                dst[2 * k + 1] = P.vy[k] + ty;
            }
            dst += 2 * P.n;
        }
        return 1;
    }
    return 0;
}
