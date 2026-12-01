# Analytics Layer Instructions (`src/energiq/`)

- **DataFrames:** Use `polars` (lazy scan where possible) and `duckdb` for heavy aggregations; convert only final compact matrices to NumPy/scikit-learn.
- **No silent NaN / division by zero:** Explicitly handle households with `<72` hours or `0.0 kWh` total consumption (`coverage_status = "insufficient"`).
- **ICE integrity:** Subindices (`curva_punta`, `estabilidad`, `carga_base`, `calidad_electrica`) must be peer-relative / curve-shape normalized (`[0, 100]`). Never include payment arrears or raw household total kWh as a direct penalty.
- **Dynamic weights:** If `reactive_kwh`/`voltage_v`/`current_a` are absent, disable `calidad_electrica`, renormalize active weights to sum `1.0`, and record `active_subindices` in `audit_metrics.json`.
- **Tariff Risk:** Always computed in separate columns (`tariff_risk_score`, `tariff_risk_level`, `projected_bill_increase_cop`).
- **2-Layer End Uses:** Layer 1 (measured AMI blocks) sums to `100.0%`; Layer 2 (proxy ranges) returns integer `(min_pct, max_pct)` with `is_orientative_proxy=True`.
- **Units & Claims:** Avoided peak MW = `kW / 1000`; saved GWh = `kWh / 1_000_000`. Never label simulated savings as observed savings.
