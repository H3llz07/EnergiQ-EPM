# `apps/api/` — FastAPI Thin Layer Contract

- **Role:** Read curated artifacts from `data/processed/` via `ArtifactStore` (`apps/api/store.py`) and invoke pure functions from `src/energiq/` (`simulation.py`, `explainer.py`) on demand.
- **Config:** Always use `pydantic-settings` in `apps/api/config.py` honoring `DATA_PATH`, `OUTPUTS_PATH`, `ALLOWED_ORIGINS`, `DATASET_MODE`. Never hardcode filesystem paths or ignore env vars.
- **No fabricated fallbacks:** Never use `np.random` or hardcoded demo rows on missing data. Return `404` (Spanish detail) on unknown `household_id`.
- **Router isolation:** Keep `routers/el_nino.py` separate from `routers/portfolio.py`. Register routers alphabetically in `apps/api/main.py`.
- **OpenAPI sync:** After changing `apps/api/schemas.py` or router signatures, run `uv run python scripts/export_openapi.py`.
- Read `.agents/instructions/api.instructions.md` before editing.
