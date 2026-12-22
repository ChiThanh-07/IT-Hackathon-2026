"""Vá mã nguồn spyrrow v0.10.0 (MIT, https://github.com/PaulDL-RS/spyrrow) cho hai việc:

1. Dựng `StripPackingSolution` và `PlacedItem` từ Python, để Sparrow nén tiếp một bố trí tự ghép
   (các ô mẫu đặt cạnh nhau) thay vì chỉ nối tiếp lời giải của chính nó.
2. Thêm feature `simd` chuyển tiếp sang sparrow (cần RUSTC_BOOTSTRAP=1 và CPU có AVX2).
3. Mở các tham số Sparrow mà spyrrow giấu:
   - `solve(..., overrides={...})` theo từng lần giải: `expl_step`, `expl_strikes`, `expl_iters`, `cmpr_step0`,
     `cmpr_step1`, `cmpr_decay`, `cmpr_recover`, `cmpr_strikes`, `cmpr_iters`, `coord_descents`, `pool_std`;
   - `spyrrow.set_tuning(name, value)` cho cả tiến trình: `eps` (độ mềm của ước lượng chồng lấn),
     `snd_t0` và `snd_t1` (bước dời đầu và cuối của lượt tinh chỉnh cuối). Các hằng số này nằm trong sparrow,
     nên sparrow (MIT, https://github.com/JeroenGar/sparrow) được vá theo và spyrrow dùng bản vá qua `[patch]`.

    python scripts/patch_spyrrow.py <thư mục spyrrow> <thư mục sparrow>
"""

import os
import sys
from pathlib import Path


def replace_once(text, old, new):
    if text.count(old) != 1:
        raise SystemExit(f"Không tìm thấy đúng một chỗ để vá: {old[:60]!r}")
    return text.replace(old, new)


OVERRIDES = """
        if let Some(overrides) = &overrides {
            for (name, value) in overrides {
                let v = *value;
                let n = v as usize;
                match name.as_str() {
                    "expl_step" => rs_config.expl_cfg.shrink_step = v,
                    "expl_strikes" => rs_config.expl_cfg.separator_config.strike_limit = n,
                    "expl_iters" => rs_config.expl_cfg.separator_config.iter_no_imprv_limit = n,
                    "pool_std" => rs_config.expl_cfg.solution_pool_distribution_stddev = v,
                    "cmpr_step0" => rs_config.cmpr_cfg.shrink_range.0 = v,
                    "cmpr_step1" => rs_config.cmpr_cfg.shrink_range.1 = v,
                    "cmpr_decay" => rs_config.cmpr_cfg.shrink_decay = ShrinkDecayStrategy::FailureBased(v),
                    "cmpr_recover" => rs_config.cmpr_cfg.recover = n as i32,
                    "cmpr_strikes" => rs_config.cmpr_cfg.separator_config.strike_limit = n,
                    "cmpr_iters" => rs_config.cmpr_cfg.separator_config.iter_no_imprv_limit = n,
                    "coord_descents" => {
                        rs_config.expl_cfg.separator_config.sample_config.n_coord_descents = n;
                        rs_config.cmpr_cfg.separator_config.sample_config.n_coord_descents = n;
                    }
                    _ => return Err(PyValueError::new_err(format!("Unknown override '{name}'"))),
                }
            }
        }
        let ext_instance = self.to_ext_instance(py, config.min_items_separation)?;"""

TUNING_RS = """
// Hằng số tìm kiếm chỉnh được lúc chạy (bản vá cho spyrrow). 0 nghĩa là dùng giá trị gốc.
static EPS_BITS: AtomicU32 = AtomicU32::new(0);
static SND_T0_BITS: AtomicU32 = AtomicU32::new(0);
static SND_T1_BITS: AtomicU32 = AtomicU32::new(0);

#[inline(always)]
fn tuned(bits: &AtomicU32, default: f32) -> f32 {
    match bits.load(Ordering::Relaxed) {
        0 => default,
        b => f32::from_bits(b),
    }
}

#[inline(always)]
pub fn overlap_proxy_eps() -> f32 {
    tuned(&EPS_BITS, OVERLAP_PROXY_EPSILON_DIAM_RATIO)
}

#[inline(always)]
pub fn snd_refine_tl() -> (f32, f32) {
    (tuned(&SND_T0_BITS, SND_REFINE_CD_TL_RATIOS.0), tuned(&SND_T1_BITS, SND_REFINE_CD_TL_RATIOS.1))
}

pub fn set_tuning(name: &str, value: f32) -> bool {
    let bits = match name {
        "eps" => &EPS_BITS,
        "snd_t0" => &SND_T0_BITS,
        "snd_t1" => &SND_T1_BITS,
        _ => return false,
    };
    bits.store(value.to_bits(), Ordering::Relaxed);
    true
}
"""


def patch_sparrow(root):
    consts = root / "src" / "consts.rs"
    consts.write_text("use std::sync::atomic::{AtomicU32, Ordering};\n" + consts.read_text(encoding="utf-8") + TUNING_RS,
                      encoding="utf-8")
    for name in ("src/quantify/mod.rs", "src/quantify/simd/mod.rs"):
        path = root / name
        path.write_text(replace_once(path.read_text(encoding="utf-8"), "* OVERLAP_PROXY_EPSILON_DIAM_RATIO;",
                                     "* crate::consts::overlap_proxy_eps();"), encoding="utf-8")
    # Bước nén thích nghi: thành công thì bước lớn lại, thất bại thì nhỏ đi, và không bỏ cuộc khi chạm bước nhỏ nhất.
    compress = root / "src" / "optimizer" / "compress.rs"
    text = compress.read_text(encoding="utf-8")
    text = replace_once(text, "config.shrink_range.0 * r.powi(n_failed_attempts)", """{
                    let step = config.shrink_range.0 * r.powi(n_failed_attempts);
                    if config.recover > 0 { step.clamp(config.shrink_range.1, 0.02) } else { step }
                }""")
    text = replace_once(text, "                best_sol = compacted_sol;\n",
                        "                best_sol = compacted_sol;\n"
                        "                if step < 0.02 { n_failed_attempts -= config.recover; }\n")
    text = replace_once(text, "                n_failed_attempts += 1;\n", """                // Không đếm quá mức bước nhỏ nhất, để một lần thành công làm bước lớn lại ngay.
                if config.recover == 0 || step > config.shrink_range.1 {
                    n_failed_attempts += 1;
                }
""")
    compress.write_text(text, encoding="utf-8")
    config = root / "src" / "config.rs"
    text = config.read_text(encoding="utf-8")
    text = replace_once(text, "    pub shrink_decay: ShrinkDecayStrategy,\n", """    pub shrink_decay: ShrinkDecayStrategy,
    /// Số lần thất bại được xóa sau mỗi lần nén thành công; 0 là cách gốc (bước chỉ nhỏ dần rồi dừng).
    pub recover: i32,
""")
    text = replace_once(text, "        shrink_decay: ShrinkDecayStrategy::TimeBased,\n",
                        "        shrink_decay: ShrinkDecayStrategy::TimeBased,\n        recover: 0,\n")
    config.write_text(text, encoding="utf-8")
    search = root / "src" / "sample" / "search.rs"
    text = search.read_text(encoding="utf-8")
    text = replace_once(text, "item_min_dim * SND_REFINE_CD_TL_RATIOS.0,", "item_min_dim * crate::consts::snd_refine_tl().0,")
    text = replace_once(text, "item_min_dim * SND_REFINE_CD_TL_RATIOS.1,", "item_min_dim * crate::consts::snd_refine_tl().1,")
    search.write_text(text, encoding="utf-8")


def main(root, sparrow_root):
    lib = root / "src" / "lib.rs"
    text = lib.read_text(encoding="utf-8")
    text = replace_once(text, '#[pyclass(name = "PlacedItem", get_all, skip_from_py_object)]',
                        '#[pyclass(name = "PlacedItem", get_all, from_py_object)]')
    text = replace_once(text, "#[pymethods]\nimpl PlacedItemPy {\n", """#[pymethods]
impl PlacedItemPy {
    #[new]
    #[pyo3(signature = (id, translation, rotation, reflected=false))]
    fn new(id: String, translation: (f32, f32), rotation: f32, reflected: bool) -> Self {
        PlacedItemPy { id, translation, rotation, reflected }
    }
""")
    text = replace_once(text, "#[pymethods]\nimpl StripPackingSolutionPy {\n", """#[pymethods]
impl StripPackingSolutionPy {
    #[new]
    fn new(width: f32, placed_items: Vec<PlacedItemPy>) -> Self {
        StripPackingSolutionPy { width, placed_items, density: 0.0 }
    }
""")
    text = replace_once(text, "#[pyo3(signature = (config, progress=None, initial_solution=None))]",
                        "#[pyo3(signature = (config, progress=None, initial_solution=None, overrides=None))]")
    text = replace_once(text, "initial_solution: Option<StripPackingSolutionPy>, py: Python) -> PyResult<StripPackingSolutionPy> {",
                        "initial_solution: Option<StripPackingSolutionPy>, overrides: Option<HashMap<String, f32>>, "
                        "py: Python) -> PyResult<StripPackingSolutionPy> {")
    text = replace_once(text, "\n        let ext_instance = self.to_ext_instance(py, config.min_items_separation)?;", OVERRIDES)
    text = replace_once(text, "/// A Python module implemented in Rust.\n#[pymodule]", """/// Đặt một hằng số tìm kiếm của sparrow cho cả tiến trình: eps, snd_t0 hoặc snd_t1.
#[pyfunction]
fn set_tuning(name: &str, value: f32) -> PyResult<()> {
    if !(value > 0.0) || !sparrow::consts::set_tuning(name, value) {
        return Err(PyValueError::new_err(format!("Cannot set tuning '{name}' to {value}")));
    }
    Ok(())
}

/// A Python module implemented in Rust.
#[pymodule]""")
    text = replace_once(text, "        StripPackingConfigPy, StripPackingInstancePy, StripPackingSolutionPy,\n    };",
                        "        StripPackingConfigPy, StripPackingInstancePy, StripPackingSolutionPy, set_tuning,\n    };")
    lib.write_text(text, encoding="utf-8")

    cargo = root / "Cargo.toml"
    manifest = cargo.read_text(encoding="utf-8")
    manifest = replace_once(manifest, "[features]\n", '[features]\nsimd = ["sparrow/simd"]\n')
    relative = Path(os.path.relpath(sparrow_root.resolve(), root.resolve())).as_posix()
    manifest += f'\n[patch."https://github.com/JeroenGar/sparrow.git"]\nsparrow = {{ path = "{relative}" }}\n'
    cargo.write_text(manifest, encoding="utf-8")
    patch_sparrow(sparrow_root)


if __name__ == "__main__":
    main(Path(sys.argv[1]), Path(sys.argv[2]))
