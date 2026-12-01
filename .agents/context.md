# EnergiQ — Session Context Brief

## 1. Approved Stack
- **Core / Analytics:** Python 3.12 (`uv`), Polars (pure tabular engine), NumPy, SciPy, scikit-learn, Pydantic v2, Typer, Jupyter.
- **API:** FastAPI + Uvicorn + `pydantic-settings` + `Depends` DI + mtime-cached `ArtifactStore` (exports `apps/api/openapi.json`).
- **Web:** `pnpm`, React 19, React Router v8 Framework Mode (`ssr: false`, `clientLoader`), Vite 7+, TypeScript (`strict: true`), Tailwind CSS v4, Recharts 3, Lucide React, `openapi-typescript` + `openapi-fetch`, `@fontsource/plus-jakarta-sans` (100% offline), Vitest + Testing Library.
- **Containers / Deploy:** Docker + Docker Compose (`wsl docker compose`), Vercel (`apps/web/`), Render (`render.yaml`). Cloud deploy enforces `DATASET_MODE=synthetic_demo` (403 on `epm_real`).

## 2. Non-Negotiable Invariants
1. `data/raw/` is never committed, dockerized, or sent to external APIs.
2. `dataset_mode` (`"synthetic_demo"` vs `"epm_real"`) propagates end-to-end and is actively guarded in `apps/api/`.
3. ICE (`0–100`, `null` when insufficient) is peer-stratified and size-invariant; Tariff Risk & supervised `payment_model` live on a separate axis.
4. End Uses: Layer 1 (exact 24h measured AMI blocks = 100%) drives models; Layer 2 (5 NILM proxy ranges incl. solar export) is orientative only.
5. Zero `np.random` or fabricated fallbacks in `apps/api/` (real `anomaly_events.parquet`).
6. `apps/web/app/lib/api/schema.d.ts` and `apps/api/openapi.json` are generated artifacts — never edit manually.
7. Keep alphabetical registration in `apps/api/main.py` and `apps/web/app/routes.ts`.
8. Respect Vertical Slice ownership (Block A Jhonatan `@JhonatanM2005` EQ-02..EQ-06 vs Block B Julian `@H3llz07` EQ-07..EQ-10).
9. Conventional Commits in English without `Co-Authored-By` or AI attribution.
10. Spanish UI and documentation; English code and identifiers.

## 3. Key Commands
```powershell
uv sync --python 3.12
uv run pytest -v
uv run ruff check src apps tests
uv run ruff format --check src apps tests
uv run python scripts/export_openapi.py
node --test .agents/hooks/repo-rules.test.mjs
node scripts/check_openapi_drift.mjs
pnpm --dir apps/web run typecheck
pnpm --dir apps/web run test
pnpm --dir apps/web run build
wsl docker compose build
```

## 4. Current Milestone
- **Post-Wave 2 Deep Refactor:** Pure Polars ingestion/analytics, OOF lag-safe `payment_model.json`, real `anomaly_events.parquet`, FastAPI DI/cache/privacy guard, idiomatic React Router v8 + offline fonts + Vitest/RTL, ready for Tuesday EPM dataset (`EQ-12`–`EQ-14`).
