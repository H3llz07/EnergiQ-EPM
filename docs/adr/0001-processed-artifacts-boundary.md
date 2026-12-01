# ADR-0001 — Frontera de Artefactos en `data/processed/`

- **Estado:** Aceptada (actualizada para artefactos completos de anomalías y modelo calibrado)
- **Decisión:** El motor `src/energiq/` (Polars puro) escribe artefactos atómicos en Parquet y JSON UTF-8 dentro de `data/processed/`: `households_ice.parquet`, `hourly_profiles.parquet`, `anomaly_events.parquet`, `recommendations.parquet`, `payment_model.json` y `audit_metrics.json`. FastAPI lee esos artefactos con caché por `mtime` y `scan_parquet`, ejecutando al vuelo únicamente simulaciones parametrizadas (evaluando `payment_model.json`) y el explicador determinista.
- **Consecuencia:** Cambios de esquema se absorben en `configs/schema_mapping.yaml` e ingesta sin romper la API ni la UI, sin requerir motores SQL adicionales.
