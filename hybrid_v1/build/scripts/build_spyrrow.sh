#!/usr/bin/env bash
# Build spyrrow v0.10.0 đã vá (scripts/patch_spyrrow.py) rồi cài đè bản pip.
#   bash scripts/build_spyrrow.sh [thư mục làm việc]
# Thử bản SIMD trước (nhanh hơn nhưng cần AVX2 và RUSTC_BOOTSTRAP), lỗi thì build bản thường.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
WORK="${1:-$ROOT/_spyrrow}"
if [ ! -d "$WORK/.git" ]; then
    git clone --quiet --depth 1 --branch v0.10.0 https://github.com/PaulDL-RS/spyrrow.git "$WORK"
    # Đúng commit sparrow mà spyrrow v0.10.0 ghim trong Cargo.toml, để vá hằng số tìm kiếm.
    git clone --quiet https://github.com/JeroenGar/sparrow.git "$WORK/sparrow-src"
    git -C "$WORK/sparrow-src" checkout --quiet b8ef03312b7a195895f6c5332c6674dd78420ede
    python "$ROOT/scripts/patch_spyrrow.py" "$WORK" "$WORK/sparrow-src"
fi
python -m pip install --quiet "maturin>=1.8,<2.0"
cd "$WORK"
rm -rf dist
if ! RUSTC_BOOTSTRAP=1 RUSTFLAGS="-C target-cpu=x86-64-v3" maturin build --release --features simd -o dist; then
    echo "[build_spyrrow] bản SIMD lỗi, build bản thường"
    maturin build --release -o dist
fi
python -m pip install --force-reinstall --no-deps dist/*.whl
python -c "import spyrrow; spyrrow.StripPackingSolution(1.0, []); spyrrow.set_tuning('eps', 0.01); print('[build_spyrrow] ok')"
