# ADR-0006 — Configuración por Entorno (`pydantic-settings`) e Impresión PDF `@media print`

- **Estado:** Aceptada
- **Decisión:** Usar `pydantic-settings` respetando `DATA_PATH`, `OUTPUTS_PATH`, `ALLOWED_ORIGINS` y `DATASET_MODE`. La Ficha del Cliente en PDF se genera vía CSS `@media print` (Tailwind `print:*`) + descarga directa 1-clic en CSV/JSON.
