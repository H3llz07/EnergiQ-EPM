# Spec: Contratos HTTP y OpenAPI (`apps/api/`)

- `GET /health` -> `{status, version}` (`200`)
- `GET /api/diagnostics/data-status` -> `dataset_mode`, `total_households`, `sufficient_households`, `insufficient_households`, `temporal_coverage_days`, `active_subindices`, `has_power_quality`, `peer_stratification_used`, `sensitivity`, `silhouette_rows`, `silhouette_sweep`, `payment_model`, `avg_nilm_coherence`, `assumptions`
- `GET /api/portfolio/summary` -> KPIs globales (ignorando `ice_score` nulo de insuficientes), histograma 10 deciles, distribución riesgo tarifario, resumen 4 segmentos, `dataset_mode`
- `GET /api/portfolio/households` -> paginado + filtros (`segment`, `min_ice`, `max_ice`, `risk_level`, `search`, `sort_by` `Literal`, `sort_dir` `Literal`, `page`, `page_size`), `422` si `min_ice > max_ice`
- `POST /api/portfolio/el-nino/simulate` -> resultados MW/GWh/riesgo + `sample_households` + `protected_households_from_mora` + `equivalent_peak_homes` + `segment_contributions` + curva horaria base vs flexible (`peak_hours`)
- `GET /api/households/{household_id}` -> ficha completa (`peer_group`, `ice_score` nullable, anomalías reales desde `anomaly_events.parquet`, 5 señales NILM, `404` español si no existe)
- `POST /api/households/{household_id}/simulate` -> simulación de ofertas seleccionadas con `payment_model.json`
- `POST /api/households/{household_id}/explain` -> explicación determinista local + `question_key` (`why_ice|why_offers|el_nino_impact|tariff_shock`)
- `GET /api/exports/ice-table.csv` y `GET /api/exports/el-nino.csv` -> `StreamingResponse` `text/csv; charset=utf-8` con BOM
- Guardia de privacidad activa: `403 Forbidden` si `DATASET_MODE=synthetic_demo` encuentra artefactos `epm_real`.
