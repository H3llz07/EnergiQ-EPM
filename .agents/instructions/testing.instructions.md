# Testing Instructions

- **TDD Workflow:** Write the failing test first, verify RED, implement minimal clean code, verify GREEN, then commit.
- **Python (`pytest`):** `uv run pytest -v`. Always cover edge cases: missing optional AMI columns, `<72h` or `0.0 kWh` households, El Niño unit conversions (`kW -> MW`, `kWh -> GWh`), `adoption=0.0`/`1.0`, deterministic explainer numeric consistency, `404` on unknown `household_id`, and `dataset_mode` propagation.
- **Hooks (`node --test`):** `node --test .agents/hooks/repo-rules.test.mjs`.
- **OpenAPI Drift:** `uv run python scripts/export_openapi.py && node scripts/check_openapi_drift.mjs`.
- **Web Checks:** `pnpm --dir apps/web run typecheck && pnpm --dir apps/web run build`.
- **No fake assertions or silent skips.** Keep test scratch directories outside tracked paths or clean up before commit.
