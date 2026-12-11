// Demo_ver_4 GPU (nest_gpu.cu): CUDA-accelerated 2D Nesting Solver for Google Colab T4 GPU
// Compile on Colab T4:  nvcc -O3 -arch=sm_75 nest_gpu.cu -o nest_gpu
// Compile CPU fallback: g++ -std=c++17 -O3 -x c++ nest_gpu.cu -o nest_gpu_cpu
#ifndef _USE_MATH_DEFINES
#define _USE_MATH_DEFINES
#endif
#include <algorithm>
#include <chrono>
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <numeric>
#include <random>
#include <string>
#include <unordered_map>
#include <utility>
#include <vector>

#ifdef __CUDACC__
#include <cuda_runtime.h>
#define HD __host__ __device__
#else
#define HD
#endif

using namespace std;
typedef double D;

static const int MAX_VERTS = 260;
static const int MAX_PCS   = 1200;
static const int MAX_VPOOL = MAX_PCS * 96; // Up to 115k vertices total on GPU
static const D GAP = 1.0, MARG = 0.001, GG = GAP + MARG;

struct P { D x, y; };
struct Type {
  vector<P> v;
  D area, rad, sz, r, pOrth;
  int qty;
  bool circle, isSmall;
};
struct Pc {
  int t = 0, s = 0, oi = 0;
  D x = 0, y = 0, a = 0;
  vector<P> w;
  D x0 = 0, y0 = 0, x1 = 0, y1 = 0;
};
struct RotT {
  D a, mnx, mxx, mny, mxy;
  vector<P> pts;
  vector<P> pockets;
};

static int NT;
static vector<Type> T;
static D FW, FH, LT;
static mt19937_64 rng;
static D urand() { return uniform_real_distribution<D>(0, 1)(rng); }
static D nrand() { return normal_distribution<D>(0, 1)(rng); }
static double now() {
  return chrono::duration<double>(chrono::steady_clock::now().time_since_epoch()).count();
}
static double DEADLINE;

// ===================== SHARED HOST/DEVICE GEOMETRY =====================
HD static inline D d_ptseg2(D px, D py, D ax, D ay, D bx, D by) {
  D dx = bx - ax, dy = by - ay, l = dx * dx + dy * dy;
  D t = (l > 0.0) ? ((px - ax) * dx + (py - ay) * dy) / l : 0.0;
  t = (t < 0.0) ? 0.0 : ((t > 1.0) ? 1.0 : t);
  D qx = ax + t * dx - px, qy = ay + t * dy - py;
  return qx * qx + qy * qy;
}

HD static inline D d_orient(D px, D py, D qx, D qy, D rx, D ry) {
  return (qx - px) * (ry - py) - (qy - py) * (rx - px);
}

HD static bool d_inside_arr(D px, D py, const D* vx, const D* vy, int n) {
  bool in = false;
  for (int i = 0, j = n - 1; i < n; j = i++) {
    D xi = vx[i], yi = vy[i], xj = vx[j], yj = vy[j];
    if ((yi > py) != (yj > py) && px < (xj - xi) * (py - yi) / (yj - yi) + xi)
      in = !in;
  }
  return in;
}

HD static D d_pen_raw(
    bool ca, D ax, D ay, D ar, const D* avx, const D* avy, int am, D ax0, D ay0, D ax1, D ay1,
    bool cb, D bx, D by, D br, const D* bvx, const D* bvy, int bm, D bx0, D by0, D bx1, D by1) {
  if (ax1 + GG <= bx0 || bx1 + GG <= ax0 || ay1 + GG <= by0 || by1 + GG <= ay0) return 0.0;
  if (ca && cb) {
    D d = hypot(ax - bx, ay - by) - ar - br;
    return (d >= GG) ? 0.0 : (GG - d);
  }
  if (ca || cb) {
    D cx = ca ? ax : bx, cy = ca ? ay : by, cr = ca ? ar : br;
    const D* qvx = ca ? bvx : avx;
    const D* qvy = ca ? bvy : avy;
    int qm = ca ? bm : am;
    D d2 = 1e18;
    for (int j = 0; j < qm; j++) {
      int jn = (j + 1 == qm) ? 0 : j + 1;
      D e = d_ptseg2(cx, cy, qvx[j], qvy[j], qvx[jn], qvy[jn]);
      if (e < d2) d2 = e;
    }
    D d = sqrt(d2);
    if (d_inside_arr(cx, cy, qvx, qvy, qm)) return GG + cr + d;
    D gap = d - cr;
    return (gap >= GG) ? 0.0 : (GG - gap);
  }
  D rx0 = (ax0 > bx0 ? ax0 : bx0) - GG;
  D rx1 = (ax1 < bx1 ? ax1 : bx1) + GG;
  D ry0 = (ay0 > by0 ? ay0 : by0) - GG;
  D ry1 = (ay1 < by1 ? ay1 : by1) + GG;

  D best2 = 1e18;
  bool cross = false;
  for (int i = 0; i < am; i++) {
    int in = (i + 1 == am) ? 0 : i + 1;
    D p1x = avx[i], p1y = avy[i], p2x = avx[in], p2y = avy[in];
    if ((p1x > p2x ? p1x : p2x) < rx0 || (p1x < p2x ? p1x : p2x) > rx1 ||
        (p1y > p2y ? p1y : p2y) < ry0 || (p1y < p2y ? p1y : p2y) > ry1) continue;
    for (int j = 0; j < bm; j++) {
      int jn = (j + 1 == bm) ? 0 : j + 1;
      D q1x = bvx[j], q1y = bvy[j], q2x = bvx[jn], q2y = bvy[jn];
      if ((q1x > q2x ? q1x : q2x) < rx0 || (q1x < q2x ? q1x : q2x) > rx1 ||
          (q1y > q2y ? q1y : q2y) < ry0 || (q1y < q2y ? q1y : q2y) > ry1) continue;
      D d1 = d_orient(q1x, q1y, q2x, q2y, p1x, p1y);
      D d2 = d_orient(q1x, q1y, q2x, q2y, p2x, p2y);
      D d3 = d_orient(p1x, p1y, p2x, p2y, q1x, q1y);
      D d4 = d_orient(p1x, p1y, p2x, p2y, q2x, q2y);
      if (((d1 > 0 && d2 < 0) || (d1 < 0 && d2 > 0)) &&
          ((d3 > 0 && d4 < 0) || (d3 < 0 && d4 > 0))) {
        cross = true;
        break;
      }
      D e1 = d_ptseg2(p1x, p1y, q1x, q1y, q2x, q2y);
      D e2 = d_ptseg2(p2x, p2y, q1x, q1y, q2x, q2y);
      D e3 = d_ptseg2(q1x, q1y, p1x, p1y, p2x, p2y);
      D e4 = d_ptseg2(q2x, q2y, p1x, p1y, p2x, p2y);
      D em = e1 < e2 ? e1 : e2;
      if (e3 < em) em = e3;
      if (e4 < em) em = e4;
      if (em < best2) best2 = em;
    }
    if (cross) break;
  }
  bool ov = cross;
  if (!ov) {
    if (ax0 >= bx0 && ax1 <= bx1 && ay0 >= by0 && ay1 <= by1 && d_inside_arr(avx[0], avy[0], bvx, bvy, bm)) ov = true;
    else if (bx0 >= ax0 && bx1 <= ax1 && by0 >= ay0 && by1 <= ay1 && d_inside_arr(bvx[0], bvy[0], avx, avy, am)) ov = true;
  }
  if (ov) {
    D dep = 0.0;
    for (int i = 0; i < am; i++) {
      if (avx[i] < bx0 || avx[i] > bx1 || avy[i] < by0 || avy[i] > by1) continue;
      if (!d_inside_arr(avx[i], avy[i], bvx, bvy, bm)) continue;
      D md2 = 1e18;
      for (int j = 0; j < bm; j++) {
        int jn = (j + 1 == bm) ? 0 : j + 1;
        D e = d_ptseg2(avx[i], avy[i], bvx[j], bvy[j], bvx[jn], bvy[jn]);
        if (e < md2) md2 = e;
      }
      D sd = sqrt(md2);
      if (sd > dep) dep = sd;
    }
    for (int j = 0; j < bm; j++) {
      if (bvx[j] < ax0 || bvx[j] > ax1 || bvy[j] < ay0 || bvy[j] > ay1) continue;
      if (!d_inside_arr(bvx[j], bvy[j], avx, avy, am)) continue;
      D md2 = 1e18;
      for (int i = 0; i < am; i++) {
        int in = (i + 1 == am) ? 0 : i + 1;
        D e = d_ptseg2(bvx[j], bvy[j], avx[i], avy[i], avx[in], avy[in]);
        if (e < md2) md2 = e;
      }
      D sd = sqrt(md2);
      if (sd > dep) dep = sd;
    }
    D owx = (ax1 < bx1 ? ax1 : bx1) - (ax0 > bx0 ? ax0 : bx0);
    D owy = (ay1 < by1 ? ay1 : by1) - (ay0 > by0 ? ay0 : by0);
    D ow = owx < owy ? owx : owy;
    return GG + dep + 0.1 * (ow > 0.0 ? ow : 0.0);
  }
  if (best2 < GG * GG) return GG - sqrt(best2);
  return 0.0;
}

#ifdef __CUDACC__
// ===================== CUDA DEVICE KERNEL (PARALLEL CANDIDATE SEARCH) =====================
struct GpuPlacedView {
  int n_pcs;
  int* d_circ;
  D *d_cx, *d_cy, *d_cr;
  D *d_x0, *d_y0, *d_x1, *d_y1;
  int *d_vstart, *d_vlen;
  D *d_vx, *d_vy;
};

__device__ bool gpu_free_at(
    const GpuPlacedView& pv, bool cand_circ, D cx, D cy, D cr,
    const D* cvx, const D* cvy, int cm, D x0, D y0, D x1, D y1) {
  for (int j = 0; j < pv.n_pcs; j++) {
    if (x1 + GG <= pv.d_x0[j] || pv.d_x1[j] + GG <= x0 ||
        y1 + GG <= pv.d_y0[j] || pv.d_y1[j] + GG <= y0) continue;
    D p = d_pen_raw(
        cand_circ, cx, cy, cr, cvx, cvy, cm, x0, y0, x1, y1,
        pv.d_circ[j] != 0, pv.d_cx[j], pv.d_cy[j], pv.d_cr[j],
        pv.d_vx + pv.d_vstart[j], pv.d_vy + pv.d_vstart[j], pv.d_vlen[j],
        pv.d_x0[j], pv.d_y0[j], pv.d_x1[j], pv.d_y1[j]);
    if (p > 0.0) return false;
  }
  return true;
}

__global__ void kEvalCandidates(
    GpuPlacedView pv,
    int n_cands,
    const int* c_oi, const D* c_in_x, const D* c_in_y, const int* c_slide_down,
    bool cand_circ, D cand_r, D cand_sz,
    const D* rot_mnx, const D* rot_mxx, const D* rot_mny, const D* rot_mxy,
    const int* rot_vstart, const int* rot_vlen, const D* rot_vx, const D* rot_vy,
    D fw, D fh, D curMaxX, D wTop, D wFront, D wContact, D wSize, D wavePen,
    int* out_ok, D* out_score, D* out_x, D* out_y) {
  int k = blockIdx.x * blockDim.x + threadIdx.x;
  if (k >= n_cands) return;

  int oi = c_oi[k];
  D mnx = rot_mnx[oi], mxx = rot_mxx[oi], mny = rot_mny[oi], mxy = rot_mxy[oi];
  D lo_x = -mnx, hi_x = fw - mxx;
  D lo_y = -mny, hi_y = fh - mxy;
  D x = (lo_x > hi_x) ? 0.5 * (lo_x + hi_x) : min(max(c_in_x[k], lo_x), hi_x);
  D y = (lo_y > hi_y) ? 0.5 * (lo_y + hi_y) : min(max(c_in_y[k], lo_y), hi_y);

  D lv_x[MAX_VERTS], lv_y[MAX_VERTS];
  int cm = cand_circ ? 0 : rot_vlen[oi];
  int rvs = cand_circ ? 0 : rot_vstart[oi];

  auto build_local = [&](D& tx, D& ty, D& bx0, D& by0, D& bx1, D& by1) {
    tx = (lo_x > hi_x) ? 0.5 * (lo_x + hi_x) : min(max(tx, lo_x), hi_x);
    ty = (lo_y > hi_y) ? 0.5 * (lo_y + hi_y) : min(max(ty, lo_y), hi_y);
    bx0 = mnx + tx; bx1 = mxx + tx; by0 = mny + ty; by1 = mxy + ty;
    for (int i = 0; i < cm; i++) {
      lv_x[i] = rot_vx[rvs + i] + tx;
      lv_y[i] = rot_vy[rvs + i] + ty;
    }
  };

  D x0, y0, x1, y1;
  build_local(x, y, x0, y0, x1, y1);
  if (!gpu_free_at(pv, cand_circ, x, y, cand_r, lv_x, lv_y, cm, x0, y0, x1, y1)) {
    out_ok[k] = 0;
    out_score[k] = 1e18;
    return;
  }

  D uy = c_slide_down[k] ? -1.0 : 1.0;
  for (int r = 0; r < 3; r++) {
    bool moved = false;
    D st = 40.0;
    while (st > 0.4) {
      D nx = x - st, ny = y, nx0, ny0, nx1, ny1;
      build_local(nx, ny, nx0, ny0, nx1, ny1);
      if (fabs(nx - x) > 1e-9 &&
          gpu_free_at(pv, cand_circ, nx, ny, cand_r, lv_x, lv_y, cm, nx0, ny0, nx1, ny1)) {
        x = nx; y = ny; x0 = nx0; y0 = ny0; x1 = nx1; y1 = ny1; moved = true;
      } else { st *= 0.5; }
    }
    st = 40.0;
    while (st > 0.4) {
      D nx = x, ny = y + uy * st, nx0, ny0, nx1, ny1;
      build_local(nx, ny, nx0, ny0, nx1, ny1);
      if (fabs(ny - y) > 1e-9 &&
          gpu_free_at(pv, cand_circ, nx, ny, cand_r, lv_x, lv_y, cm, nx0, ny0, nx1, ny1)) {
        x = nx; y = ny; x0 = nx0; y0 = ny0; x1 = nx1; y1 = ny1; moved = true;
      } else { st *= 0.5; }
    }
    if (!moved) break;
  }
  build_local(x, y, x0, y0, x1, y1);

  // Fast contact fraction on GPU
  int tot = 0, hit = 0;
  const D R = GG + 2.5, R2 = R * R;
  if (cand_circ) {
    for (int i = 0; i < 12; i++) {
      D ang = 2.0 * M_PI * i / 12.0;
      D px = x + cand_r * cos(ang), py = y + cand_r * sin(ang);
      tot++;
      bool h = (px <= 2.5 || py <= 2.5 || py >= fh - 2.5);
      for (int j = 0; j < pv.n_pcs && !h; j++) {
        if (px < pv.d_x0[j] - R || px > pv.d_x1[j] + R || py < pv.d_y0[j] - R || py > pv.d_y1[j] + R) continue;
        if (pv.d_circ[j]) { if (hypot(px - pv.d_cx[j], py - pv.d_cy[j]) <= pv.d_cr[j] + R) h = true; }
        else {
          int qm = pv.d_vlen[j], qvs = pv.d_vstart[j];
          for (int e = 0; e < qm; e++) {
            int en = (e + 1 == qm) ? 0 : e + 1;
            if (d_ptseg2(px, py, pv.d_vx[qvs + e], pv.d_vy[qvs + e], pv.d_vx[qvs + en], pv.d_vy[qvs + en]) <= R2) { h = true; break; }
          }
        }
      }
      if (h) hit++;
    }
  } else {
    for (int i = 0; i < cm; i++) {
      int in = (i + 1 == cm) ? 0 : i + 1;
      D ax = lv_x[i], ay = lv_y[i], bx = lv_x[in], by = lv_y[in];
      int ns = max(1, (int)(hypot(bx - ax, by - ay) / 25.0));
      for (int s = 0; s < ns; s++) {
        D px = ax + (bx - ax) * (s + 0.5) / ns, py = ay + (by - ay) * (s + 0.5) / ns;
        tot++;
        bool h = (px <= 2.5 || py <= 2.5 || py >= fh - 2.5);
        for (int j = 0; j < pv.n_pcs && !h; j++) {
          if (px < pv.d_x0[j] - R || px > pv.d_x1[j] + R || py < pv.d_y0[j] - R || py > pv.d_y1[j] + R) continue;
          if (pv.d_circ[j]) { if (hypot(px - pv.d_cx[j], py - pv.d_cy[j]) <= pv.d_cr[j] + R) h = true; }
          else {
            int qm = pv.d_vlen[j], qvs = pv.d_vstart[j];
            for (int e = 0; e < qm; e++) {
              int en = (e + 1 == qm) ? 0 : e + 1;
              if (d_ptseg2(px, py, pv.d_vx[qvs + e], pv.d_vy[qvs + e], pv.d_vx[qvs + en], pv.d_vy[qvs + en]) <= R2) { h = true; break; }
            }
          }
        }
        if (h) hit++;
      }
    }
  }
  D q = tot ? (D)hit / tot : 0.0;
  D yPen = wTop * (c_slide_down[k] ? y0 : (fh - y1));
  D fPen = wFront * (x1 > curMaxX ? (x1 - curMaxX) : 0.0);
  out_ok[k] = 1;
  out_score[k] = x0 + yPen + fPen - wSize * cand_sz + wavePen - wContact * q;
  out_x[k] = x;
  out_y[k] = y;
}
#endif

// ===================== HOST SOLVER STATE & GPU MEMORY MANAGER =====================
static vector<Pc> pcs;
static vector<vector<D>> OA;
static vector<vector<RotT>> OAT;
static vector<P> pocketSeeds;
static D curMaxX = 0;
static D wTop = 0.35, wFront = 1.35, wContact = 180, wSize = 1.25, wWave = 180.0, pWin = 0.82;
static bool hasSmallTypes = false;

static void buildIdx(Pc& c, int t, int oi, D x, D y) {
  const RotT& rt = OAT[t][oi];
  c.t = t; c.oi = oi; c.a = rt.a;
  D lo = -rt.mnx, hi = FW - rt.mxx; x = (lo > hi) ? (lo + hi) / 2 : min(max(x, lo), hi);
  lo = -rt.mny; hi = FH - rt.mxy; y = (lo > hi) ? (lo + hi) / 2 : min(max(y, lo), hi);
  c.x = x; c.y = y; c.x0 = rt.mnx + x; c.x1 = rt.mxx + x; c.y0 = rt.mny + y; c.y1 = rt.mxy + y;
  if (T[t].circle) { c.w.clear(); return; }
  int m = rt.pts.size(); c.w.resize(m);
  for (int i = 0; i < m; i++) c.w[i] = {rt.pts[i].x + x, rt.pts[i].y + y};
}

static void buildAngle(Pc& c, int t, D x, D y, D a) {
  c.t = t; c.oi = -1; c.a = a;
  if (T[t].circle) {
    D r = T[t].r; c.w.clear();
    D lo = r, hi = FW - r; x = (lo > hi) ? (lo + hi) / 2 : min(max(x, lo), hi);
    lo = r; hi = FH - r; y = (lo > hi) ? (lo + hi) / 2 : min(max(y, lo), hi);
    c.x = x; c.y = y; c.x0 = x - r; c.x1 = x + r; c.y0 = y - r; c.y1 = y + r;
    return;
  }
  const auto& v = T[t].v; int m = v.size(); c.w.resize(m);
  D co = cos(a), si = sin(a), mnx = 1e18, mxx = -1e18, mny = 1e18, mxy = -1e18;
  for (int i = 0; i < m; i++) {
    D px = co * v[i].x - si * v[i].y, py = si * v[i].x + co * v[i].y;
    c.w[i] = {px, py};
    mnx = min(mnx, px); mxx = max(mxx, px); mny = min(mny, py); mxy = max(mxy, py);
  }
  D lo = -mnx, hi = FW - mxx; x = (lo > hi) ? (lo + hi) / 2 : min(max(x, lo), hi);
  lo = -mny; hi = FH - mxy; y = (lo > hi) ? (lo + hi) / 2 : min(max(y, lo), hi);
  c.x = x; c.y = y; for (auto& p : c.w) { p.x += x; p.y += y; }
  c.x0 = mnx + x; c.x1 = mxx + x; c.y0 = mny + y; c.y1 = mxy + y;
}

static D penHost(const Pc& A, const Pc& B) {
  static thread_local vector<D> ax, ay, bx, by;
  if (!T[A.t].circle) { ax.resize(A.w.size()); ay.resize(A.w.size()); for (size_t i = 0; i < A.w.size(); i++) { ax[i] = A.w[i].x; ay[i] = A.w[i].y; } }
  if (!T[B.t].circle) { bx.resize(B.w.size()); by.resize(B.w.size()); for (size_t i = 0; i < B.w.size(); i++) { bx[i] = B.w[i].x; by[i] = B.w[i].y; } }
  return d_pen_raw(
      T[A.t].circle, A.x, A.y, T[A.t].r, ax.data(), ay.data(), (int)A.w.size(), A.x0, A.y0, A.x1, A.y1,
      T[B.t].circle, B.x, B.y, T[B.t].r, bx.data(), by.data(), (int)B.w.size(), B.x0, B.y0, B.x1, B.y1);
}

static bool freeAtHost(const Pc& c) {
  for (const Pc& o : pcs) {
    if (c.x1 + GG <= o.x0 || o.x1 + GG <= c.x0 || c.y1 + GG <= o.y0 || o.y1 + GG <= c.y0) continue;
    if (penHost(c, o) > 0.0) return false;
  }
  return true;
}

static bool slideDirHost(Pc& c, D ux, D uy, D st0) {
  D st = st0; Pc n; bool moved = false;
  while (st > 0.4) {
    if (c.oi >= 0) buildIdx(n, c.t, c.oi, c.x + ux * st, c.y + uy * st);
    else buildAngle(n, c.t, c.x + ux * st, c.y + uy * st, c.a);
    if (fabs(n.x - c.x) + fabs(n.y - c.y) > 1e-9 && freeAtHost(n)) { c = n; moved = true; continue; }
    st *= 0.5;
  }
  return moved;
}

#ifdef __CUDACC__
static bool useGPU = false;
static GpuPlacedView gpv{};
static int *d_c_oi = nullptr, *d_c_sdown = nullptr, *d_out_ok = nullptr;
static D *d_c_x = nullptr, *d_c_y = nullptr, *d_out_sc = nullptr, *d_out_x = nullptr, *d_out_y = nullptr;
static const int MAX_CAND = 512;

struct GpuTypeRots {
  int *d_vstart, *d_vlen;
  D *d_mnx, *d_mxx, *d_mny, *d_mxy, *d_vx, *d_vy;
};
static vector<GpuTypeRots> gpuRots;

static void initGPU() {
  int cnt = 0;
  if (cudaGetDeviceCount(&cnt) != cudaSuccess || cnt <= 0) {
    fprintf(stderr, "No CUDA GPU found, running CPU fallback.\n");
    return;
  }
  cudaDeviceProp prop;
  cudaGetDeviceProperties(&prop, 0);
  fprintf(stderr, "CUDA GPU active: %s (%d SMs)\n", prop.name, prop.multiProcessorCount);
  useGPU = true;

  cudaMalloc(&gpv.d_circ, MAX_PCS * sizeof(int));
  cudaMalloc(&gpv.d_cx, MAX_PCS * sizeof(D));
  cudaMalloc(&gpv.d_cy, MAX_PCS * sizeof(D));
  cudaMalloc(&gpv.d_cr, MAX_PCS * sizeof(D));
  cudaMalloc(&gpv.d_x0, MAX_PCS * sizeof(D));
  cudaMalloc(&gpv.d_y0, MAX_PCS * sizeof(D));
  cudaMalloc(&gpv.d_x1, MAX_PCS * sizeof(D));
  cudaMalloc(&gpv.d_y1, MAX_PCS * sizeof(D));
  cudaMalloc(&gpv.d_vstart, MAX_PCS * sizeof(int));
  cudaMalloc(&gpv.d_vlen, MAX_PCS * sizeof(int));
  cudaMalloc(&gpv.d_vx, MAX_VPOOL * sizeof(D));
  cudaMalloc(&gpv.d_vy, MAX_VPOOL * sizeof(D));

  cudaMalloc(&d_c_oi, MAX_CAND * sizeof(int));
  cudaMalloc(&d_c_sdown, MAX_CAND * sizeof(int));
  cudaMalloc(&d_c_x, MAX_CAND * sizeof(D));
  cudaMalloc(&d_c_y, MAX_CAND * sizeof(D));
  cudaMalloc(&d_out_ok, MAX_CAND * sizeof(int));
  cudaMalloc(&d_out_sc, MAX_CAND * sizeof(D));
  cudaMalloc(&d_out_x, MAX_CAND * sizeof(D));
  cudaMalloc(&d_out_y, MAX_CAND * sizeof(D));

  gpuRots.resize(NT);
  for (int t = 0; t < NT; t++) {
    int nr = OAT[t].size();
    vector<D> mnx(nr), mxx(nr), mny(nr), mxy(nr), vx, vy;
    vector<int> vs(nr), vl(nr);
    for (int r = 0; r < nr; r++) {
      mnx[r] = OAT[t][r].mnx; mxx[r] = OAT[t][r].mxx;
      mny[r] = OAT[t][r].mny; mxy[r] = OAT[t][r].mxy;
      vs[r] = vx.size(); vl[r] = OAT[t][r].pts.size();
      for (const P& p : OAT[t][r].pts) { vx.push_back(p.x); vy.push_back(p.y); }
    }
    auto& gr = gpuRots[t];
    cudaMalloc(&gr.d_mnx, nr * sizeof(D)); cudaMemcpy(gr.d_mnx, mnx.data(), nr * sizeof(D), cudaMemcpyHostToDevice);
    cudaMalloc(&gr.d_mxx, nr * sizeof(D)); cudaMemcpy(gr.d_mxx, mxx.data(), nr * sizeof(D), cudaMemcpyHostToDevice);
    cudaMalloc(&gr.d_mny, nr * sizeof(D)); cudaMemcpy(gr.d_mny, mny.data(), nr * sizeof(D), cudaMemcpyHostToDevice);
    cudaMalloc(&gr.d_mxy, nr * sizeof(D)); cudaMemcpy(gr.d_mxy, mxy.data(), nr * sizeof(D), cudaMemcpyHostToDevice);
    cudaMalloc(&gr.d_vstart, nr * sizeof(int)); cudaMemcpy(gr.d_vstart, vs.data(), nr * sizeof(int), cudaMemcpyHostToDevice);
    cudaMalloc(&gr.d_vlen, nr * sizeof(int)); cudaMemcpy(gr.d_vlen, vl.data(), nr * sizeof(int), cudaMemcpyHostToDevice);
    size_t vsz = max<size_t>(1, vx.size()) * sizeof(D);
    cudaMalloc(&gr.d_vx, vsz); cudaMalloc(&gr.d_vy, vsz);
    if (!vx.empty()) {
      cudaMemcpy(gr.d_vx, vx.data(), vx.size() * sizeof(D), cudaMemcpyHostToDevice);
      cudaMemcpy(gr.d_vy, vy.data(), vy.size() * sizeof(D), cudaMemcpyHostToDevice);
    }
  }
}

static void syncPcsToGPU() {
  if (!useGPU) return;
  int n = min<int>(pcs.size(), MAX_PCS);
  gpv.n_pcs = n;
  if (n == 0) return;
  static vector<int> h_circ(MAX_PCS), h_vs(MAX_PCS), h_vl(MAX_PCS);
  static vector<D> h_cx(MAX_PCS), h_cy(MAX_PCS), h_cr(MAX_PCS), h_x0(MAX_PCS), h_y0(MAX_PCS), h_x1(MAX_PCS), h_y1(MAX_PCS);
  static vector<D> h_vx, h_vy;
  h_vx.clear(); h_vy.clear();
  for (int i = 0; i < n; i++) {
    const Pc& p = pcs[i];
    h_circ[i] = T[p.t].circle ? 1 : 0;
    h_cx[i] = p.x; h_cy[i] = p.y; h_cr[i] = T[p.t].r;
    h_x0[i] = p.x0; h_y0[i] = p.y0; h_x1[i] = p.x1; h_y1[i] = p.y1;
    h_vs[i] = h_vx.size(); h_vl[i] = p.w.size();
    for (const P& q : p.w) { h_vx.push_back(q.x); h_vy.push_back(q.y); }
  }
  cudaMemcpy(gpv.d_circ, h_circ.data(), n * sizeof(int), cudaMemcpyHostToDevice);
  cudaMemcpy(gpv.d_cx, h_cx.data(), n * sizeof(D), cudaMemcpyHostToDevice);
  cudaMemcpy(gpv.d_cy, h_cy.data(), n * sizeof(D), cudaMemcpyHostToDevice);
  cudaMemcpy(gpv.d_cr, h_cr.data(), n * sizeof(D), cudaMemcpyHostToDevice);
  cudaMemcpy(gpv.d_x0, h_x0.data(), n * sizeof(D), cudaMemcpyHostToDevice);
  cudaMemcpy(gpv.d_y0, h_y0.data(), n * sizeof(D), cudaMemcpyHostToDevice);
  cudaMemcpy(gpv.d_x1, h_x1.data(), n * sizeof(D), cudaMemcpyHostToDevice);
  cudaMemcpy(gpv.d_y1, h_y1.data(), n * sizeof(D), cudaMemcpyHostToDevice);
  cudaMemcpy(gpv.d_vstart, h_vs.data(), n * sizeof(int), cudaMemcpyHostToDevice);
  cudaMemcpy(gpv.d_vlen, h_vl.data(), n * sizeof(int), cudaMemcpyHostToDevice);
  if (!h_vx.empty()) {
    cudaMemcpy(gpv.d_vx, h_vx.data(), h_vx.size() * sizeof(D), cudaMemcpyHostToDevice);
    cudaMemcpy(gpv.d_vy, h_vy.data(), h_vy.size() * sizeof(D), cudaMemcpyHostToDevice);
  }
}
#endif

// ===================== POCKET DETECTION & ANGLE INIT =====================
static void detectPockets(RotT& rt) {
  if (rt.pts.size() < 4) return;
  D w = rt.mxx - rt.mnx, h = rt.mxy - rt.mny;
  if (w < 30 || h < 30) return;
  vector<pair<D, P>> cands;
  const int G = 9;
  vector<D> vx(rt.pts.size()), vy(rt.pts.size());
  for (size_t i = 0; i < rt.pts.size(); i++) { vx[i] = rt.pts[i].x; vy[i] = rt.pts[i].y; }
  int m = rt.pts.size();
  for (int ix = 1; ix < G; ix++) for (int iy = 1; iy < G; iy++) {
    D px = rt.mnx + w * ix / G, py = rt.mny + h * iy / G;
    if (d_inside_arr(px, py, vx.data(), vy.data(), m)) continue;
    D d2 = 1e18;
    for (int k = 0; k < m; k++) {
      int kn = (k + 1 == m) ? 0 : k + 1;
      d2 = min(d2, d_ptseg2(px, py, vx[k], vy[k], vx[kn], vy[kn]));
    }
    if (d2 >= 100.0) cands.push_back({d2, {px, py}});
  }
  sort(cands.begin(), cands.end(), [](const auto& a, const auto& b) { return a.first > b.first; });
  for (auto& it : cands) {
    bool far = true;
    for (const P& q : rt.pockets) if (hypot(q.x - it.second.x, q.y - it.second.y) < min(w, h) * 0.22) { far = false; break; }
    if (far) { rt.pockets.push_back(it.second); if (rt.pockets.size() >= 4) break; }
  }
}

static void initOA() {
  OA.assign(NT, {}); OAT.assign(NT, {});
  D avgSz = 0; for (int t = 0; t < NT; t++) avgSz += T[t].sz; avgSz /= max(1, NT);
  for (int t = 0; t < NT; t++) {
    T[t].isSmall = (T[t].circle && T[t].r < avgSz * 0.45) || (T[t].sz < avgSz * 0.58);
    if (T[t].circle) {
      OA[t].push_back(0.0);
      RotT rt; rt.a = 0.0; rt.mnx = -T[t].r; rt.mxx = T[t].r; rt.mny = -T[t].r; rt.mxy = T[t].r;
      OAT[t].push_back(move(rt)); T[t].pOrth = 1.0; continue;
    }
    for (int k = 0; k < 4; k++) OA[t].push_back(k * M_PI / 2);
    int m = T[t].v.size(); vector<pair<D, D>> ed;
    D perim = 0, axisAligned = 0;
    for (int k = 0; k < m; k++) {
      auto& a = T[t].v[k], &b = T[t].v[(k + 1) % m];
      D len = hypot(b.x - a.x, b.y - a.y), ang = atan2(b.y - a.y, b.x - a.x);
      perim += len;
      D da = fabs(fmod(ang + 8 * M_PI, M_PI / 2)); da = min(da, M_PI / 2 - da);
      if (da < 0.08) axisAligned += len;
      ed.push_back({len, ang});
    }
    sort(ed.rbegin(), ed.rend());
    for (int e = 0; e < min(m, 4); e++) for (int k = 0; k < 4; k++) {
      D a = fmod(-ed[e].second + k * M_PI / 2 + 8 * M_PI, 2 * M_PI); bool dup = false;
      for (D b : OA[t]) { D d = fabs(a - b); d = min(d, 2 * M_PI - d); if (d < 0.004) { dup = true; break; } }
      if (!dup) OA[t].push_back(a);
    }
    int nUni = (m > 16 || axisAligned < 0.45 * perim) ? 16 : 8;
    for (int k = 0; k < nUni; k++) {
      D a = 2 * M_PI * k / nUni; bool dup = false;
      for (D b : OA[t]) { D d = fabs(a - b); d = min(d, 2 * M_PI - d); if (d < 0.04) { dup = true; break; } }
      if (!dup) OA[t].push_back(a);
    }
    T[t].pOrth = (axisAligned >= 0.32 * perim || (m <= 16 && axisAligned >= 0.20 * perim)) ? 0.92 : 0.35;
    for (D a : OA[t]) {
      RotT rt; rt.a = a; rt.mnx = 1e18; rt.mxx = -1e18; rt.mny = 1e18; rt.mxy = -1e18;
      D co = cos(a), si = sin(a); rt.pts.resize(m);
      for (int i = 0; i < m; i++) {
        D px = co * T[t].v[i].x - si * T[t].v[i].y, py = si * T[t].v[i].x + co * T[t].v[i].y;
        rt.pts[i] = {px, py}; rt.mnx = min(rt.mnx, px); rt.mxx = max(rt.mxx, px); rt.mny = min(rt.mny, py); rt.mxy = max(rt.mxy, py);
      }
      detectPockets(rt);
      OAT[t].push_back(move(rt));
    }
  }
}

struct Plc { bool ok = false; Pc c; D score = 1e18; int oi = 0; };
static Plc bestForType(int t, int K, int setDelta) {
  Plc best;
  int no = min<int>(4, OAT[t].size());
  bool small = T[t].isSmall;
  D wavePen = wWave * max(0, setDelta);

  vector<int> c_oi, c_sd;
  vector<D> c_x, c_y;
  if (small && !pocketSeeds.empty()) {
    int np = min<int>(40, pocketSeeds.size());
    for (int p = 0; p < np; p++) {
      const P& pk = pocketSeeds[rng() % pocketSeeds.size()];
      c_oi.push_back((urand() < T[t].pOrth) ? (rng() % no) : (rng() % OAT[t].size()));
      c_x.push_back(pk.x); c_y.push_back(pk.y); c_sd.push_back(p % 2);
    }
  }
  int kUse = K;
#ifdef __CUDACC__
  if (useGPU) kUse = min<int>(MAX_CAND - (int)c_oi.size(), max(K, 256));
#endif
  for (int k = 0; k < kUse; k++) {
    c_oi.push_back((urand() < T[t].pOrth) ? (rng() % no) : (rng() % OAT[t].size()));
    D x = (small && curMaxX > 100.0 && urand() < 0.65) ? urand() * min(FW, curMaxX + 200.0)
        : (urand() < pWin) ? (max(0.0, curMaxX - 900) + urand() * 1600.0) : urand() * FW;
    c_x.push_back(x); c_y.push_back(urand() * FH); c_sd.push_back(k % 3 == 0 ? 1 : 0);
  }
  int nc = c_oi.size();

#ifdef __CUDACC__
  if (useGPU && nc > 0 && (int)pcs.size() < MAX_PCS) {
    cudaMemcpy(d_c_oi, c_oi.data(), nc * sizeof(int), cudaMemcpyHostToDevice);
    cudaMemcpy(d_c_sdown, c_sd.data(), nc * sizeof(int), cudaMemcpyHostToDevice);
    cudaMemcpy(d_c_x, c_x.data(), nc * sizeof(D), cudaMemcpyHostToDevice);
    cudaMemcpy(d_c_y, c_y.data(), nc * sizeof(D), cudaMemcpyHostToDevice);
    int threads = 128, blocks = (nc + threads - 1) / threads;
    const auto& gr = gpuRots[t];
    kEvalCandidates<<<blocks, threads>>>(
        gpv, nc, d_c_oi, d_c_x, d_c_y, d_c_sdown,
        T[t].circle, T[t].r, T[t].sz,
        gr.d_mnx, gr.d_mxx, gr.d_mny, gr.d_mxy, gr.d_vstart, gr.d_vlen, gr.d_vx, gr.d_vy,
        FW, FH, curMaxX, wTop, wFront, wContact, wSize, wavePen,
        d_out_ok, d_out_sc, d_out_x, d_out_y);
    vector<int> h_ok(nc); vector<D> h_sc(nc), h_x(nc), h_y(nc);
    cudaMemcpy(h_ok.data(), d_out_ok, nc * sizeof(int), cudaMemcpyDeviceToHost);
    cudaMemcpy(h_sc.data(), d_out_sc, nc * sizeof(D), cudaMemcpyDeviceToHost);
    cudaMemcpy(h_x.data(), d_out_x, nc * sizeof(D), cudaMemcpyDeviceToHost);
    cudaMemcpy(h_y.data(), d_out_y, nc * sizeof(D), cudaMemcpyDeviceToHost);
    int bestK = -1;
    for (int k = 0; k < nc; k++) {
      if (h_ok[k] && h_sc[k] < best.score) { best.score = h_sc[k]; bestK = k; }
    }
    if (bestK >= 0) {
      best.ok = true; best.oi = c_oi[bestK];
      buildIdx(best.c, t, best.oi, h_x[bestK], h_y[bestK]);
    }
    return best;
  }
#endif

  Pc c;
  for (int k = 0; k < nc; k++) {
    if ((k & 15) == 0 && now() > DEADLINE) break;
    buildIdx(c, t, c_oi[k], c_x[k], c_y[k]);
    if (!freeAtHost(c)) continue;
    D uy = c_sd[k] ? -1.0 : 1.0;
    for (int r = 0; r < 3; r++) { bool m = slideDirHost(c, -1, 0, 40); m |= slideDirHost(c, 0, uy, 40); if (!m) break; }
    D yPen = wTop * (c_sd[k] ? c.y0 : (FH - c.y1));
    D sc = c.x0 + yPen + wFront * max(0.0, c.x1 - curMaxX) - wSize * T[t].sz + wavePen;
    if (sc < best.score) { best.score = sc; best.c = c; best.ok = true; best.oi = c_oi[k]; }
  }
  return best;
}

static D curExtent() { D m = 0; for (auto& p : pcs) m = max(m, p.x1); return m; }
static void save(const string& fn, int n, D len) {
  FILE* f = fopen((fn + ".tmp").c_str(), "w"); fprintf(f, "%d %.6f\n", n, len);
  for (auto& p : pcs) fprintf(f, "%d %d %.12f %.12f %.12f\n", p.s, p.t, p.x, p.y, p.a);
  fclose(f); remove(fn.c_str()); rename((fn + ".tmp").c_str(), fn.c_str());
}

static void compactPass() {
  vector<int> idx(pcs.size()); iota(idx.begin(), idx.end(), 0);
  sort(idx.begin(), idx.end(), [&](int a, int b) { return pcs[a].x0 < pcs[b].x0; });
  for (int i : idx) {
    if (now() > DEADLINE) break;
    Pc saved = pcs[i]; Pc c = saved;
    pcs[i].x0 = pcs[i].x1 = pcs[i].y0 = pcs[i].y1 = -1e9;
    D uy = (saved.y0 < FH * 0.4) ? -1.0 : 1.0;
    for (int r = 0; r < 3; r++) { bool m = slideDirHost(c, -1, 0, 40); m |= slideDirHost(c, 0, uy, 40); if (!m) break; }
    c.s = saved.s; pcs[i] = c;
  }
}

static D buildAll(int n, int K) {
  pcs.clear(); pocketSeeds.clear(); FW = LT * 1.7; curMaxX = 0;
#ifdef __CUDACC__
  syncPcsToGPU();
#endif
  vector<int> rem(NT), placed(NT, 0); int left = 0;
  for (int t = 0; t < NT; t++) { rem[t] = T[t].qty * n; left += rem[t]; }
  while (left > 0) {
    if (now() > DEADLINE) return 1e18;
    int minSet = n;
    for (int t = 0; t < NT; t++) if (rem[t] > 0) minSet = min(minSet, placed[t] / T[t].qty);
    Plc bp; int bt = -1;
    for (int t = 0; t < NT; t++) {
      if (!rem[t]) continue;
      Plc p = bestForType(t, K, placed[t] / T[t].qty - minSet);
      if (p.ok && p.score < bp.score) { bp = p; bt = t; }
    }
    if (bt < 0) { FW += 300; continue; }
    bp.c.s = placed[bt] / T[bt].qty; placed[bt]++; rem[bt]--; left--;
    pcs.push_back(bp.c); curMaxX = max(curMaxX, bp.c.x1);
    if (!T[bt].circle) {
      for (const P& pk : OAT[bt][bp.oi].pockets)
        if (pocketSeeds.size() < 600) pocketSeeds.push_back({bp.c.x + pk.x, bp.c.y + pk.y});
    }
#ifdef __CUDACC__
    syncPcsToGPU();
#endif
  }
  return curExtent();
}

static void randParams(bool div) {
  if (hasSmallTypes) {
    wTop = 0.35; wFront = 1.35; wContact = 180; wSize = 1.25; wWave = 180.0; pWin = 0.82;
    if (!div) return;
    wTop = 0.15 + 0.60 * urand(); wFront = 0.9 + 0.9 * urand(); wContact = 100 + 180 * urand();
    wSize = 0.8 + 1.1 * urand(); wWave = 60.0 + 220.0 * urand(); pWin = 0.65 + 0.25 * urand();
  } else {
    wTop = 0.65; wFront = 1.4; wContact = 175; wSize = 1.55; wWave = 0.0; pWin = 0.86;
    if (!div) return;
    wTop = 0.3 + 0.7 * urand(); wFront = 0.8 + 1.0 * urand(); wContact = 90 + 170 * urand();
    wSize = 1.2 + 0.8 * urand(); wWave = 0.0; pWin = 0.75 + 0.2 * urand();
  }
}

int main(int argc, char** argv) {
  if (argc < 5) { fprintf(stderr, "usage: nest_gpu in.txt out.txt seconds seed [K=256]\n"); return 1; }
  FILE* f = fopen(argv[1], "r"); D L, W;
  if (fscanf(f, "%lf %lf %d", &L, &W, &NT) != 3) return 1;
  LT = L; FH = W; T.resize(NT);
  for (int i = 0; i < NT; i++) {
    int circ, m; if (fscanf(f, "%d %d", &T[i].qty, &circ) != 2) return 1;
    T[i].circle = circ;
    if (circ) {
      D r; if (fscanf(f, "%lf", &r) != 1) return 1;
      T[i].r = r; T[i].area = M_PI * r * r; T[i].rad = r; T[i].sz = sqrt(T[i].area);
    } else {
      if (fscanf(f, "%d", &m) != 1) return 1;
      T[i].v.resize(m); for (auto& p : T[i].v) if (fscanf(f, "%lf %lf", &p.x, &p.y) != 2) return 1;
      D A = 0, r2 = 0; for (int k = 0; k < m; k++) { auto& a = T[i].v[k], &b = T[i].v[(k + 1) % m]; A += a.x * b.y - a.y * b.x; r2 = max(r2, a.x * a.x + a.y * a.y); }
      T[i].area = fabs(A) / 2; T[i].rad = sqrt(r2); T[i].sz = sqrt(T[i].area);
    }
  }
  fclose(f);
  D DT = atof(argv[3]); rng.seed(atoll(argv[4])); DEADLINE = now() + max(0.5, DT - 1.0);
  string out = argv[2]; int K = argc > 5 ? atoi(argv[5]) : 256;
  initOA();
  hasSmallTypes = false; for (int i = 0; i < NT; i++) if (T[i].isSmall) { hasSmallTypes = true; break; }
#ifdef __CUDACC__
  initGPU();
#endif

  D Aset = 0; for (auto& t : T) Aset += t.qty * t.area;
  int U = (int)(L * W / Aset);
  randParams(false);
  int best = 0; vector<Pc> bestPcs; D bestLen = 0;
  int lo = 1, hi = U, ans = 1;
  while (lo <= hi && now() < DEADLINE) {
    int mid = (lo + hi) / 2;
    D len = buildAll(mid, 64);
    if (len <= LT + 1e-9) { if (mid > best) { best = mid; bestPcs = pcs; bestLen = len; save(out, best, len); } }
    if (len <= LT * 1.12) { ans = mid; lo = mid + 1; } else { hi = mid - 1; }
  }
  int nStart = ans;
  auto solveTarget = [&](int target) -> bool {
    vector<Pc> bp; D bl = 1e18; int tries = 0;
    double tEnd = now() + max(4.0, (DEADLINE - now()) * 0.45);
    while ((now() < tEnd || tries < 1) && now() < DEADLINE) {
      randParams(tries > 0);
      D len = buildAll(target, K);
      if (len > 1e17) break;
      compactPass();
      len = curExtent(); tries++;
      if (len < bl) { bl = len; bp = pcs; }
      if (bl <= LT) break;
    }
    if (!bp.empty() && bl <= LT + 1e-9) {
      pcs = bp; FW = LT; best = target; bestPcs = pcs; bestLen = bl;
      save(out, best, bl);
      fprintf(stderr, "==> n=%d feasible util=%.2f%%\n", best, 100.0 * best * Aset / (L * W));
      return true;
    }
    return false;
  };
  int startTarget = max(1, max(best + 1, nStart - 1));
  if (startTarget > best + 1) {
    for (int t = startTarget; t > best && now() < DEADLINE; t--) if (solveTarget(t)) break;
  }
  for (int target = best + 1; target <= U && now() < DEADLINE; target++) {
    if (!solveTarget(target)) break;
  }
  if (best == 0) { FILE* f2 = fopen(out.c_str(), "w"); fprintf(f2, "0 0\n"); fclose(f2); }
  fprintf(stderr, "final n=%d\n", best);
  return 0;
}
