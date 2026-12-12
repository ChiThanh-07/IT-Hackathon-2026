"""Entry-point chạy benchmark chuẩn thi (<= 120s) ở thư mục gốc.

Gọi trực tiếp demo_ver_7/benchmark_120s.py (mô hình mới nhất v8 / nest8) để đo:
  - Trung bình số bộ (avg_n) & tổng số bộ (sum_n)
  - Trung bình thời gian chạy (avg_elapsed_s) & thời gian tối đa (max_elapsed_s)
  - Trung bình % che phủ (avg_util_pct) & trung bình diện tích thừa WA (avg_wa)
  - Tỷ lệ hợp lệ theo verify.py (valid) & tỷ lệ đạt giới hạn <= 120s

Xem chi tiết hướng dẫn trong README_BENCH.md.
"""
from __future__ import annotations

from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parent
DEMO_DIR = ROOT / "demo_ver_7"
if str(DEMO_DIR) not in sys.path:
    sys.path.insert(0, str(DEMO_DIR))

from benchmark_120s import benchmark_suite, main, summarize_csv  # noqa: E402, F401


if __name__ == "__main__":
    main()
