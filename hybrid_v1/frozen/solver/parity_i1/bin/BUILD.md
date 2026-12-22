# Portable Linux x86-64 Native Binaries — Source & Build Instructions

This document records the exact upstream sources, patches, build environment, ABI requirements, and SHA-256 digests for the three portable Linux x86-64 native binaries used by the solver:

- `solver/parity_i1/bin/sparrow_i1`
- `solver/PS_WARM/bin/rebuilt_irregular`
- `solver/PS_WARM/bin/warm_runner`

## SHA-256 & ABI Summary

| Binary | SHA-256 | Linking / Max Symbol Version |
| --- | --- | --- |
| `solver/parity_i1/bin/sparrow_i1` | `f7cfebb1668366abbaf4b2650261445e07d7ca65adefe37a899375e9101688d7` | musl `static-pie`, 0 `NEEDED` shared libraries |
| `solver/PS_WARM/bin/rebuilt_irregular` | `f92b744b7a6ca4dd0574fc410ff025d911ba0e7c68003b36205709f34b33e0f4` | `GLIBC_2.25` max (`libz`, `libpthread`, `libm`, `libc`, `ld-linux-x86-64`); `libstdc++` and `libgcc` statically linked |
| `solver/PS_WARM/bin/warm_runner` | `cbdde1da43b46bec5591a72a09fda885ae1695722fe63c19190b5367861b8f5c` | `GLIBC_2.25` max (`libz`, `libpthread`, `libm`, `libc`, `ld-linux-x86-64`); `libstdc++` and `libgcc` statically linked |

Provenance: built on GitHub Actions (`ubuntu-24.04`) via `lenamkhanhh/geo-sweeps` run [`49605705908`](https://github.com/lenamkhanhh/geo-sweeps/actions/runs/49605705908) using the build recipe from branch `codex/parallel-1` (`experiments/portable_bin/build.sh` / `build.yml`), and verified/exported via run [`49612392340`](https://github.com/lenamkhanhh/geo-sweeps/actions/runs/49612392340).

---

## 1. `solver/parity_i1/bin/sparrow_i1` (Rust / musl static PIE)

- **Upstream**: [JeroenGar/sparrow](https://github.com/JeroenGar/sparrow) (MIT), pinned commit `6186a79ecc33ba74a4b559b74eb68910c830e073` (depends on [jagua-rs](https://github.com/JeroenGar/jagua-rs), MPL-2.0, pinned via `Cargo.lock`).
- **Patches & Lockfile** (stored in `solver/parity_i1/bin/`, checksums in `SHA256SUMS`):
  - `Cargo.lock` (`1c34f899cef4c74fd49926a8f84ad56a9093230d66d6d9b2f516167efcb63800`)
  - `combined.patch` (`a5696c479bfb431e5568489d1bb0f857f512b5809b497eb7e304a5206ee0d4f2`)
  - `tune_patch.py` (`74824b5e883689bc7481d9ed935ce283814c35c8c514d13afba8c2393657d833`)
  - `parity_c4_patch.py` (`794b77d43935f25fd112950f028221311d7b83500ac33b2261ef2bb4fb45f84a`)

### Build commands (Ubuntu 24.04 x86-64)

```bash
rustup target add x86_64-unknown-linux-musl
sudo apt-get update -qq && sudo apt-get install -y musl-tools

git clone -q https://github.com/JeroenGar/sparrow sp
git -C sp checkout 6186a79ecc33ba74a4b559b74eb68910c830e073

b="$PWD/solver/parity_i1/bin"
cp "$b/Cargo.lock" sp/
git -C sp apply "$b/combined.patch"
python3 "$b/tune_patch.py" sp
python3 "$b/parity_c4_patch.py" sp

cargo build --manifest-path sp/Cargo.toml --locked --release \
  --bin sparrow --features=only_final_svg \
  --target x86_64-unknown-linux-musl

cp sp/target/x86_64-unknown-linux-musl/release/sparrow solver/parity_i1/bin/sparrow_i1
! readelf -d solver/parity_i1/bin/sparrow_i1 | grep NEEDED
```

---

## 2. `solver/PS_WARM/bin/rebuilt_irregular` and `warm_runner` (C++ / manylinux_2_28)

- **Upstream**: [fontanf/packingsolver](https://github.com/fontanf/packingsolver) (MIT), pinned commit `b8653b9db56aaf2193118f9ca7dedf0b52f0399c`.
- **Warm-start wrapper**: `warm_target.cmake` and `warm_runner.cpp` from repo commit `7f06be0c3970ec7e5c3c691ac558ce9ccb83ae04` (`_research/IT_Hackathon_2026_PS_WARM_20261210/`), injecting `PackingSolver_warm_runner` linked against `PackingSolver_irregular` without modifying upstream sources.
- **Container**: `quay.io/pypa/manylinux_2_28_x86_64` with `cmake==3.31.10`, `ninja`, and `-static-libstdc++ -static-libgcc`.

### Build commands

```bash
git init -q upstream
git -C upstream sparse-checkout set src include extern
git -C upstream fetch -q --depth=1 --filter=blob:none \
  https://github.com/fontanf/packingsolver.git b8653b9db56aaf2193118f9ca7dedf0b52f0399c
git -C upstream checkout -q FETCH_HEAD

# Extract warm_target.cmake and warm_runner.cpp into $PWD from commit 7f06be0c3970ec7e5c3c691ac558ce9ccb83ae04
docker run --rm -v "$PWD:/w" -w /w quay.io/pypa/manylinux_2_28_x86_64 bash -ec '
  export PATH=/opt/python/cp312-cp312/bin:$PATH
  pip install -q cmake==3.31.10 ninja
  cmake -S upstream -B build -G Ninja \
    -DCMAKE_BUILD_TYPE=Release \
    -DPACKINGSOLVER_BUILD_TEST=OFF \
    -DBUILD_TESTING=OFF \
    -DPACKINGSOLVER_USE_CLP=OFF \
    -DPACKINGSOLVER_USE_HIGHS=ON \
    -DCMAKE_PROJECT_PackingSolver_INCLUDE=/w/warm_target.cmake \
    -DCMAKE_EXE_LINKER_FLAGS="-static-libstdc++ -static-libgcc"
  cmake --build build --target PackingSolver_warm_runner PackingSolver_irregular_main -j 3
  cp build/bin/PackingSolver_warm_runner /w/warm_runner
  cp build/src/irregular/packingsolver_irregular /w/rebuilt_irregular
'
```
