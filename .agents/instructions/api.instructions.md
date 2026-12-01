# API Layer Instructions (`apps/api/`)

- **Thin serving layer:** Load precomputed Parquet/JSON artifacts from `DATA_PATH` (`data/processed/`) via `ArtifactStore`. Only execute lightweight simulations (`simulate_el_nino`, `simulate_household_actions`) and deterministic explanations (`build_household_explanation`) on demand by importing `src/energiq/`.
- **Settings:** Use `pydantic-settings` (`BaseSettings`) in `apps/api/config.py` honoring `DATA_PATH`, `OUTPUTS_PATH`, `ALLOWED_ORIGINS`, and `DATASET_MODE`.
- **Strict honesty:** Never fabricate rows with `np.random` or hardcoded fallback metrics. Raise HTTP `404` with a clear Spanish message if a `household_id` does not exist.
- **Router boundaries:** Keep `routers/el_nino.py` separate from `routers/portfolio.py`. Register routers alphabetically in `apps/api/main.py`.
- **Schema sync:** Any edit to `apps/api/schemas.py` or endpoints requires running `uv run python scripts/export_openapi.py` in the same PR.
