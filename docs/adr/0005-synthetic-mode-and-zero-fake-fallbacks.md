# ADR-0005 — Etiquetado Explícito `dataset_mode`, Guardia Activa y Cero Fallbacks Fabricados

- **Estado:** Aceptada (endurecida con guardia HTTP 403 y eventos MAD reales)
- **Decisión:** Todo output lleva `dataset_mode` (`"synthetic_demo"` o `"epm_real"`) que gobierna dinámicamente `DemoBanner`. La API exige validación activa vía `settings.DATASET_MODE`: si el servidor está bloqueado en `synthetic_demo` y encuentra artefactos `epm_real`, responde `403 Forbidden`. Prohibido usar `np.random` o datos fabricados en `apps/api/` (incluyendo eventos de anomalía: siempre se leen de `anomaly_events.parquet`).
