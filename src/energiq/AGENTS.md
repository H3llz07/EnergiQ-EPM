# `src/energiq/` — Core Analytics Engine Contract

- **Runtime:** Python 3.12 (`uv`). Use Polars lazy scans / DuckDB for large AMI tables.
- **No silent NaN / ZeroDivisionError:** Households with `<72h` or `0.0 kWh` get `coverage_status = "insufficient"` and safe defaults.
- **Dynamic subindices:** When optional columns (`reactive_kwh`, `voltage_v`, `current_a`) are absent, deactivate `calidad_electrica`, renormalize remaining weights to `1.0`, and record `active_subindices`.
- **Single source of truth:** `notebooks/energiq_reproducible.ipynb` and `apps/api/` must import directly from `src/energiq/`. Never duplicate analytical formulas.
- **Unit discipline:** El Niño avoids MW (`kW / 1000`) and GWh (`kWh / 1e6`); never assert observed savings from simulated scenarios.
- Read `.agents/instructions/analytics.instructions.md` before modifying this package.
