# 02 — Arquitectura Técnica

## 1. Diagrama de Contexto y Flujo de Datos

```mermaid
flowchart LR
    Raw["data/raw/ (gitignored)\nAMI + Facturacion + Mora abierta + Clientes\n(sin notificaciones/estrato en EPM real)"] --> Map["configs/schema_mapping.yaml"]
    Map --> Core["src/energiq/ (Python 3.12 + Polars puro + sklearn + SciPy)\ningesta single-pass + regla Cancelada -> features 24h & CREG 101 120 -> ICE -> K-Means 6D -> mora panel_oof_groupkfold -> 2 capas NILM -> ofertas & El Niño COP"]
    NB["notebooks/energiq_reproducible.ipynb (9 Fases + Piloto M&V)"] -.-> Core
    Core --> Proc["data/processed/ (Parquet + JSON UTF-8 atómicos)"]
    Core --> Out["outputs/ (CSV entregables + reporte HTML local gitignored)"]
    Proc --> API["apps/api/ (FastAPI + Depends + caché mtime + scan_parquet + guardia DATASET_MODE)"]
    API --> Web["apps/web/ (React Router v8 clientLoader + openapi-fetch + @fontsource offline + Recharts 3)"]
```

## 2. Principios de Diseño
- **Motor tabular unificado en Polars puro (`ADR-0001`):** `loader.py` lee y normaliza estados de facturación (política híbrida `"Cancelada"`) y telemetría AMI en un solo pase; `profiler.py` ejecuta la conciliación energética mensual `facturas ↔ AMI`; `pipeline.py` persiste artefactos atómicos (`households_ice.parquet`, `hourly_profiles.parquet`, `anomaly_events.parquet`, `recommendations.parquet`, `payment_model.json`, `audit_metrics.json`) y FastAPI consulta vía `ArtifactStore` con invalidación por `mtime` y `pl.scan_parquet`.
- **Cero duplicación (`ADR-0002`):** el notebook de **9 fases** (`notebooks/energiq_reproducible.ipynb`) y la API importan directamente desde `src/energiq/` (incluyendo `compute_billing_ami_reconciliation`, `build_el_nino_scenarios_rows`, `evaluate_supervised_tariff_risk` y `compute_portfolio_correlations`), garantizando paridad 100 % en métricas BH-FDR y simulaciones.
- **Contratos OpenAPI → TypeScript:** `scripts/export_openapi.py` genera `apps/api/openapi.json` y `openapi-typescript` + `openapi-fetch` tipan `apps/web/app/lib/api/client.ts`, verificado en CI por `scripts/check_openapi_drift.mjs`.
- **Privacidad y despliegue (`ADR-0004`, `ADR-0005`):** datos reales de EPM corren 100 % local (fuentes tipográficas empaquetadas con `@fontsource`, cero llamadas externas y `0` outputs guardados del notebook en Git); la API bloquea con `403 Forbidden` cualquier intento de servir artefactos `epm_real` cuando `DATASET_MODE=synthetic_demo`.
