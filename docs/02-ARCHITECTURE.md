# 02 — Arquitectura Técnica

## 1. Diagrama de Contexto y Flujo de Datos

```mermaid
flowchart LR
    Raw["data/raw/ (gitignored)\nAMI + Facturacion + Clientes + Notificaciones"] --> Map["configs/schema_mapping.yaml"]
    Map --> Core["src/energiq/ (Python 3.12 + Polars puro + sklearn + SciPy)\ningesta single-pass -> features -> ICE estratificado -> K-Means -> modelo mora OOF -> 2 capas -> ofertas"]
    NB["notebooks/energiq_reproducible.ipynb"] -.-> Core
    Core --> Proc["data/processed/ (Parquet + JSON UTF-8 atómicos)"]
    Core --> Out["outputs/ (CSV entregables)"]
    Proc --> API["apps/api/ (FastAPI + Depends + caché mtime + scan_parquet + guardia DATASET_MODE)"]
    API --> Web["apps/web/ (React Router v8 clientLoader + openapi-fetch + @fontsource offline + Recharts 3)"]
```

## 2. Principios de Diseño
- **Motor tabular unificado en Polars puro (`ADR-0001`):** el motor offline lee las tablas crudas en un solo pase (`loader.py`), escribe artefactos atómicos (`households_ice.parquet`, `hourly_profiles.parquet`, `anomaly_events.parquet`, `recommendations.parquet`, `payment_model.json`, `audit_metrics.json`) y FastAPI consulta vía `ArtifactStore` con caché invalidada por `mtime` y `pl.scan_parquet` con *predicate pushdown*.
- **Cero duplicación (`ADR-0002`):** el notebook y la API importan directamente de `src/energiq/` (incluyendo `build_el_nino_scenarios_rows` y `predict_calibrated_probability`).
- **Contratos OpenAPI → TypeScript:** `scripts/export_openapi.py` genera `apps/api/openapi.json` y `openapi-typescript` + `openapi-fetch` tipan `apps/web/app/lib/api/client.ts`, verificado en CI por `scripts/check_openapi_drift.mjs`.
- **Privacidad y despliegue (`ADR-0004`, `ADR-0005`):** datos reales de EPM corren 100% local (sin fuentes externas ni Google Fonts); la API bloquea con `403 Forbidden` cualquier intento de servir artefactos `epm_real` cuando `DATASET_MODE=synthetic_demo`.
