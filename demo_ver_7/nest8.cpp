// Demo_ver_7 (nest8): Multi-Paradigm Cross-Domain 2D Irregular Nesting Engine
// Combines:
//   1. 64-bit Bitboard Rasterizer (VLSI/PCB Dotted-Board Model) with Horizontal (0/180),
//      Vertical (90/270), 4-Orth, Multi-Angle & Transposed Sweeps + Exact Continuous Snap
//   2. Periodic Strip Tiling (m = 2, 3, 4) + Hybrid Tile-and-Tail Repacking (Sheet-Metal Progressive Die)
//   3. Enhanced Online UCB1 Bandit + Horizontal/Vertical/Host-Guest Arms + Direct O(1) Cavity Fill
//   4. Sparrow-style Incremental Insertion + ILSQN Continuous Separation + Guided Local Search (GLS)
//   5. Native C++17 std::thread Shared-Incumbent Portfolio (lock-free workers, exact allValid() gate)
#ifndef _USE_MATH_DEFINES
#define _USE_MATH_DEFINES
#endif
#include <algorithm>
#include <atomic>
#include <chrono>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <mutex>
#include <numeric>
#include <random>
#include <string>
#include <thread>
#include <unordered_map>
#include <utility>
#include <vector>
using namespace std;

typedef double D;
struct P { D x, y; };
struct Type {
  vector<P> v;
  D area = 0, rad = 0, sz = 0;
  int qty = 1;
  bool circle = false, isSmall = false;
  D r = 0, pOrth = 0.9;
  D w0 = 0, h0 = 0; // AABB width/height at angle 0
};
struct Pc {
  int t = 0, s = 0;
  D x = 0, y = 0, a = 0;
  vector<P> w;
  D x0 = 0, y0 = 0, x1 = 0, y1 = 0;
};
struct Pocket { D x, y, r; };
struct RotT {
  D a = 0, mnx = 0, mxx = 0, mny = 0, mxy = 0;
  vector<P> pts;
  vector<Pocket> pockets;
};

// ======================= IMMUTABLE PROBLEM DATA (READ-ONLY ACROSS THREADS) =======================
static int NT = 0;
static vector<Type> T;
static D LT = 0, FH = 0, ASET = 0;
static int U_BOUND = 0;
static const D GAP = 1.0, MARG = 0.001, GG = GAP + MARG;
static vector<vector<D>> SC;
static vector<vector<D>> EA;
static vector<vector<D>> OA;
static vector<vector<RotT>> OAT;
static D maxPocketR[64];
static vector<int> hostGuest;
static bool hasSmallTypes = false;
static bool hasHostGuest = false;
static bool globalUseNudge = false;

static double now() {
  return chrono::duration<double>(chrono::steady_clock::now().time_since_epoch()).count();
}
static double DEADLINE = 0;
static string OUT_PATH;

// Shared incumbent across threads
static atomic<int> g_bestN{0};
static mutex g_saveMtx;
static D g_bestLen = 1e18;
static vector<Pc> g_bestPcs;

// ======================= EXACT ANALYTIC GEOMETRY =======================
static inline D ptseg2(D px, D py, D ax, D ay, D bx, D by) {
  D dx = bx - ax, dy = by - ay, l = dx * dx + dy * dy;
  D t = l > 0 ? ((px - ax) * dx + (py - ay) * dy) / l : 0;
  if (t < 0) t = 0; else if (t > 1) t = 1;
  D qx = ax + t * dx - px, qy = ay + t * dy - py;
  return qx * qx + qy * qy;
}
static inline D orient(const P& p, const P& q, const P& r) {
  return (q.x - p.x) * (r.y - p.y) - (q.y - p.y) * (r.x - p.x);
}
static inline bool inside(D px, D py, const vector<P>& B) {
  bool in = false;
  int n = (int)B.size();
  for (int i = 0, j = n - 1; i < n; j = i++) {
    if ((B[i].y > py) != (B[j].y > py) &&
        px < (B[j].x - B[i].x) * (py - B[i].y) / (B[j].y - B[i].y) + B[i].x)
      in = !in;
  }
  return in;
}
static D depthIn(const Pc& A, const Pc& B) {
  D best = 0;
  int n = (int)B.w.size();
  for (const P& p : A.w) {
    if (p.x < B.x0 || p.x > B.x1 || p.y < B.y0 || p.y > B.y1) continue;
    if (!inside(p.x, p.y, B.w)) continue;
    D d2 = 1e18;
    for (int j = 0; j < n; j++) {
      const P& a = B.w[j], &b = B.w[j + 1 == n ? 0 : j + 1];
      d2 = min(d2, ptseg2(p.x, p.y, a.x, a.y, b.x, b.y));
    }
    best = max(best, sqrt(d2));
  }
  return best;
}

static D pen(const Pc& A, const Pc& B) {
  if (A.x1 + GG <= B.x0 || B.x1 + GG <= A.x0 || A.y1 + GG <= B.y0 || B.y1 + GG <= A.y0) return 0;
  bool ca = T[A.t].circle, cb = T[B.t].circle;
  if (ca && cb) {
    D d = hypot(A.x - B.x, A.y - B.y) - T[A.t].r - T[B.t].r;
    return (d >= GG) ? 0.0 : (GG - d);
  }
  if (ca || cb) {
    const Pc& C = ca ? A : B, &Q = ca ? B : A;
    D r = T[C.t].r;
    int n = (int)Q.w.size();
    D d2 = 1e18;
    for (int j = 0; j < n; j++) {
      const P& a = Q.w[j], &b = Q.w[j + 1 == n ? 0 : j + 1];
      d2 = min(d2, ptseg2(C.x, C.y, a.x, a.y, b.x, b.y));
    }
    D d = sqrt(d2);
    if (inside(C.x, C.y, Q.w)) return GG + r + d;
    D gap = d - r;
    return (gap >= GG) ? 0.0 : (GG - gap);
  }
  const int m = (int)A.w.size(), n = (int)B.w.size();
  D rx0 = max(A.x0, B.x0) - GG, rx1 = min(A.x1, B.x1) + GG;
  D ry0 = max(A.y0, B.y0) - GG, ry1 = min(A.y1, B.y1) + GG;
  static thread_local vector<int> ea, eb;
  ea.clear(); eb.clear();
  for (int i = 0; i < m; i++) {
    const P& a = A.w[i], &b = A.w[i + 1 == m ? 0 : i + 1];
    if (max(a.x, b.x) < rx0 || min(a.x, b.x) > rx1 || max(a.y, b.y) < ry0 || min(a.y, b.y) > ry1) continue;
    ea.push_back(i);
  }
  for (int j = 0; j < n; j++) {
    const P& a = B.w[j], &b = B.w[j + 1 == n ? 0 : j + 1];
    if (max(a.x, b.x) < rx0 || min(a.x, b.x) > rx1 || max(a.y, b.y) < ry0 || min(a.y, b.y) > ry1) continue;
    eb.push_back(j);
  }
  D best2 = 1e18;
  bool cross = false;
  for (int i : ea) {
    const P& a = A.w[i], &b = A.w[i + 1 == m ? 0 : i + 1];
    for (int j : eb) {
      const P& c = B.w[j], &d = B.w[j + 1 == n ? 0 : j + 1];
      D d1 = orient(c, d, a), d2 = orient(c, d, b), d3 = orient(a, b, c), d4 = orient(a, b, d);
      if (((d1 > 0 && d2 < 0) || (d1 < 0 && d2 > 0)) && ((d3 > 0 && d4 < 0) || (d3 < 0 && d4 > 0))) {
        cross = true; break;
      }
      D e = min(min(ptseg2(a.x, a.y, c.x, c.y, d.x, d.y), ptseg2(b.x, b.y, c.x, c.y, d.x, d.y)),
                min(ptseg2(c.x, c.y, a.x, a.y, b.x, b.y), ptseg2(d.x, d.y, a.x, a.y, b.x, b.y)));
      if (e < best2) best2 = e;
    }
    if (cross) break;
  }
  bool ov = cross;
  if (!ov) {
    bool nestAB = A.x0 >= B.x0 && A.x1 <= B.x1 && A.y0 >= B.y0 && A.y1 <= B.y1;
    bool nestBA = B.x0 >= A.x0 && B.x1 <= A.x1 && B.y0 >= A.y0 && B.y1 <= A.y1;
    if (nestAB && inside(A.w[0].x, A.w[0].y, B.w)) ov = true;
    else if (nestBA && inside(B.w[0].x, B.w[0].y, A.w)) ov = true;
  }
  if (ov) {
    D dep = max(depthIn(A, B), depthIn(B, A));
    D ow = min(min(A.x1, B.x1) - max(A.x0, B.x0), min(A.y1, B.y1) - max(A.y0, B.y0));
    return GG + dep + 0.1 * max(0.0, ow);
  }
  if (best2 < GG * GG) return GG - sqrt(best2);
  return 0;
}

static bool allValidVec(const vector<Pc>& v, D maxL, D maxH) {
  int N = (int)v.size();
  for (int i = 0; i < N; i++) {
    const Pc& c = v[i];
    if (c.x0 < -1e-7 || c.x1 > maxL + 1e-7 || c.y0 < -1e-7 || c.y1 > maxH + 1e-7) return false;
    for (int j = i + 1; j < N; j++) {
      const Pc& o = v[j];
      if (c.x1 + GAP <= o.x0 || o.x1 + GAP <= c.x0 || c.y1 + GAP <= o.y0 || o.y1 + GAP <= c.y0) continue;
      if (pen(c, o) > MARG * 0.5) return false;
    }
  }
  return true;
}

static D extentOf(const vector<Pc>& v) {
  D m = 0;
  for (const auto& p : v) m = max(m, p.x1);
  return m;
}

static bool trySaveGlobal(const vector<Pc>& sol, int n, const char* tag) {
  if (n <= 0) return false;
  D len = extentOf(sol);
  if (len > LT + 1e-7) return false;
  int curBest = g_bestN.load(memory_order_relaxed);
  if (n < curBest) return false;
  if (!allValidVec(sol, LT, FH)) return false;

  lock_guard<mutex> lk(g_saveMtx);
  if (n < g_bestN.load(memory_order_relaxed)) return false;
  if (n == g_bestN.load(memory_order_relaxed) && len >= g_bestLen - 1e-3) return false;

  g_bestN.store(n, memory_order_release);
  g_bestLen = len;
  g_bestPcs = sol;
  FILE* f = fopen((OUT_PATH + ".tmp").c_str(), "w");
  if (f) {
    fprintf(f, "%d %.6f\n", n, len);
    for (const auto& p : sol) fprintf(f, "%d %d %.12f %.12f %.12f\n", p.s, p.t, p.x, p.y, p.a);
    fclose(f);
    remove(OUT_PATH.c_str());
    rename((OUT_PATH + ".tmp").c_str(), OUT_PATH.c_str());
  }
  fprintf(stderr, "==> [%s] n=%d/%d len=%.1f util=%.2f%% t=%.2fs\n",
          tag, n, U_BOUND, len, 100.0 * n * ASET / (LT * FH), max(0.0, DEADLINE - now()));
  return true;
}

// ======================= POCKET DETECTION & ROTATION TEMPLATES =======================
static void detectPockets(RotT& rt) {
  if (rt.pts.size() < 4) return;
  D w = rt.mxx - rt.mnx, h = rt.mxy - rt.mny;
  if (w < 30 || h < 30) return;
  vector<pair<D, P>> cands;
  const int G = 13;
  int m = (int)rt.pts.size();
  auto addPt = [&](D px, D py) {
    if (inside(px, py, rt.pts)) return;
    D d2 = 1e18;
    for (int k = 0; k < m; k++) {
      const P& a = rt.pts[k], &b = rt.pts[(k + 1) % m];
      d2 = min(d2, ptseg2(px, py, a.x, a.y, b.x, b.y));
    }
    if (d2 >= 36.0) cands.push_back({d2, {px, py}});
  };
  addPt(0.0, 0.0);
  addPt(0.5 * (rt.mnx + rt.mxx), 0.5 * (rt.mny + rt.mxy));
  for (int ix = 1; ix < G; ix++)
    for (int iy = 1; iy < G; iy++)
      addPt(rt.mnx + w * ix / G, rt.mny + h * iy / G);
  sort(cands.begin(), cands.end(), [](const auto& a, const auto& b) { return a.first > b.first; });
  int hcLimit = min<int>(4, (int)cands.size());
  for (int ci = 0; ci < (int)cands.size(); ci++) {
    auto& it = cands[ci];
    D px = it.second.x, py = it.second.y, bd2 = it.first;
    if (ci < hcLimit) {
      for (D st = 16.0; st >= 2.0; st *= 0.5) {
        bool imp = true;
        for (int step = 0; step < 5 && imp; step++) {
          imp = false;
          const D dx[4] = {st, -st, 0, 0}, dy[4] = {0, 0, st, -st};
          for (int d = 0; d < 4; d++) {
            D nx = px + dx[d], ny = py + dy[d];
            if (nx <= rt.mnx || nx >= rt.mxx || ny <= rt.mny || ny >= rt.mxy || inside(nx, ny, rt.pts)) continue;
            D nd2 = 1e18;
            for (int k = 0; k < m; k++) {
              const P& a = rt.pts[k], &b = rt.pts[(k + 1) % m];
              nd2 = min(nd2, ptseg2(nx, ny, a.x, a.y, b.x, b.y));
            }
            if (nd2 > bd2 + 1e-3) { bd2 = nd2; px = nx; py = ny; imp = true; }
          }
        }
      }
    }
    bool far = true;
    for (const Pocket& q : rt.pockets)
      if (hypot(q.x - px, q.y - py) < min(w, h) * 0.16) { far = false; break; }
    if (far) {
      rt.pockets.push_back({px, py, sqrt(bd2)});
      if (rt.pockets.size() >= 8) break;
    }
  }
}

static void initOA() {
  OA.assign(NT, {});
  OAT.assign(NT, {});
  memset(maxPocketR, 0, sizeof(maxPocketR));
  D avgSz = 0;
  for (int t = 0; t < NT; t++) avgSz += T[t].sz;
  avgSz /= max(1, NT);
  for (int t = 0; t < NT; t++) {
    T[t].isSmall = (T[t].circle && T[t].r < avgSz * 0.55) || (T[t].sz < avgSz * 0.72);
    if (T[t].circle) {
      OA[t].push_back(0.0);
      RotT rt; rt.a = 0.0; rt.mnx = -T[t].r; rt.mxx = T[t].r; rt.mny = -T[t].r; rt.mxy = T[t].r;
      T[t].w0 = 2 * T[t].r; T[t].h0 = 2 * T[t].r;
      OAT[t].push_back(move(rt));
      T[t].pOrth = 1.0;
      continue;
    }
    // Indices 0..3 are ALWAYS 0, 90, 180, 270 deg (so 0,2 = horizontal, 1,3 = vertical!)
    for (int k = 0; k < 4; k++) OA[t].push_back(k * M_PI / 2);
    int m = (int)T[t].v.size();
    vector<pair<D, D>> ed;
    D perim = 0, axisAligned = 0;
    for (int k = 0; k < m; k++) {
      auto& a = T[t].v[k], &b = T[t].v[(k + 1) % m];
      D len = hypot(b.x - a.x, b.y - a.y), ang = atan2(b.y - a.y, b.x - a.x);
      perim += len;
      D da = fabs(fmod(ang + 8 * M_PI, M_PI / 2));
      da = min(da, M_PI / 2 - da);
      if (da < 0.08) axisAligned += len;
      ed.push_back({len, ang});
    }
    sort(ed.rbegin(), ed.rend());
    for (int e = 0; e < min(m, 4); e++) {
      for (int k = 0; k < 4; k++) {
        D a = fmod(-ed[e].second + k * M_PI / 2 + 8 * M_PI, 2 * M_PI);
        bool dup = false;
        for (D b : OA[t]) { D d = fabs(a - b); d = min(d, 2 * M_PI - d); if (d < 0.004) { dup = true; break; } }
        if (!dup) OA[t].push_back(a);
      }
    }
    int nUni = (m > 16 || axisAligned < 0.45 * perim) ? 24 : 8;
    for (int k = 0; k < nUni; k++) {
      D a = 2 * M_PI * k / nUni;
      bool dup = false;
      for (D b : OA[t]) { D d = fabs(a - b); d = min(d, 2 * M_PI - d); if (d < 0.03) { dup = true; break; } }
      if (!dup) OA[t].push_back(a);
    }
    T[t].pOrth = (axisAligned >= 0.32 * perim || (m <= 16 && axisAligned >= 0.20 * perim)) ? 0.92 : 0.35;

    for (size_t idx = 0; idx < OA[t].size(); idx++) {
      D a = OA[t][idx];
      RotT rt; rt.a = a; rt.mnx = 1e18; rt.mxx = -1e18; rt.mny = 1e18; rt.mxy = -1e18;
      D co = cos(a), si = sin(a);
      rt.pts.resize(m);
      for (int i = 0; i < m; i++) {
        D px = co * T[t].v[i].x - si * T[t].v[i].y, py = si * T[t].v[i].x + co * T[t].v[i].y;
        rt.pts[i] = {px, py};
        rt.mnx = min(rt.mnx, px); rt.mxx = max(rt.mxx, px);
        rt.mny = min(rt.mny, py); rt.mxy = max(rt.mxy, py);
      }
      if (idx == 0) { T[t].w0 = rt.mxx - rt.mnx; T[t].h0 = rt.mxy - rt.mny; }
      detectPockets(rt);
      for (const Pocket& pk : rt.pockets) if (t < 64) maxPocketR[t] = max(maxPocketR[t], pk.r);
      OAT[t].push_back(move(rt));
    }
  }
  hostGuest.assign(NT, -1);
  for (int h = 0; h < NT; h++) {
    if (T[h].circle || h >= 64 || maxPocketR[h] < 10.0) continue;
    D bestR = -1;
    for (int g = 0; g < NT; g++) {
      if (!T[g].circle) continue;
      if (T[g].r + GG + 0.5 <= maxPocketR[h] && T[g].r > bestR) { bestR = T[g].r; hostGuest[h] = g; }
    }
  }
  hasSmallTypes = false; hasHostGuest = false; globalUseNudge = false;
  for (int i = 0; i < NT; i++) {
    if (T[i].isSmall) hasSmallTypes = true;
    if (T[i].circle || T[i].v.size() >= 128) globalUseNudge = true;
    if (hostGuest[i] >= 0 && T[hostGuest[i]].r >= 35.0) hasHostGuest = true;
  }
}

// ======================= PILLAR 1: 64-BIT BITBOARD RASTERIZER =======================
struct RMask {
  int w = 0, h = 0, nw = 0;
  D ox = 0, oy = 0; // offset from piece origin to mask (0,0) in mm
  vector<uint64_t> bits; // h * nw words
  vector<int> nonEmptyRows; // rows with at least 1 bit set
};

struct BitboardBank {
  D cell = 6.0;
  D pad = 0.6;
  vector<vector<RMask>> masks; // masks[t][oi] for oi in 0..maxOI-1

  void buildBank(D cellSz, D padMm, int maxRotPerType = 8) {
    cell = cellSz;
    pad = padMm;
    masks.assign(NT, {});
    for (int t = 0; t < NT; t++) {
      int nr = min<int>(maxRotPerType, (int)OAT[t].size());
      masks[t].resize(nr);
      for (int oi = 0; oi < nr; oi++) {
        const RotT& rt = OAT[t][oi];
        RMask& mk = masks[t][oi];
        D x0 = rt.mnx - pad, y0 = rt.mny - pad;
        D x1 = rt.mxx + pad, y1 = rt.mxy + pad;
        mk.ox = -x0;
        mk.oy = -y0;
        mk.w = max(1, (int)ceil((x1 - x0) / cell));
        mk.h = max(1, (int)ceil((y1 - y0) / cell));
        mk.nw = (mk.w + 63) / 64;
        mk.bits.assign((size_t)mk.h * mk.nw, 0ULL);
        D pad2 = pad * pad;
        for (int gy = 0; gy < mk.h; gy++) {
          D py = y0 + (gy + 0.5) * cell;
          bool rowHas = false;
          for (int gx = 0; gx < mk.w; gx++) {
            D px = x0 + (gx + 0.5) * cell;
            bool hit = false;
            if (T[t].circle) {
              D rr = T[t].r + pad;
              hit = (px * px + py * py <= rr * rr);
            } else {
              if (inside(px, py, rt.pts)) {
                hit = true;
              } else {
                int m = (int)rt.pts.size();
                for (int k = 0; k < m; k++) {
                  const P& a = rt.pts[k], &b = rt.pts[k + 1 == m ? 0 : k + 1];
                  if (ptseg2(px, py, a.x, a.y, b.x, b.y) <= pad2) { hit = true; break; }
                }
              }
            }
            if (hit) {
              mk.bits[(size_t)gy * mk.nw + (gx >> 6)] |= (1ULL << (gx & 63));
              rowHas = true;
            }
          }
          if (rowHas) mk.nonEmptyRows.push_back(gy);
        }
      }
    }
  }
};

static BitboardBank g_bbTight, g_bbSafe;

// ======================= PER-THREAD SOLVER CONTEXT (LOCK-FREE) =======================
struct SolverCtx {
  D FW = 0, FH_loc = 0, LT_loc = 0;
  mt19937_64 rng;
  vector<Pc> pcs;
  vector<vector<pair<int, D>>> col;
  unordered_map<long long, float> Wt;

  static const int GX = 24, GY = 6;
  vector<int> gCells[GX * GY];
  D gMaxW = 12000.0;
  vector<int> gVis;
  int gStamp = 0;

  D curMaxX = 0;
  vector<Pocket> pocketSeeds;
  D wTop = 0.14, wFront = 1.60, wContact = 210, wSize = 1.55, wWave = 180.0, pWin = 0.72;
  int ORDER_MODE = 0;   // 0: area, 1: set-wave, 2: rad*sz, 3: host-guest
  int ORIENT_MODE = 0;  // 0: all, 1: horizontal (0/180), 2: vertical (90/270)
  D ORDER_NOISE = 0.0;
  D ABORT_R = 1.13;
  bool useNudge = false;

  SolverCtx(uint64_t seed, D stripL, D stripH) : FW(stripL), FH_loc(stripH), LT_loc(stripL) {
    rng.seed(seed);
    useNudge = globalUseNudge;
  }

  inline D urand() { return uniform_real_distribution<D>(0, 1)(rng); }
  inline D nrand() { return normal_distribution<D>(0, 1)(rng); }

  inline void build(Pc& c, int t, D x, D y, D a) const {
    c.t = t; c.a = a;
    if (T[t].circle) {
      D r = T[t].r; c.w.clear();
      D lo = r, hi = FW - r; x = (lo > hi) ? (lo + hi) / 2 : min(max(x, lo), hi);
      lo = r; hi = FH_loc - r; y = (lo > hi) ? (lo + hi) / 2 : min(max(y, lo), hi);
      c.x = x; c.y = y; c.x0 = x - r; c.x1 = x + r; c.y0 = y - r; c.y1 = y + r;
      return;
    }
    const auto& v = T[t].v; int m = (int)v.size(); c.w.resize(m);
    D co = cos(a), si = sin(a), mnx = 1e18, mxx = -1e18, mny = 1e18, mxy = -1e18;
    for (int i = 0; i < m; i++) {
      D px = co * v[i].x - si * v[i].y, py = si * v[i].x + co * v[i].y;
      c.w[i] = {px, py};
      mnx = min(mnx, px); mxx = max(mxx, px); mny = min(mny, py); mxy = max(mxy, py);
    }
    D lo = -mnx, hi = FW - mxx; x = (lo > hi) ? (lo + hi) / 2 : min(max(x, lo), hi);
    lo = -mny; hi = FH_loc - mxy; y = (lo > hi) ? (lo + hi) / 2 : min(max(y, lo), hi);
    c.x = x; c.y = y;
    for (auto& p : c.w) { p.x += x; p.y += y; }
    c.x0 = mnx + x; c.x1 = mxx + x; c.y0 = mny + y; c.y1 = mxy + y;
  }

  inline void buildIdx(Pc& c, int t, int oi, D x, D y) const {
    const RotT& rt = OAT[t][oi];
    c.t = t; c.a = rt.a;
    D lo = -rt.mnx, hi = FW - rt.mxx; x = (lo > hi) ? (lo + hi) / 2 : min(max(x, lo), hi);
    lo = -rt.mny; hi = FH_loc - rt.mxy; y = (lo > hi) ? (lo + hi) / 2 : min(max(y, lo), hi);
    c.x = x; c.y = y; c.x0 = rt.mnx + x; c.x1 = rt.mxx + x; c.y0 = rt.mny + y; c.y1 = rt.mxy + y;
    if (T[t].circle) { c.w.clear(); return; }
    int m = (int)rt.pts.size(); c.w.resize(m);
    for (int i = 0; i < m; i++) c.w[i] = {rt.pts[i].x + x, rt.pts[i].y + y};
  }

  inline void gridClear(D maxW) {
    gMaxW = max(maxW, LT_loc * 1.8);
    for (int i = 0; i < GX * GY; i++) gCells[i].clear();
  }
  inline void gridAdd(int idx) {
    const Pc& c = pcs[idx];
    if (c.x1 < -1e8) return;
    int x0 = max(0, min(GX - 1, (int)(c.x0 * GX / gMaxW)));
    int x1 = max(0, min(GX - 1, (int)(c.x1 * GX / gMaxW)));
    int y0 = max(0, min(GY - 1, (int)(c.y0 * GY / FH_loc)));
    int y1 = max(0, min(GY - 1, (int)(c.y1 * GY / FH_loc)));
    for (int gx = x0; gx <= x1; gx++)
      for (int gy = y0; gy <= y1; gy++)
        gCells[gx * GY + gy].push_back(idx);
  }
  inline void gridRebuild() {
    gridClear(FW);
    for (int i = 0; i < (int)pcs.size(); i++) gridAdd(i);
  }

  inline float getw(int i, int j) const {
    if (i > j) swap(i, j);
    auto it = Wt.find((long long)i * 100000 + j);
    return it == Wt.end() ? 1.f : it->second;
  }

  D evalPc(int i, const Pc& c, D cutoff) const {
    D s = 0; int N = (int)pcs.size();
    for (int j = 0; j < N; j++) {
      if (j == i) continue;
      const Pc& o = pcs[j];
      if (c.x1 + GG <= o.x0 || o.x1 + GG <= c.x0 || c.y1 + GG <= o.y0 || o.y1 + GG <= c.y0) continue;
      D p = pen(c, o);
      if (p > 0) { s += p * SC[c.t][o.t] * getw(i, j); if (s >= cutoff) return s; }
    }
    return s;
  }

  bool freeAt(const Pc& c) {
    if (gVis.size() < pcs.size()) gVis.resize(pcs.size() + 64, 0);
    int st = ++gStamp;
    int x0 = max(0, min(GX - 1, (int)((c.x0 - GG) * GX / gMaxW)));
    int x1 = max(0, min(GX - 1, (int)((c.x1 + GG) * GX / gMaxW)));
    int y0 = max(0, min(GY - 1, (int)((c.y0 - GG) * GY / FH_loc)));
    int y1 = max(0, min(GY - 1, (int)((c.y1 + GG) * GY / FH_loc)));
    for (int gx = x0; gx <= x1; gx++) {
      for (int gy = y0; gy <= y1; gy++) {
        for (int j : gCells[gx * GY + gy]) {
          if (gVis[j] == st) continue;
          gVis[j] = st;
          const Pc& o = pcs[j];
          if (c.x1 + GG <= o.x0 || o.x1 + GG <= c.x0 || c.y1 + GG <= o.y0 || o.y1 + GG <= c.y0) continue;
          if (pen(c, o) > 0) return false;
        }
      }
    }
    return true;
  }

  void refine(int i, Pc& c, D& v) {
    D st = 25, as = 0.12; Pc n;
    while (st > 0.4 && v > 0) {
      if (now() > DEADLINE) return;
      bool imp = false;
      int nk = T[c.t].circle ? 4 : 6;
      for (int k = 0; k < nk; k++) {
        D dx = 0, dy = 0, da = 0;
        if (k == 0) dx = st; else if (k == 1) dx = -st;
        else if (k == 2) dy = st; else if (k == 3) dy = -st;
        else if (k == 4) da = as; else da = -as;
        build(n, c.t, c.x + dx, c.y + dy, c.a + da);
        D vv = evalPc(i, n, v);
        if (vv < v) { c = n; v = vv; imp = true; if (v <= 0) return; }
      }
      if (!imp) { st *= 0.5; as *= 0.5; }
    }
  }

  D rangle(int t) {
    if (T[t].circle) return 0.0;
    if (!EA[t].empty() && urand() < T[t].pOrth * 0.65) {
      D e = EA[t][rng() % EA[t].size()];
      return fmod(-e + (D)(rng() % 4) * M_PI / 2 + 8 * M_PI, 2 * M_PI);
    }
    return urand() * 2 * M_PI;
  }

  struct Cand { D v; Pc c; };
  void movePiece(int i, int NG, int NF) {
    Pc cur = pcs[i]; int t = cur.t; D sz = T[t].sz;
    D cv = evalPc(i, cur, 1e18);
    vector<Cand> top; top.push_back({cv, cur});
    auto consider = [&](const Pc& c) {
      D cut = top.size() < 3 ? 1e18 : top.back().v;
      D v = evalPc(i, c, cut);
      if (v < cut || top.size() < 3) {
        top.push_back({v, c});
        sort(top.begin(), top.end(), [](const Cand& a, const Cand& b) { return a.v < b.v; });
        if (top.size() > 3) top.pop_back();
      }
    };
    Pc c;
    for (int k = 0; k < NG; k++) {
      if ((k & 15) == 0 && now() > DEADLINE) return;
      build(c, t, urand() * FW, urand() * FH_loc, rangle(t));
      consider(c);
    }
    for (int k = 0; k < NF; k++) {
      if ((k & 15) == 0 && now() > DEADLINE) return;
      D s1 = (urand() < 0.5) ? sz * 0.35 : sz * 0.06;
      D a1 = (urand() < 0.4) ? 0.0 : ((urand() < 0.5) ? 0.6 : 0.1);
      build(c, t, cur.x + nrand() * s1, cur.y + nrand() * s1, cur.a + nrand() * a1);
      consider(c);
    }
    Cand bestc = top[0];
    for (auto& cd : top) {
      if (now() > DEADLINE) break;
      Pc cc = cd.c; D v = cd.v;
      refine(i, cc, v);
      if (v < bestc.v) { bestc.v = v; bestc.c = cc; }
    }
    int keepS = pcs[i].s;
    pcs[i] = bestc.c;
    pcs[i].s = keepS;
  }

  void removeCol(int i) {
    for (auto& pr : col[i]) {
      auto& l = col[pr.first];
      for (size_t k = 0; k < l.size(); k++)
        if (l[k].first == i) { l[k] = l.back(); l.pop_back(); break; }
    }
    col[i].clear();
  }
  void recompCol(int i) {
    removeCol(i); int N = (int)pcs.size();
    for (int j = 0; j < N; j++) {
      if (j == i) continue;
      const Pc& o = pcs[j], &c = pcs[i];
      if (c.x1 + GG <= o.x0 || o.x1 + GG <= c.x0 || c.y1 + GG <= o.y0 || o.y1 + GG <= c.y0) continue;
      D p = pen(c, o);
      if (p > 0) { col[i].push_back({j, p}); col[j].push_back({i, p}); }
    }
  }
  void allCol() {
    int N = (int)pcs.size();
    col.assign(N, {});
    for (int i = 0; i < N; i++)
      for (int j = i + 1; j < N; j++) {
        const Pc& a = pcs[i], &b = pcs[j];
        if (a.x1 + GG <= b.x0 || b.x1 + GG <= a.x0 || a.y1 + GG <= b.y0 || b.y1 + GG <= a.y0) continue;
        D p = pen(a, b);
        if (p > 0) { col[i].push_back({j, p}); col[j].push_back({i, p}); }
      }
  }

  bool continuousSep(int maxIters) {
    int N = (int)pcs.size();
    vector<D> fx(N), fy(N);
    for (int it = 0; it < maxIters; it++) {
      if (now() > DEADLINE) return false;
      bool any = false;
      fill(fx.begin(), fx.end(), 0.0); fill(fy.begin(), fy.end(), 0.0);
      for (int i = 0; i < N; i++) {
        for (auto& pr : col[i]) {
          int j = pr.first; if (i >= j) continue;
          any = true;
          D dx = pcs[i].x - pcs[j].x, dy = pcs[i].y - pcs[j].y;
          D d = hypot(dx, dy);
          if (d < 1e-6) { dx = 1.0; dy = 0.0; d = 1.0; }
          D push = min(pr.second * 0.65, 25.0);
          D ux = dx / d * push, uy = dy / d * push;
          fx[i] += ux; fy[i] += uy; fx[j] -= ux; fy[j] -= uy;
        }
      }
      if (!any) return true;
      for (int i = 0; i < N; i++) {
        if (fabs(fx[i]) + fabs(fy[i]) < 1e-7) continue;
        int keepS = pcs[i].s;
        Pc c; build(c, pcs[i].t, pcs[i].x + fx[i], pcs[i].y + fy[i], pcs[i].a);
        c.s = keepS; pcs[i] = c;
      }
      allCol();
    }
    for (int i = 0; i < N; i++) if (!col[i].empty()) return false;
    return true;
  }

  bool gls(double tlim, int maxNoImp, int NG, int NF) {
    Wt.clear(); allCol();
    if (DEADLINE - now() > 0.4 && continuousSep(20)) return true;
    D bestTot = 1e18; int noimp = 0; vector<Pc> bestP = pcs; double t0 = now();
    while (true) {
      D tot = 0; vector<int> cl;
      for (size_t i = 0; i < pcs.size(); i++)
        if (!col[i].empty()) {
          cl.push_back((int)i);
          for (auto& pr : col[i]) if ((int)i < pr.first) tot += pr.second * SC[pcs[i].t][pcs[pr.first].t];
        }
      if (cl.empty()) return true;
      if (tot < bestTot * 0.995) { bestTot = tot; noimp = 0; bestP = pcs; }
      else if (++noimp > maxNoImp) break;
      if (now() - t0 > tlim || now() > DEADLINE) break;
      shuffle(cl.begin(), cl.end(), rng);
      for (int i : cl) { if (now() > DEADLINE) break; if (col[i].empty()) continue; movePiece(i, NG, NF); recompCol(i); }
      D mx = 1e-9;
      for (size_t i = 0; i < pcs.size(); i++)
        for (auto& pr : col[i]) if ((int)i < pr.first) mx = max(mx, pr.second * SC[pcs[i].t][pcs[pr.first].t]);
      for (auto itw = Wt.begin(); itw != Wt.end(); ) {
        int a = (int)(itw->first / 100000), b = (int)(itw->first % 100000);
        bool c = false;
        for (auto& pr : col[a]) if (pr.first == b) { c = true; break; }
        if (!c) {
          itw->second = max(1.0f, itw->second * 0.95f);
          if (itw->second <= 1.001f) { itw = Wt.erase(itw); continue; }
        }
        ++itw;
      }
      for (size_t i = 0; i < pcs.size(); i++)
        for (auto& pr : col[i]) if ((int)i < pr.first) {
          D p = pr.second * SC[pcs[i].t][pcs[pr.first].t];
          long long key = (long long)i * 100000 + pr.first;
          float w = getw((int)i, pr.first) * (1.2f + 0.8f * (float)(p / mx));
          Wt[key] = min(w, 1e6f);
        }
    }
    pcs = bestP;
    return false;
  }

  bool slideDirIdx(Pc& c, int oi, D ux, D uy, D st0) {
    D st = st0; Pc n; bool moved = false;
    while (st > 0.4) {
      buildIdx(n, c.t, oi, c.x + ux * st, c.y + uy * st);
      if (fabs(n.x - c.x) + fabs(n.y - c.y) > 1e-9 && freeAt(n)) {
        c = n; moved = true; st = min(st * 2.0, 640.0); continue;
      }
      st *= 0.5;
    }
    return moved;
  }
  int angleIdxOf(int t, D a) const {
    for (size_t i = 0; i < OAT[t].size(); i++) {
      D d = fabs(OAT[t][i].a - a);
      if (min(d, 2 * M_PI - d) < 1e-6) return (int)i;
    }
    return -1;
  }
  bool slideDir(Pc& c, D ux, D uy, D st0) {
    int oi = angleIdxOf(c.t, c.a);
    if (oi >= 0) return slideDirIdx(c, oi, ux, uy, st0);
    D st = st0; Pc n; bool moved = false;
    while (st > 0.4) {
      build(n, c.t, c.x + ux * st, c.y + uy * st, c.a);
      if (fabs(n.x - c.x) + fabs(n.y - c.y) > 1e-9 && freeAt(n)) { c = n; moved = true; continue; }
      st *= 0.5;
    }
    return moved;
  }

  void compactPass() {
    vector<int> idx(pcs.size()); iota(idx.begin(), idx.end(), 0);
    sort(idx.begin(), idx.end(), [&](int a, int b) { return pcs[a].x0 < pcs[b].x0; });
    for (int i : idx) {
      if (now() > DEADLINE) break;
      Pc saved = pcs[i]; Pc c = saved;
      pcs[i].x0 = pcs[i].x1 = pcs[i].y0 = pcs[i].y1 = -1e9;
      D uy = (saved.y0 < FH_loc * 0.4) ? -1.0 : 1.0;
      for (int r = 0; r < 3; r++) { bool m = slideDir(c, -1, 0, 40); m |= slideDir(c, 0, uy, 40); if (!m) break; }
      c.s = saved.s; pcs[i] = c;
      if (fabs(c.x - saved.x) + fabs(c.y - saved.y) > 1e-9) gridRebuild();
    }
    gridRebuild();
  }

  D contactFrac(const Pc& c) {
    int tot = 0, hit = 0;
    if (gVis.size() < pcs.size()) gVis.resize(pcs.size() + 64, 0);
    int st = ++gStamp;
    vector<int> nb;
    int gx0 = max(0, min(GX - 1, (int)((c.x0 - 4) * GX / gMaxW)));
    int gx1 = max(0, min(GX - 1, (int)((c.x1 + 4) * GX / gMaxW)));
    int gy0 = max(0, min(GY - 1, (int)((c.y0 - 4) * GY / FH_loc)));
    int gy1 = max(0, min(GY - 1, (int)((c.y1 + 4) * GY / FH_loc)));
    for (int gx = gx0; gx <= gx1; gx++)
      for (int gy = gy0; gy <= gy1; gy++)
        for (int j : gCells[gx * GY + gy]) {
          if (gVis[j] == st) continue;
          gVis[j] = st;
          const Pc& o = pcs[j];
          if (c.x1 + 4 < o.x0 || o.x1 + 4 < c.x0 || c.y1 + 4 < o.y0 || o.y1 + 4 < c.y0) continue;
          nb.push_back(j);
        }
    const D R = GG + 2.5, R2 = R * R;
    if (T[c.t].circle) {
      D r = T[c.t].r;
      for (int k = 0; k < 16; k++) {
        D ang = 2 * M_PI * k / 16, px = c.x + r * cos(ang), py = c.y + r * sin(ang); tot++;
        bool h = (px <= 2.5 || py <= 2.5 || py >= FH_loc - 2.5);
        for (size_t q = 0; q < nb.size() && !h; q++) {
          const Pc& o = pcs[nb[q]];
          if (T[o.t].circle) { if (hypot(px - o.x, py - o.y) <= T[o.t].r + R) h = true; }
          else {
            if (px < o.x0 - R || px > o.x1 + R || py < o.y0 - R || py > o.y1 + R) continue;
            int n2 = (int)o.w.size();
            for (int e = 0; e < n2; e++) { const P& u = o.w[e], &v = o.w[(e + 1) % n2]; if (ptseg2(px, py, u.x, u.y, v.x, v.y) <= R2) { h = true; break; } }
          }
        }
        if (h) hit++;
      }
      return tot ? (D)hit / tot : 0;
    }
    int m = (int)c.w.size();
    for (int i = 0; i < m; i++) {
      const P& a = c.w[i], &b = c.w[(i + 1) % m];
      int ns = max(1, (int)(hypot(b.x - a.x, b.y - a.y) / 25));
      for (int k = 0; k < ns; k++) {
        D px = a.x + (b.x - a.x) * (k + 0.5) / ns, py = a.y + (b.y - a.y) * (k + 0.5) / ns; tot++;
        bool h = (px <= 2.5 || py <= 2.5 || py >= FH_loc - 2.5);
        for (size_t q = 0; q < nb.size() && !h; q++) {
          const Pc& o = pcs[nb[q]];
          if (T[o.t].circle) { if (hypot(px - o.x, py - o.y) <= T[o.t].r + R) h = true; }
          else {
            if (px < o.x0 - R || px > o.x1 + R || py < o.y0 - R || py > o.y1 + R) continue;
            int n2 = (int)o.w.size();
            for (int e = 0; e < n2; e++) { const P& u = o.w[e], &v = o.w[(e + 1) % n2]; if (ptseg2(px, py, u.x, u.y, v.x, v.y) <= R2) { h = true; break; } }
          }
        }
        if (h) hit++;
      }
    }
    return tot ? (D)hit / tot : 0;
  }

  inline int pickOrientIdx(int t) {
    if (T[t].circle) return 0;
    int sz = (int)OAT[t].size();
    int no = min(4, sz);
    if (ORIENT_MODE == 1 && sz >= 4 && urand() < 0.85) return (rng() & 1) ? 2 : 0; // Horizontal 0/180!
    if (ORIENT_MODE == 2 && sz >= 4 && urand() < 0.85) return (rng() & 1) ? 3 : 1; // Vertical 90/270!
    return (urand() < T[t].pOrth) ? (int)(rng() % no) : (int)(rng() % sz);
  }

  struct Plc { bool ok = false; Pc c; D score = 1e18; int oi = 0; };
  Plc bestForType(int t, int K, int setDelta) {
    Plc best; Pc c;
    bool small = T[t].isSmall;
    D wavePen = wWave * max(0, setDelta);

    auto nudgeFreeIdx = [&](Pc& c, int oi) -> bool {
      for (int step = 0; step < 3; step++) {
        if (gVis.size() < pcs.size()) gVis.resize(pcs.size() + 64, 0);
        int st = ++gStamp;
        int x0 = max(0, min(GX - 1, (int)((c.x0 - GG) * GX / gMaxW)));
        int x1 = max(0, min(GX - 1, (int)((c.x1 + GG) * GX / gMaxW)));
        int y0 = max(0, min(GY - 1, (int)((c.y0 - GG) * GY / FH_loc)));
        int y1 = max(0, min(GY - 1, (int)((c.y1 + GG) * GY / FH_loc)));
        D rx = 0, ry = 0, mp = 0;
        for (int gx = x0; gx <= x1; gx++)
          for (int gy = y0; gy <= y1; gy++)
            for (int j : gCells[gx * GY + gy]) {
              if (gVis[j] == st) continue;
              gVis[j] = st;
              const Pc& o = pcs[j];
              if (c.x1 + GG <= o.x0 || o.x1 + GG <= c.x0 || c.y1 + GG <= o.y0 || o.y1 + GG <= c.y0) continue;
              D p = pen(c, o);
              if (p > 0) {
                mp = max(mp, p);
                D dx = c.x - o.x, dy = c.y - o.y, d = hypot(dx, dy);
                if (d < 1e-6) { dx = urand() - 0.5; dy = urand() - 0.5; d = hypot(dx, dy) + 1e-6; }
                rx += (dx / d) * p; ry += (dy / d) * p;
              }
            }
        if (mp <= 0) return true;
        if (mp > T[t].sz * 0.75) return false;
        D rn = hypot(rx, ry); if (rn < 1e-9) return false;
        D mv = min(mp * 1.15 + 0.5, T[t].sz * 0.45);
        buildIdx(c, t, oi, c.x + rx / rn * mv, c.y + ry / rn * mv);
      }
      return freeAt(c);
    };

    auto evalCand = [&](int oi, D x, D y, bool slideDown, bool allowNudge = false, bool keepInPocket = false) {
      buildIdx(c, t, oi, x, y);
      if (!freeAt(c)) {
        if (!allowNudge || !nudgeFreeIdx(c, oi)) return;
      }
      if (keepInPocket) {
        D yPen = wTop * (slideDown ? c.y0 : (FH_loc - c.y1));
        D sc = c.x0 + yPen + wFront * max(0.0, c.x1 - curMaxX) - wSize * T[t].sz + wavePen - wContact * 1.2;
        if (sc < best.score) { best.score = sc; best.c = c; best.ok = true; best.oi = oi; }
      }
      D uy = slideDown ? -1.0 : 1.0;
      for (int r = 0; r < 3; r++) {
        bool m = slideDirIdx(c, oi, -1, 0, 40);
        m |= slideDirIdx(c, oi, 0, uy, 40);
        m |= slideDirIdx(c, oi, -0.7071, 0.7071 * uy, 24);
        if (!m) break;
      }
      D yPen = wTop * (slideDown ? c.y0 : (FH_loc - c.y1));
      D base = c.x0 + yPen + wFront * max(0.0, c.x1 - curMaxX) - wSize * T[t].sz + wavePen;
      if (base - wContact >= best.score) return;
      D q = contactFrac(c);
      D sc = base - wContact * q;
      if (sc < best.score) { best.score = sc; best.c = c; best.ok = true; best.oi = oi; }
    };

    // 1) Concave pocket probing
    if ((small || T[t].circle) && !pocketSeeds.empty()) {
      D needR = T[t].circle ? (T[t].r * 0.72) : (T[t].sz * 0.24);
      vector<int> matched;
      for (int idx = 0; idx < (int)pocketSeeds.size(); idx++)
        if (pocketSeeds[idx].r >= needR) matched.push_back(idx);
      if (!matched.empty()) {
        if (T[t].circle) {
          sort(matched.begin(), matched.end(), [&](int a, int b) { return pocketSeeds[a].x < pocketSeeds[b].x; });
          int np = min<int>(45, (int)matched.size());
          for (int p = 0; p < np; p++) {
            if ((p & 7) == 0 && now() > DEADLINE) return best;
            const Pocket& pk = pocketSeeds[matched[p]];
            evalCand(0, pk.x, pk.y, p % 2 == 1, true, pk.r >= T[t].r + GG);
          }
        } else {
          int np = min<int>(small ? 35 : 18, (int)matched.size());
          for (int p = 0; p < np; p++) {
            if ((p & 7) == 0 && now() > DEADLINE) return best;
            const Pocket& pk = pocketSeeds[matched[rng() % matched.size()]];
            evalCand(pickOrientIdx(t), pk.x, pk.y, p % 2 == 1, useNudge && p < 16);
          }
        }
      }
    }
    if (small) {
      int maxGx = max(1, min(GX, (int)(curMaxX * GX / gMaxW) + 1));
      for (int ctry = 0; ctry < 16; ctry++) {
        if ((ctry & 7) == 0 && now() > DEADLINE) return best;
        int gx = (int)(rng() % maxGx), gy = (int)(rng() % GY);
        if (gCells[gx * GY + gy].size() <= 2) {
          D px = (gx + urand()) * (gMaxW / GX), py = (gy + urand()) * (FH_loc / GY);
          evalCand(pickOrientIdx(t), px, py, ctry % 2 == 1, false);
        }
      }
    }
    // 1a) Hexagonal tangent circle seeding
    if (T[t].circle && !pcs.empty()) {
      int triesC = 0;
      for (int q = 0; q < 12 && triesC < 4; q++) {
        const Pc& o = pcs[rng() % pcs.size()];
        if (!T[o.t].circle) continue;
        triesC++;
        D dist = T[t].r + T[o.t].r + GG + 0.05;
        for (int h = 0; h < 6; h++) {
          D ang = h * M_PI / 3.0;
          evalCand(0, o.x + dist * cos(ang), o.y + dist * sin(ang), h >= 3, false);
        }
      }
    }
    // 1b) Frontier-slide probes respecting ORIENT_MODE
    {
      D fx = min(FW - 1.0, curMaxX + T[t].rad + 8.0);
      vector<int> fOis;
      if (T[t].circle) fOis = {0};
      else if (ORIENT_MODE == 1 && OAT[t].size() >= 4) fOis = {0, 2};
      else if (ORIENT_MODE == 2 && OAT[t].size() >= 4) fOis = {1, 3};
      else { int nFro = min<int>(4, (int)OAT[t].size()); for (int oi = 0; oi < nFro; oi++) fOis.push_back(oi); }
      for (int yi = 0; yi < 5; yi++) {
        if (now() > DEADLINE) return best;
        D fy = FH_loc * yi / 4.0;
        for (int oi : fOis) evalCand(oi, fx, fy, yi <= 2);
      }
    }

    int kEff = (!T[t].circle && T[t].v.size() >= 120) ? min(K, 36) : K;
    for (int k = 0; k < kEff; k++) {
      if ((k & 15) == 0 && now() > DEADLINE) break;
      int oi = pickOrientIdx(t);
      D x, y = urand() * FH_loc;
      if (!pcs.empty() && urand() < 0.30) {
        const Pc& o = pcs[rng() % pcs.size()];
        int side = k % 3;
        D pad = T[t].sz * 0.55 + GG + 2.0;
        if (side == 0) { x = o.x1 + pad; y = 0.5 * (o.y0 + o.y1) + (urand() - 0.5) * T[t].sz; }
        else if (side == 1) { x = 0.5 * (o.x0 + o.x1) + (urand() - 0.5) * T[t].sz; y = o.y1 + pad; }
        else { x = 0.5 * (o.x0 + o.x1) + (urand() - 0.5) * T[t].sz; y = o.y0 - pad; }
      } else if (curMaxX > 100.0 && urand() < (small ? 0.65 : 0.35)) {
        x = urand() * min(FW, curMaxX + 200.0);
      } else if (urand() < pWin) {
        x = max(0.0, curMaxX - 900) + urand() * (900 + 700);
      } else {
        x = urand() * FW;
      }
      evalCand(oi, x, y, k % 3 == 0);
    }
    if (best.ok && !T[t].circle) {
      const D das[4] = {-0.04, 0.04, -0.015, 0.015};
      for (D da : das) {
        if (now() > DEADLINE) break;
        Pc nc; build(nc, t, best.c.x, best.c.y, best.c.a + da);
        if (!freeAt(nc)) continue;
        D uy = (best.c.y0 < FH_loc * 0.4) ? -1.0 : 1.0;
        auto slideA = [&](D ux, D uy2) {
          D st = 16; Pc nn;
          while (st > 0.4) {
            build(nn, t, nc.x + ux * st, nc.y + uy2 * st, nc.a);
            if (fabs(nn.x - nc.x) + fabs(nn.y - nc.y) > 1e-9 && freeAt(nn)) { nc = nn; continue; }
            st *= 0.5;
          }
        };
        for (int r = 0; r < 2; r++) { slideA(-1, 0); slideA(0, uy); }
        D yPen = wTop * ((uy < 0) ? nc.y0 : (FH_loc - nc.y1));
        D sc = nc.x0 + yPen + wFront * max(0.0, nc.x1 - curMaxX) - wSize * T[t].sz + wavePen - wContact * contactFrac(nc);
        if (sc < best.score - 1e-6) { best.score = sc; best.c = nc; }
      }
    }
    return best;
  }

  void relocatePass(int rounds, int K2) {
    for (int r = 0; r < rounds; r++) {
      if (now() > DEADLINE) break;
      vector<int> idx(pcs.size()); iota(idx.begin(), idx.end(), 0);
      sort(idx.begin(), idx.end(), [&](int a, int b) { return pcs[a].x1 > pcs[b].x1; });
      bool improved = false;
      for (int q = 0; q < min<int>(8, (int)idx.size()) && !improved; q++) {
        if (now() > DEADLINE) break;
        int i = idx[q]; Pc saved = pcs[i]; int t = saved.t;
        pcs[i].x0 = pcs[i].x1 = pcs[i].y0 = pcs[i].y1 = -1e9;
        Pc best; bool ok = false; D bx = saved.x1 - 0.5; Pc c;
        if (!pocketSeeds.empty()) {
          D needR = T[t].circle ? (T[t].r * 0.72) : (T[t].sz * 0.24);
          int triesP = 0;
          for (size_t s = 0; s < min<size_t>(60, pocketSeeds.size()) && triesP < 35; s++) {
            const Pocket& pk = pocketSeeds[rng() % pocketSeeds.size()];
            if (pk.r < needR || pk.x >= bx) continue;
            triesP++;
            int oi = pickOrientIdx(t);
            buildIdx(c, t, oi, pk.x, pk.y);
            if (c.x1 >= bx || !freeAt(c)) continue;
            for (int rr = 0; rr < 3; rr++) { bool m = slideDirIdx(c, oi, -1, 0, 40); m |= slideDirIdx(c, oi, 0, (s % 2 ? -1.0 : 1.0), 40); if (!m) break; }
            if (c.x1 < bx) { bx = c.x1; best = c; ok = true; }
          }
        }
        for (int k = 0; k < K2; k++) {
          if ((k & 31) == 0 && now() > DEADLINE) break;
          int oi = pickOrientIdx(t);
          buildIdx(c, t, oi, urand() * bx, urand() * FH_loc);
          if (c.x1 >= bx || !freeAt(c)) continue;
          for (int rr = 0; rr < 3; rr++) { bool m = slideDirIdx(c, oi, -1, 0, 40); m |= slideDirIdx(c, oi, 0, (k % 2 ? -1.0 : 1.0), 40); if (!m) break; }
          if (c.x1 < bx) { bx = c.x1; best = c; ok = true; }
        }
        if (ok) { best.s = saved.s; pcs[i] = best; gridRebuild(); improved = true; }
        else pcs[i] = saved;
      }
      if (!improved) break;
    }
  }

  void randParams(bool div) {
    if (hasSmallTypes) {
      wTop = 0.12; wFront = 1.55; wContact = 210; wSize = 1.25; wWave = 180.0; pWin = 0.72;
      if (!div) return;
      wTop = 0.04 + 0.30 * urand(); wFront = 1.1 + 0.9 * urand(); wContact = 140 + 180 * urand();
      wSize = 0.8 + 1.1 * urand(); wWave = 60.0 + 220.0 * urand(); pWin = 0.50 + 0.30 * urand();
    } else {
      wTop = 0.14; wFront = 1.60; wContact = 210; wSize = 1.55; wWave = 0.0; pWin = 0.75;
      if (!div) return;
      wTop = 0.05 + 0.35 * urand(); wFront = 1.1 + 1.0 * urand(); wContact = 130 + 180 * urand();
      wSize = 1.1 + 0.8 * urand(); wWave = 0.0; pWin = 0.55 + 0.30 * urand();
    }
  }

  // ---- Continuous build (enhanced nest7) ----
  D buildSeq(int n, int K) {
    vector<pair<D, int>> seq;
    if (ORDER_MODE == 3) {
      vector<int> remQ(NT);
      for (int t = 0; t < NT; t++) remQ[t] = T[t].qty * n;
      vector<int> order(NT); iota(order.begin(), order.end(), 0);
      stable_sort(order.begin(), order.end(), [](int a, int b) { return T[a].area > T[b].area; });
      for (int t : order) {
        while (remQ[t] > 0) {
          seq.push_back({0.0, t}); remQ[t]--;
          int g = hostGuest[t];
          if (g >= 0 && remQ[g] > 0) { seq.push_back({0.0, g}); remQ[g]--; }
        }
      }
    } else {
      for (int t = 0; t < NT; t++)
        for (int q = 0; q < T[t].qty * n; q++) {
          D baseKey = (ORDER_MODE == 2) ? (T[t].rad * T[t].sz) : T[t].area;
          D key = baseKey * (ORDER_NOISE > 0 ? exp(ORDER_NOISE * nrand()) : 1.0);
          seq.push_back({key, t});
        }
      stable_sort(seq.begin(), seq.end(), [](const pair<D, int>& a, const pair<D, int>& b) { return a.first > b.first; });
    }
    vector<int> placed(NT, 0);
    for (size_t si = 0; si < seq.size(); si++) {
      if (now() > DEADLINE) return 1e18;
      int t = seq[si].second;
      Plc p = bestForType(t, K, 0);
      while (!p.ok) {
        FW += 300; gridRebuild();
        if (FW > LT_loc * 3) return 1e15;
        p = bestForType(t, K, 0);
        if (now() > DEADLINE) return 1e18;
      }
      p.c.s = placed[t] / T[t].qty; placed[t]++;
      int newIdx = (int)pcs.size(); pcs.push_back(p.c); gridAdd(newIdx); curMaxX = max(curMaxX, p.c.x1);
      if (!T[t].circle) {
        for (const Pocket& pk : OAT[t][p.oi].pockets)
          if (pocketSeeds.size() < 2500) pocketSeeds.push_back({p.c.x + pk.x, p.c.y + pk.y, pk.r});
      }
      if (ORDER_MODE == 3 && si + 1 < seq.size() && hostGuest[t] == seq[si + 1].second && !OAT[t][p.oi].pockets.empty()) {
        int g = seq[si + 1].second;
        for (const Pocket& pk : OAT[t][p.oi].pockets) {
          if (pk.r < T[g].r + GG) continue;
          Pc gc; buildIdx(gc, g, 0, p.c.x + pk.x, p.c.y + pk.y);
          if (freeAt(gc)) {
            gc.s = placed[g] / T[g].qty; placed[g]++;
            int gi = (int)pcs.size(); pcs.push_back(gc); gridAdd(gi); curMaxX = max(curMaxX, gc.x1);
            si++; break;
          }
        }
      }
      if (curMaxX > LT_loc * ABORT_R) return 1e15;
    }
    return extentOf(pcs);
  }

  D buildAll(int n, int K) {
    pcs.clear(); pocketSeeds.clear(); FW = LT_loc * 1.7; curMaxX = 0; gridClear(FW);
    if (ORDER_MODE != 1) return buildSeq(n, K);
    vector<int> rem(NT), placed(NT, 0); int left = 0;
    for (int t = 0; t < NT; t++) { rem[t] = T[t].qty * n; left += rem[t]; }
    while (left > 0) {
      if (now() > DEADLINE) return 1e18;
      if (curMaxX > LT_loc * ABORT_R) return 1e15;
      int minSet = n;
      for (int t = 0; t < NT; t++) if (rem[t] > 0) minSet = min(minSet, placed[t] / T[t].qty);
      Plc bp; int bt = -1;
      for (int t = 0; t < NT; t++) {
        if (!rem[t]) continue;
        int curSet = placed[t] / T[t].qty;
        Plc p = bestForType(t, K, curSet - minSet);
        if (p.ok && p.score < bp.score) { bp = p; bt = t; }
      }
      if (bt < 0) { FW += 300; gridRebuild(); continue; }
      bp.c.s = placed[bt] / T[bt].qty; placed[bt]++; rem[bt]--; left--;
      int newIdx = (int)pcs.size(); pcs.push_back(bp.c); gridAdd(newIdx); curMaxX = max(curMaxX, bp.c.x1);
      if (!T[bt].circle)
        for (const Pocket& pk : OAT[bt][bp.oi].pockets)
          if (pocketSeeds.size() < 2500) pocketSeeds.push_back({bp.c.x + pk.x, bp.c.y + pk.y, pk.r});
    }
    return extentOf(pcs);
  }

  // ---- Ultra-Fast 64-Bit Bitboard Constructive Placement + Exact Continuous Snap ----
  // orientPolicy: 0=Horiz(0,180), 1=Vert(90,270), 2=All4(0,90,180,270), 3=MultiAngle(up to 8)
  // scanPolicy: 0=BL(min x1, y asc), 1=BL-Top(min x1, y desc), 2=Lane(min y, then x), 3=Alt-Y(zigzag)
  bool bitboardBuildAndSnap(
      const BitboardBank& bank,
      int n,
      int orientPolicy,
      int scanPolicy,
      int orderPolicy, // 0=area, 1=maxDim, 2=height, 3=width, 4=noisyArea, 5=hostGuest
      D glsBudgetSec,
      D maxLenAllowed) {
    if (now() > DEADLINE) return false;
    D cell = bank.cell;
    int GW = (int)ceil((maxLenAllowed * 1.06) / cell) + 2;
    int GH = (int)floor(FH_loc / cell);
    if (GH < 2 || GW < 2) return false;
    int BW = (GW + 63) / 64 + 1;
    vector<uint64_t> board((size_t)GH * BW, 0ULL);

    auto collides = [&](const RMask& mk, int gx, int gy) -> bool {
      int wOff = gx >> 6;
      int sh = gx & 63;
      if (sh == 0) {
        for (int ry : mk.nonEmptyRows) {
          const uint64_t* br = &board[(size_t)(gy + ry) * BW + wOff];
          const uint64_t* mr = &mk.bits[(size_t)ry * mk.nw];
          for (int k = 0; k < mk.nw; k++) if (br[k] & mr[k]) return true;
        }
      } else {
        int rsh = 64 - sh;
        for (int ry : mk.nonEmptyRows) {
          const uint64_t* br = &board[(size_t)(gy + ry) * BW + wOff];
          const uint64_t* mr = &mk.bits[(size_t)ry * mk.nw];
          uint64_t carry = 0;
          for (int k = 0; k < mk.nw; k++) {
            uint64_t cur = mr[k];
            uint64_t shifted = (cur << sh) | carry;
            if (br[k] & shifted) return true;
            carry = cur >> rsh;
          }
          if (carry && (br[mk.nw] & carry)) return true;
        }
      }
      return false;
    };

    auto stamp = [&](const RMask& mk, int gx, int gy) {
      int wOff = gx >> 6;
      int sh = gx & 63;
      if (sh == 0) {
        for (int ry : mk.nonEmptyRows) {
          uint64_t* br = &board[(size_t)(gy + ry) * BW + wOff];
          const uint64_t* mr = &mk.bits[(size_t)ry * mk.nw];
          for (int k = 0; k < mk.nw; k++) br[k] |= mr[k];
        }
      } else {
        int rsh = 64 - sh;
        for (int ry : mk.nonEmptyRows) {
          uint64_t* br = &board[(size_t)(gy + ry) * BW + wOff];
          const uint64_t* mr = &mk.bits[(size_t)ry * mk.nw];
          uint64_t carry = 0;
          for (int k = 0; k < mk.nw; k++) {
            uint64_t cur = mr[k];
            br[k] |= (cur << sh) | carry;
            carry = cur >> rsh;
          }
          if (carry) br[mk.nw] |= carry;
        }
      }
    };

    // Build piece order
    vector<pair<D, int>> seq;
    seq.reserve(n * 32);
    if (orderPolicy == 5) {
      vector<int> remQ(NT);
      for (int t = 0; t < NT; t++) remQ[t] = T[t].qty * n;
      vector<int> ord(NT); iota(ord.begin(), ord.end(), 0);
      stable_sort(ord.begin(), ord.end(), [](int a, int b) { return T[a].area > T[b].area; });
      for (int t : ord) {
        while (remQ[t] > 0) {
          seq.push_back({0.0, t}); remQ[t]--;
          int g = hostGuest[t];
          if (g >= 0 && remQ[g] > 0) { seq.push_back({0.0, g}); remQ[g]--; }
        }
      }
    } else {
      for (int t = 0; t < NT; t++) {
        D k0 = T[t].area;
        if (orderPolicy == 1) k0 = max(T[t].w0, T[t].h0);
        else if (orderPolicy == 2) k0 = T[t].h0;
        else if (orderPolicy == 3) k0 = T[t].w0;
        for (int q = 0; q < T[t].qty * n; q++) {
          D key = (orderPolicy == 4) ? k0 * exp(0.18 * nrand()) : k0;
          seq.push_back({key, t});
        }
      }
      stable_sort(seq.begin(), seq.end(), [](const auto& a, const auto& b) { return a.first > b.first; });
    }

    // Track per-type last placement X to accelerate repeated identical pieces (huge speedup!)
    vector<int> placed(NT, 0);
    pcs.clear();
    pcs.reserve(seq.size());
    FW = maxLenAllowed * 1.06;

    int maxGridX = min(GW, (int)ceil(maxLenAllowed * 1.045 / cell));

    for (size_t si = 0; si < seq.size(); si++) {
      if ((si & 15) == 0 && now() > DEADLINE) return false;
      int t = seq[si].second;
      int nr = (int)bank.masks[t].size();
      vector<int> ois;
      if (T[t].circle || nr == 1) {
        ois = {0};
      } else if (orientPolicy == 0 && nr >= 4) {
        // Alternate 0 and 180 order for head-to-tail interlocking!
        if (placed[t] & 1) ois = {2, 0}; else ois = {0, 2};
      } else if (orientPolicy == 1 && nr >= 4) {
        if (placed[t] & 1) ois = {3, 1}; else ois = {1, 3};
      } else if (orientPolicy == 2 && nr >= 4) {
        if (placed[t] & 1) ois = {2, 0, 3, 1}; else ois = {0, 2, 1, 3};
      } else {
        for (int oi = 0; oi < nr; oi++) ois.push_back(oi);
      }

      int bestOi = -1, bestGx = 1e9, bestGy = 0, bestScore = 1e9;
      int yDir = (scanPolicy == 1 || (scanPolicy == 3 && (si & 1))) ? -1 : 1;

      for (int oi : ois) {
        const RMask& mk = bank.masks[t][oi];
        if (mk.h > GH || mk.w > maxGridX) continue;
        int limY = GH - mk.h;
        int limX = min(maxGridX - mk.w, (scanPolicy == 2) ? (maxGridX - mk.w) : (bestScore - mk.w));
        if (limX < 0) continue;

        if (scanPolicy == 2) {
          // Lane-fill: scan Y outer, X inner (fills horizontal rows tightly!)
          bool found = false;
          for (int gy = 0; gy <= limY && !found; gy++) {
            int xLim = min(limX, bestScore - mk.w);
            for (int gx = 0; gx <= xLim; gx++) {
              if (!collides(mk, gx, gy)) {
                int sc = gx + mk.w;
                if (sc < bestScore) { bestScore = sc; bestOi = oi; bestGx = gx; bestGy = gy; }
                found = true;
                break;
              }
            }
          }
        } else {
          // Bottom-Left: scan X outer, Y inner — first valid gx is globally minimal x1 for this oi!
          bool found = false;
          for (int gx = 0; gx <= limX && !found; gx++) {
            if (yDir > 0) {
              for (int gy = 0; gy <= limY; gy++) {
                if (!collides(mk, gx, gy)) {
                  int sc = gx + mk.w;
                  if (sc < bestScore) { bestScore = sc; bestOi = oi; bestGx = gx; bestGy = gy; }
                  found = true;
                  break;
                }
              }
            } else {
              for (int gy = limY; gy >= 0; gy--) {
                if (!collides(mk, gx, gy)) {
                  int sc = gx + mk.w;
                  if (sc < bestScore) { bestScore = sc; bestOi = oi; bestGx = gx; bestGy = gy; }
                  found = true;
                  break;
                }
              }
            }
          }
        }
      }

      if (bestOi < 0) return false;
      const RMask& mk = bank.masks[t][bestOi];
      stamp(mk, bestGx, bestGy);

      Pc c;
      D px = bestGx * cell + mk.ox;
      D py = bestGy * cell + mk.oy;
      buildIdx(c, t, bestOi, px, py);
      c.s = placed[t] / T[t].qty;
      placed[t]++;
      pcs.push_back(move(c));
    }

    // Exact Continuous Verification & Compaction into [0, maxLenAllowed] x [0, FH_loc]
    D ext = extentOf(pcs);
    if (ext <= maxLenAllowed + 1e-7 && allValidVec(pcs, maxLenAllowed, FH_loc)) {
      FW = maxLenAllowed;
      gridRebuild();
      compactPass();
      if (extentOf(pcs) <= maxLenAllowed + 1e-7 && allValidVec(pcs, maxLenAllowed, FH_loc)) return true;
    }

    // If slightly overhanging or slight grid touch, scale into maxLenAllowed & resolve with continuousSep + fast GLS
    if (ext > maxLenAllowed * 1.045) return false;
    FW = maxLenAllowed;
    if (ext > maxLenAllowed) {
      D ratio = maxLenAllowed / ext;
      for (auto& p : pcs) {
        Pc nc; build(nc, p.t, p.x * ratio, p.y, p.a); nc.s = p.s; p = move(nc);
      }
    }
    if (now() >= DEADLINE) return false;
    bool ok = gls(min(glsBudgetSec, DEADLINE - now()), 80, 35, 35);
    if (ok && extentOf(pcs) <= maxLenAllowed + 1e-7 && allValidVec(pcs, maxLenAllowed, FH_loc)) {
      gridRebuild();
      compactPass();
      if (extentOf(pcs) <= maxLenAllowed + 1e-7 && allValidVec(pcs, maxLenAllowed, FH_loc)) return true;
    }
    return false;
  }

  // ---- Sparrow-style Incremental Insertion into Existing Valid Layout ----
  bool tryInsertOn(const vector<Pc>& baseSol, int baseN, double tl) {
    if (baseSol.empty() || now() > DEADLINE) return false;
    pcs = baseSol;
    FW = LT_loc;
    curMaxX = extentOf(pcs);
    gridRebuild();
    pocketSeeds.clear();
    for (const auto& p : pcs) {
      if (!T[p.t].circle) {
        int oi = angleIdxOf(p.t, p.a);
        if (oi >= 0) {
          for (const Pocket& pk : OAT[p.t][oi].pockets)
            if (pocketSeeds.size() < 2500) pocketSeeds.push_back({p.x + pk.x, p.y + pk.y, pk.r});
        }
      }
    }
    vector<int> seq;
    for (int t = 0; t < NT; t++) for (int q = 0; q < T[t].qty; q++) seq.push_back(t);
    stable_sort(seq.begin(), seq.end(), [](int a, int b) { return T[a].area > T[b].area; });
    randParams(false); pWin = 0.2;
    vector<int> failed;
    for (int t : seq) {
      if (now() > DEADLINE) return false;
      Plc p = bestForType(t, 70, 0);
      if (p.ok) {
        p.c.s = baseN;
        int ni = (int)pcs.size();
        pcs.push_back(p.c);
        gridAdd(ni);
        curMaxX = max(curMaxX, p.c.x1);
      } else {
        failed.push_back(t);
      }
    }
    bool ok = failed.empty();
    if (!ok) {
      if (now() >= DEADLINE) return false;
      for (int t : failed) {
        Pc c; D a = OA[t][rng() % OA[t].size()];
        build(c, t, urand() * FW, urand() * FH_loc, a);
        c.s = baseN;
        pcs.push_back(c);
      }
      ok = gls(min(tl, DEADLINE - now()), 200, 55, 55);
    }
    if (ok && extentOf(pcs) <= LT_loc + 1e-7 && allValidVec(pcs, LT_loc, FH_loc)) {
      return true;
    }
    return false;
  }
};

// ======================= WORKER 0: BITBOARD FAST-START + SPARROW INSERTION =======================
static void workerBitboardAndInsert(uint64_t seed) {
  SolverCtx ctx(seed, LT, FH);
  // Step 1: Rapid multi-policy Bitboard sweep (binary search up from bestN)
  // Test horizontal (0), vertical (1), 4-orth (2), multi-angle (3) x orders x scan modes
  struct BBStrat { int orient, scan, order; bool safe; };
  vector<BBStrat> strats = {
    {0, 0, 0, false}, {0, 2, 0, false}, {2, 0, 0, false}, {1, 0, 0, false},
    {0, 0, 1, false}, {2, 0, 1, false}, {0, 3, 0, false}, {2, 3, 0, false},
    {3, 0, 0, false}, {0, 0, 2, false}, {1, 0, 3, false}, {2, 2, 0, false},
    {0, 0, 0, true},  {2, 0, 0, true},  {1, 0, 0, true},  {3, 0, 0, true},
    {0, 0, 5, false}, {2, 0, 5, false},
  };

  // First find a quick high starting n with the fastest strategy (binary search)
  {
    int lo = max(1, g_bestN.load() + 1), hi = U_BOUND;
    while (lo <= hi && now() < DEADLINE) {
      int mid = (lo + hi) / 2;
      bool hit = false;
      for (int si = 0; si < 4 && !hit && now() < DEADLINE; si++) {
        const auto& st = strats[si];
        if (ctx.bitboardBuildAndSnap(g_bbTight, mid, st.orient, st.scan, st.order, 0.8, LT)) {
          trySaveGlobal(ctx.pcs, mid, "BB-init");
          hit = true;
        }
      }
      if (hit) lo = mid + 1;
      else hi = mid - 1;
    }
  }

  // Step 2: Exhaust all deterministic Bitboard strategies targeting bestN + 1
  for (size_t si = 0; si < strats.size() && now() < DEADLINE && g_bestN.load() < U_BOUND; si++) {
    int target = g_bestN.load() + 1;
    const auto& st = strats[si];
    const BitboardBank& bk = st.safe ? g_bbSafe : g_bbTight;
    if (ctx.bitboardBuildAndSnap(bk, target, st.orient, st.scan, st.order, 1.8, LT)) {
      trySaveGlobal(ctx.pcs, target, "BB-sweep");
      // Keep climbing with this winning strategy!
      while (g_bestN.load() < U_BOUND && now() < DEADLINE) {
        int nextT = g_bestN.load() + 1;
        if (ctx.bitboardBuildAndSnap(bk, nextT, st.orient, st.scan, st.order, 2.2, LT)) {
          trySaveGlobal(ctx.pcs, nextT, "BB-climb");
        } else break;
      }
    }
  }

  // Step 3: Iterated Sparrow Insertion + Randomized Bitboard Perturbations until DEADLINE
  int iter = 0;
  while (now() < DEADLINE && g_bestN.load() < U_BOUND) {
    // 3a) Try inserting 1 more set into the current global best layout
    vector<Pc> snap; int curN = 0;
    {
      lock_guard<mutex> lk(g_saveMtx);
      curN = g_bestN.load();
      snap = g_bestPcs;
    }
    if (curN > 0 && !snap.empty()) {
      if (ctx.tryInsertOn(snap, curN, min(6.0, max(1.0, (DEADLINE - now()) * 0.25)))) {
        trySaveGlobal(ctx.pcs, curN + 1, "Sparrow-Ins");
        continue;
      }
    }
    // 3b) Randomized Bitboard order + orientation + GLS polish for bestN + 1
    int target = g_bestN.load() + 1;
    int op = iter % 4;
    int sp = (iter / 4) % 4;
    bool useSafe = (iter % 5 == 4);
    if (ctx.bitboardBuildAndSnap(useSafe ? g_bbSafe : g_bbTight, target, op, sp, 4, 2.8, LT)) {
      trySaveGlobal(ctx.pcs, target, "BB-IG");
    }
    iter++;
  }
}

// ======================= WORKER 1: PERIODIC STRIP TILING (m=2,3,4) + TILE-AND-TAIL =======================
static vector<Pc> tileCopies(const vector<Pc>& tile, int kSets, D tileLen, int m) {
  vector<Pc> full;
  full.reserve(tile.size() * m);
  D stride = tileLen + GG + 0.02;
  for (int c = 0; c < m; c++) {
    D dx = c * stride;
    for (const auto& p : tile) {
      Pc q = p;
      q.s = p.s + c * kSets;
      q.x += dx; q.x0 += dx; q.x1 += dx;
      for (auto& pt : q.w) pt.x += dx;
      full.push_back(move(q));
    }
  }
  return full;
}

static void workerPeriodicTiling(uint64_t seed) {
  // Small delay (0.3s) so Bitboard fast-start sets a realistic g_bestN first
  double waitUntil = min(DEADLINE, now() + 0.35);
  while (now() < waitUntil && g_bestN.load() == 0) this_thread::sleep_for(chrono::milliseconds(30));

  const int ms[3] = {2, 3, 4};
  int round = 0;
  while (now() < DEADLINE && g_bestN.load() < U_BOUND) {
    int curBest = g_bestN.load();
    int m = ms[round % 3];
    round++;
    if (curBest + 1 < m) continue;

    // Candidate tile set count k:
    // Case A: m * k >= curBest + 1 (exact periodic tiling, e.g. 2 * 11 = 22 > 21, 2 * 10 = 20 > 18)
    // Case B: m * k < curBest + 1 but leaves room for tail insertion (e.g. 2 * 10 + 1 = 21)
    int k = (curBest + 1 + m - 1) / m;
    D subL = (LT - (m - 1) * (GG + 0.02)) / m;
    if (subL < 50.0) continue;

    SolverCtx sub(seed + round * 997ULL, subL, FH);
    // Try Bitboard on the smaller sub-strip [0, subL] x [0, FH] (m^2 times faster!)
    bool solvedTile = false;
    int op = (round / 3) % 4;
    int ord = (round / 12) % 5;
    int sp = (round % 2) ? 0 : 2;
    if (sub.bitboardBuildAndSnap(g_bbTight, k, op, sp, ord, min(3.0, max(0.5, (DEADLINE - now()) * 0.2)), subL)) {
      solvedTile = true;
    }

    // Also try Continuous UCB1/Build + Compact + Relocate + GLS on the compact sub-strip!
    if (!solvedTile && now() < DEADLINE) {
      sub.ORDER_MODE = (round % 3 == 0 && hasHostGuest) ? 3 : (round % 2 == 0 ? 0 : 2);
      sub.ORIENT_MODE = (round % 3);
      sub.ORDER_NOISE = (round > 6) ? 0.12 : 0.0;
      sub.randParams(round > 3);
      D len = sub.buildAll(k, 80);
      if (len < 1e14 && now() < DEADLINE) {
        sub.compactPass();
        if (extentOf(sub.pcs) > subL && now() < DEADLINE) sub.relocatePass(120, 1200);
        len = extentOf(sub.pcs);
        if (len <= subL + 1e-7 && allValidVec(sub.pcs, subL, FH)) {
          solvedTile = true;
        } else if (len < subL * 1.055 && DEADLINE - now() > 0.8) {
          D cur = len, r = 0.012;
          while (cur > subL + 1e-7 && DEADLINE - now() > 0.4) {
            D Ln = max(subL, cur * (1.0 - r));
            D ratio = Ln / cur;
            vector<Pc> bk = sub.pcs; D bkCur = cur; sub.FW = Ln;
            for (auto& p : sub.pcs) { Pc c; sub.build(c, p.t, p.x * ratio, p.y, p.a); c.s = p.s; p = move(c); }
            if (sub.gls(min(5.0, max(0.05, DEADLINE - now())), 110, 45, 45)) {
              cur = extentOf(sub.pcs);
            } else {
              sub.pcs = move(bk); cur = bkCur; sub.FW = cur; r *= 0.5;
              if (r < 0.0005) break;
            }
          }
          if (cur <= subL + 1e-7 && allValidVec(sub.pcs, subL, FH)) solvedTile = true;
        }
      }
    }

    if (solvedTile) {
      D tileLen = extentOf(sub.pcs);
      if (m * tileLen + (m - 1) * (GG + 0.02) <= LT + 1e-7) {
        vector<Pc> full = tileCopies(sub.pcs, k, tileLen, m);
        int totalN = m * k;
        if (trySaveGlobal(full, totalN, "Periodic-Tile")) {
          // Hybrid Tile + Tail: try inserting +1 extra set into the remaining tail!
          SolverCtx tailCtx(seed + round * 1337ULL, LT, FH);
          while (totalN < U_BOUND && now() < DEADLINE) {
            if (tailCtx.tryInsertOn(full, totalN, min(4.0, max(0.5, (DEADLINE - now()) * 0.2)))) {
              full = tailCtx.pcs;
              totalN++;
              trySaveGlobal(full, totalN, "Tile+Tail");
            } else break;
          }
        }
      }
    }
  }
}

// ======================= WORKER 2 & 3: ENHANCED UCB1 BANDIT + CAVITY FILL + GLS =======================
static void workerUCB1(uint64_t seed, int K, int defaultOrientMode) {
  SolverCtx ctx(seed, LT, FH);
  struct Arm { int mode; int orient; D noise; bool div; D sum = 0; int cnt = 0; };
  vector<Arm> arms = {
    {0, defaultOrientMode, 0.0, false},
    {0, 1, 0.0, false}, // Horizontal 0/180
    {0, 2, 0.0, false}, // Vertical 90/270
    {3, 0, 0.0, false}, // Host-Guest cavity fill
    {0, 0, 0.12, true},
    {0, 1, 0.14, true},
    {2, 0, 0.0, false},
    {1, 0, 0.0, false},
    {1, 0, 0.0, true},
  };
  if (hasHostGuest) swap(arms[0], arms[3]);
  int totalPulls = 0;
  auto pickArm = [&]() -> int {
    for (size_t i = 0; i < arms.size(); i++) if (arms[i].cnt == 0) return (int)i;
    int bi = 0; D bv = -1e18;
    for (size_t i = 0; i < arms.size(); i++) {
      D v = arms[i].sum / arms[i].cnt + 0.06 * sqrt(2.0 * log((D)totalPulls + 1) / arms[i].cnt);
      if (v > bv) { bv = v; bi = (int)i; }
    }
    return bi;
  };
  auto applyArm = [&](int a) {
    ctx.ORDER_MODE = arms[a].mode;
    ctx.ORIENT_MODE = arms[a].orient;
    ctx.ORDER_NOISE = arms[a].noise;
    ctx.randParams(arms[a].div);
  };

  // Quick wait if g_bestN is still 0 (give Bitboard 0.25s head start)
  double wEnd = min(DEADLINE, now() + 0.25);
  while (now() < wEnd && g_bestN.load() == 0) this_thread::sleep_for(chrono::milliseconds(25));

  while (now() < DEADLINE && g_bestN.load() < U_BOUND) {
    int target = max(1, g_bestN.load() + 1);
    vector<Pc> bp; D bl = 1e18; int tries = 0;
    double tEnd = now() + max(4.0, (DEADLINE - now()) * 0.38);
    while ((now() < tEnd || tries < 1) && now() < DEADLINE && g_bestN.load() < target) {
      int a = pickArm();
      applyArm(a);
      int kUse = (arms[a].mode == 1) ? min(K, 55) : K;
      D len = ctx.buildAll(target, kUse);
      if (len >= 1e17) break;
      if (len < 1e14) {
        ctx.compactPass();
        if (extentOf(ctx.pcs) > LT && now() < DEADLINE) ctx.relocatePass(200, 2000);
        len = extentOf(ctx.pcs);
        if (len < bl) { bl = len; bp = ctx.pcs; }
      }
      D rew = (len < 1e14) ? min(1.15, LT / len) : 0.85;
      arms[a].sum += rew; arms[a].cnt++; totalPulls++; tries++;
      if (bl <= LT + 1e-7) break;
    }
    if (g_bestN.load() >= target) continue;
    if (bp.empty()) continue;

    ctx.pcs = move(bp);
    D cur = bl;
    bool ok = cur <= LT + 1e-7;
    if (!ok && bl < LT * 1.05 && DEADLINE - now() > 0.8) {
      D r = 0.01;
      while (cur > LT + 1e-7 && DEADLINE - now() > 0.4 && g_bestN.load() < target) {
        D Ln = max(LT, cur * (1.0 - r));
        D ratio = Ln / cur;
        vector<Pc> backup = ctx.pcs; D bk = cur; ctx.FW = Ln;
        for (auto& p : ctx.pcs) { Pc c; ctx.build(c, p.t, p.x * ratio, p.y, p.a); c.s = p.s; p = move(c); }
        bool g = ctx.gls(min(10.0, max(0.05, DEADLINE - now())), 120, 48, 48);
        if (g) cur = extentOf(ctx.pcs);
        else { ctx.pcs = move(backup); cur = bk; ctx.FW = cur; r *= 0.5; if (r < 0.0004) break; }
      }
      ok = cur <= LT + 1e-7;
    }
    if (ok) {
      trySaveGlobal(ctx.pcs, target, "UCB1-GLS");
    }
  }
}

int main(int argc, char** argv) {
  if (argc < 5) {
    fprintf(stderr, "usage: nest8 in.txt out.txt seconds seed [K=100] [threads=4]\n");
    return 1;
  }
  FILE* f = fopen(argv[1], "r");
  if (!f) return 1;
  D L, W;
  if (fscanf(f, "%lf %lf %d", &L, &W, &NT) != 3) { fclose(f); return 1; }
  LT = L; FH = W; T.resize(NT);
  for (int i = 0; i < NT; i++) {
    int circ, m;
    if (fscanf(f, "%d %d", &T[i].qty, &circ) != 2) { fclose(f); return 1; }
    T[i].circle = (circ != 0);
    if (circ) {
      D r; if (fscanf(f, "%lf", &r) != 1) { fclose(f); return 1; }
      T[i].r = r; T[i].area = M_PI * r * r; T[i].rad = r; T[i].sz = sqrt(T[i].area);
    } else {
      if (fscanf(f, "%d", &m) != 1) { fclose(f); return 1; }
      T[i].v.resize(m);
      for (auto& p : T[i].v) if (fscanf(f, "%lf %lf", &p.x, &p.y) != 2) { fclose(f); return 1; }
      D A = 0, r2 = 0;
      for (int k = 0; k < m; k++) {
        auto& a = T[i].v[k], &b = T[i].v[(k + 1) % m];
        A += a.x * b.y - a.y * b.x;
        r2 = max(r2, a.x * a.x + a.y * a.y);
      }
      T[i].area = fabs(A) / 2.0;
      T[i].rad = sqrt(r2);
      T[i].sz = sqrt(T[i].area);
    }
  }
  fclose(f);

  D tStart = now(), DT = atof(argv[3]);
  uint64_t baseSeed = (uint64_t)atoll(argv[4]);
  DEADLINE = tStart + max(0.6, DT - 0.5);
  OUT_PATH = argv[2];
  int K = argc > 5 ? atoi(argv[5]) : 100;
  int hw = (int)thread::hardware_concurrency();
  int nThreads = argc > 6 ? max(1, atoi(argv[6])) : max(1, min(4, hw > 0 ? hw : 4));

  SC.assign(NT, vector<D>(NT));
  for (int i = 0; i < NT; i++)
    for (int j = 0; j < NT; j++)
      SC[i][j] = pow(T[i].area * T[j].area, 0.25) / 10.0;

  EA.assign(NT, {});
  for (int i = 0; i < NT; i++) {
    int m = (int)T[i].v.size();
    if (T[i].circle) continue;
    for (int k = 0; k < m; k++) {
      auto& a = T[i].v[k], &b = T[i].v[(k + 1) % m];
      if (hypot(b.x - a.x, b.y - a.y) > 0.15 * T[i].sz)
        EA[i].push_back(atan2(b.y - a.y, b.x - a.x));
    }
  }

  initOA();
  ASET = 0;
  for (auto& t : T) ASET += t.qty * t.area;
  U_BOUND = ASET > 0 ? (int)(L * W / ASET) : 0;

  // Precompute 64-bit Bitboard masks (takes ~15-60ms once at startup!)
  D cell = max(3.5, max(L / 900.0, W / 240.0));
  g_bbTight.buildBank(cell, GG * 0.50 + cell * 0.12, 8);
  g_bbSafe.buildBank(cell, GG * 0.50 + cell * 0.55, 8);

  fprintf(stderr, "[nest8] L=%.0f W=%.0f NT=%d U=%d cell=%.2fmm threads=%d prep=%.2fs\n",
          L, W, NT, U_BOUND, cell, nThreads, now() - tStart);

  // Launch Multi-Paradigm Portfolio Threads
  vector<thread> pool;
  if (nThreads == 1) {
    workerBitboardAndInsert(baseSeed + 101);
  } else {
    pool.emplace_back(workerBitboardAndInsert, baseSeed + 101);
    if (nThreads >= 2) pool.emplace_back(workerPeriodicTiling, baseSeed + 202);
    if (nThreads >= 3) pool.emplace_back(workerUCB1, baseSeed + 303, K, 0);
    if (nThreads >= 4) pool.emplace_back(workerUCB1, baseSeed + 404, K, 1);
    for (int ti = 4; ti < nThreads; ti++) {
      pool.emplace_back(workerUCB1, baseSeed + 505 + ti * 131ULL, K, ti % 3);
    }
    for (auto& th : pool) th.join();
  }

  if (g_bestN.load() == 0) {
    FILE* f2 = fopen(OUT_PATH.c_str(), "w");
    if (f2) { fprintf(f2, "0 0\n"); fclose(f2); }
  }
  fprintf(stderr, "final n=%d (U=%d, util=%.2f%%) total=%.2fs\n",
          g_bestN.load(), U_BOUND, 100.0 * g_bestN.load() * ASET / (L * W), now() - tStart);
  return 0;
}
